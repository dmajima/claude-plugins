// mcp.json のサーバー定義の検査（規範本文 7.2.1、9.2）と、変数の展開。
import { isIPv4, isIPv6 } from 'node:net'
import { join, parse, resolve } from 'node:path'
import { contain, inside } from './paths.mjs'

const variants = {
  stdio: { required: ['command'], optional: ['args', 'env', 'cwd'] },
  'streamable-http': { required: ['url'], optional: ['headers'] },
  sse: { required: ['url'], optional: ['headers'] }
}
export const reserved = ['PLUGIN_ROOT', 'PLUGIN_DATA']
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
export const escapePointer = name => name.replaceAll('~', '~0').replaceAll('/', '~1')

// 2 つの変数だけを、1 回の走査で置き換える。置き換えた後の文字列は、もう一度見ない（9.2）。
export const expander = values => text => text.replace(/\$\{(PLUGIN_ROOT|PLUGIN_DATA)\}/g, (_, name) => values[name])

// cwd を絶対パスにする。許された形でなければ undefined、基準の外へ出れば null。
// data が無い（まだ決まっていない）ときは、データ領域の側は字面だけで見る。
export function workingDirectory(value, root, data) {
  if (value === undefined) return root
  const from = ['${PLUGIN_ROOT}', '${PLUGIN_DATA}'].find(variable => value === variable || value.startsWith(variable + '/'))
  if (!from && !value.startsWith('./')) return undefined
  const dataBase = data ?? join(parse(root).root, 'plugin-data')
  const expanded = expander({ PLUGIN_ROOT: root, PLUGIN_DATA: dataBase })(value)
  const path = from ? resolve(expanded) : join(root, expanded)
  if (from !== '${PLUGIN_DATA}') return contain(root, path)
  if (data !== undefined) return contain(data, path)
  return inside(dataBase, path) ? path : null
}

// HTTP を使えるのは、localhost そのものか、ループバックの IP リテラルだけ。127.1 のような省略形は IP リテラルに数えない。
function loopback(authority, url) {
  const host = authority.startsWith('[') ? authority.slice(1, authority.indexOf(']')) : authority.split(':')[0]
  if (host.toLowerCase() === 'localhost') return true
  return (isIPv4(host) && host.startsWith('127.')) || (isIPv6(host) && url.hostname === '[::1]')
}

function urlProblem(text) {
  // URL の解析器は空白と逆斜線を読み替えるので、先に文字で見る
  const match = /^https?:\/\/([^/?#]+)/i.exec(text)
  if (!match || /[\u0000-\u0020\u007f\\]/.test(text) || !URL.canParse(text)) return ['server-url-invalid', '絶対の HTTP か HTTPS の URL でない']
  if (match[1].includes('@')) return ['server-url-userinfo', 'URL にユーザー情報がある']
  if (text.includes('#')) return ['server-url-fragment', 'URL にフラグメントがある']
  const url = new URL(text)
  if (url.protocol === 'http:' && !loopback(match[1], url)) return ['server-url-insecure', 'ループバックのほかは HTTPS にする']
  return null
}

// 定義の問題を全て返す。空なら有効。pointer は、サーバー定義の中の場所。
export function serverProblems(config, root) {
  const problems = []
  const add = (code, pointer, message) => { problems.push({ code, pointer, message }) }
  if (!isObject(config)) {
    add('server-not-object', '', 'サーバー定義がオブジェクトでない')
    return problems
  }
  const variant = typeof config.type === 'string' && Object.hasOwn(variants, config.type) ? variants[config.type] : null
  if (!variant) {
    add('server-type-invalid', '/type', 'type は stdio・streamable-http・sse のどれかにする')
    return problems
  }
  for (const field of Object.keys(config)) {
    if (field !== 'type' && !variant.required.includes(field) && !variant.optional.includes(field)) {
      add('server-unknown-field', '/' + escapePointer(field), `${config.type} の定義に無い項目`)
    }
  }
  const has = field => Object.hasOwn(config, field)
  const [main] = variant.required
  const value = config[main]
  if (typeof value !== 'string' || value === '') add('server-required-field', '/' + main, `${main} は空でない文字列にする`)
  else if (main === 'command') {
    if (value.startsWith('./')) {
      if (contain(root, join(root, value)) === null) add('server-command-outside-root', '/command', 'command がルートの外へ解決される')
    } else if (/[\s/\\\u0000-\u001f\u007f]/.test(value) || /^[A-Za-z]:/.test(value) || /^\.+$/.test(value)) {
      add('server-command-invalid', '/command', 'command は、1 つの実行名か ./ で始まるパスにする。引数は args に分ける')
    }
  } else {
    const problem = urlProblem(value)
    if (problem) add(problem[0], '/url', problem[1])
  }

  if (has('args')) {
    if (!Array.isArray(config.args)) add('server-field-invalid', '/args', 'args は文字列の配列にする')
    else for (const [index, item] of config.args.entries()) if (typeof item !== 'string') add('server-field-invalid', '/args/' + index, 'args は文字列の配列にする')
  }
  for (const field of ['env', 'headers']) {
    if (!variant.optional.includes(field) || !has(field)) continue
    if (!isObject(config[field])) { add('server-field-invalid', '/' + field, `${field} は文字列どうしの対応にする`); continue }
    const seen = new Set()
    for (const [name, item] of Object.entries(config[field])) {
      const pointer = `/${field}/${escapePointer(name)}`
      if (typeof item !== 'string') add('server-field-invalid', pointer, `${field} の値は文字列にする`)
      // ヘッダーの値は、見える ASCII と、その間の空白とタブだけ。JSON の文字列なので、ほかの文字は送り方が決まらない
      else if (field === 'headers' && !/^(?:[\x21-\x7e](?:[\t\x20-\x7e]*[\x21-\x7e])?)?$/.test(item)) add('server-header-invalid', pointer, 'ヘッダーの値が正しくない')
      if (field === 'env') {
        if (reserved.includes(name)) add('server-env-reserved', pointer, `${name} は読込側が渡す変数なので、定義できない`)
        continue
      }
      if (!/^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/.test(name)) add('server-header-invalid', pointer, 'ヘッダー名が正しくない')
      if (seen.has(name.toLowerCase())) add('server-header-duplicate', pointer, '同じ名前のヘッダーが、大小文字だけを変えて重なっている')
      seen.add(name.toLowerCase())
    }
  }
  if (variant.optional.includes('cwd') && has('cwd')) {
    if (typeof config.cwd !== 'string') add('server-field-invalid', '/cwd', 'cwd は文字列にする')
    else {
      const path = workingDirectory(config.cwd, root)
      if (path === undefined) add('server-cwd-invalid', '/cwd', 'cwd は、./ か ${PLUGIN_ROOT} か ${PLUGIN_DATA} から書く')
      else if (path === null) add('server-cwd-outside', '/cwd', 'cwd が、ルートかデータ領域の外へ解決される')
    }
  }
  return problems
}
