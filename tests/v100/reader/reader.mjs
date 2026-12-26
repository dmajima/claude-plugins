// Agent Plugins v1.0.0 の規範本文どおりにプラグインを読む、試験用の読込器。
// 生成器と検査器（sources/extension-toolkit/）のコードは読み込まない。同じ誤りを共有しないためである。
// 注釈の節の番号は、規範本文（spec/1.0.0.md）のもの。
//
// 配布物を規格どおりに読めるかは、次の順で確かめる（設計書 9.1 節の (b)）。
//   const plugin = loadPlugin(directory)                                 plugin.ok と plugin.reports を見る
//   const client = await connectStdio(plugin, server, { dataDirectory })
//   const { result } = await client.listTools()
//   checkToolNames(result.tools, { plugin: plugin.name, server })        空の配列なら合格
//   await client.close()                                                 violations と forced を見る
import { readFileSync, readdirSync, realpathSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { escapePointer, serverProblems } from './config.mjs'
import { locate } from './paths.mjs'
import { readSkill } from './skill.mjs'

export { connectHttp, connectStdio, ConnectionRefused } from './connect.mjs'
export { checkToolNames } from './names.mjs'

const version = '1.0.0'
const schema = kind => `https://agent-plugins.org/schemas/${version}/${kind}.schema.json`
const metadata = ['version', 'description', 'homepage', 'repository', 'license']
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
// BOM は取り除かない。JSON の文字列にも frontmatter の 1 行目にも、付いていれば合わない。
const decode = bytes => new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes)

// 失敗は、範囲の一番狭い所で止める（4.1、5.2、6.2、7.1、7.2.2、11.3）。
//   manifest の違反         プラグイン全体を拒む（知らない項目と、オブジェクトでない extensions だけは報告して無視）
//   固定位置の種類の不一致  その種別だけを無効にする
//   Skill とサーバーの違反  その 1 件だけを除く
// 返す値の skills は読めたものだけ、mcp.servers は除いたものも ok: false で含む。
// reports の where は、パッケージの中のパスと、その中の場所（JSON Pointer）。
export function loadPlugin(directory) {
  const reports = []
  const report = (level, code, where, message) => { reports.push({ level, code, where, message }) }
  const rejected = { ok: false, name: null, manifest: null, root: null, reports, skills: [], mcp: { enabled: false, servers: [] } }

  let root
  try {
    root = realpathSync.native(directory)
    if (!statSync(root).isDirectory()) throw new Error('ディレクトリでない')
  } catch {
    report('error', 'plugin-not-directory', '.', '指定した場所がディレクトリでない')
    return rejected
  }
  const manifest = readManifest(root, report)
  if (!manifest) return rejected
  return { ok: true, name: manifest.name, manifest, root, reports, skills: readSkills(root, report), mcp: readServers(root, report) }
}

function readManifest(root, report) {
  const found = locate(root, root, 'plugin.json')
  if (found.kind !== 'file') {
    if (found.kind === 'absent') report('error', 'manifest-missing', 'plugin.json', 'ルートに plugin.json が無い')
    else if (found.kind === 'outside') report('error', 'manifest-outside-root', 'plugin.json', 'plugin.json がルートの外へ解決される')
    else report('error', 'manifest-not-file', 'plugin.json', 'plugin.json が通常のファイルでない')
    return null
  }
  let source
  try { source = JSON.parse(decode(readFileSync(found.path))) } catch {
    report('error', 'manifest-not-json', 'plugin.json', 'plugin.json を JSON（UTF-8、BOM なし）として読めない')
    return null
  }
  if (!isObject(source)) {
    report('error', 'manifest-not-object', 'plugin.json', 'plugin.json の最上位がオブジェクトでない')
    return null
  }

  // $schema で規則を選ぶ（5.2）。選べなければ、ほかの項目は見ない。
  if (typeof source.$schema !== 'string' || source.$schema === '') {
    report('error', 'manifest-required-field', 'plugin.json#/$schema', '$schema が無いか、文字列でない')
    return null
  }
  if (source.$schema !== schema('plugin')) {
    report('error', 'manifest-unsupported-version', 'plugin.json#/$schema', `対応しない $schema。読めるのは ${schema('plugin')} だけ`)
    return null
  }

  const manifest = {}
  let valid = true
  const invalid = (code, pointer, message) => { valid = false; report('error', code, 'plugin.json#' + pointer, message) }
  if (typeof source.name !== 'string') invalid('manifest-required-field', '/name', 'name が無いか、文字列でない')
  else if (source.name.length > 64 || /--|\.\./.test(source.name) || !/^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$/.test(source.name)) {
    invalid('manifest-name-invalid', '/name', 'name は 1〜64 文字の小文字の英数字・ハイフン・ピリオドにする。両端は英数字で、-- と .. は使えない')
  }
  for (const [field, value] of Object.entries(source)) {
    if (field === '$schema' || field === 'name') manifest[field] = value
    else if (metadata.includes(field)) {
      if (typeof value !== 'string') invalid('manifest-field-invalid', '/' + field, `${field} は文字列にする`)
      manifest[field] = value
    } else if (field === 'author') {
      if (!isObject(value)) invalid('manifest-field-invalid', '/author', 'author はオブジェクトにする')
      else for (const [key, item] of Object.entries(value)) {
        if (!['name', 'email', 'url'].includes(key) || typeof item !== 'string') invalid('manifest-field-invalid', '/author/' + escapePointer(key), 'author に書けるのは、文字列の name・email・url だけ')
      }
      manifest.author = value
    } else if (field === 'keywords') {
      if (!Array.isArray(value)) invalid('manifest-field-invalid', '/keywords', 'keywords は文字列の配列にする')
      else for (const [index, item] of value.entries()) if (typeof item !== 'string') invalid('manifest-field-invalid', '/keywords/' + index, 'keywords は文字列の配列にする')
      manifest.keywords = value
    } else if (field === 'extensions') {
      if (!isObject(value)) {
        report('warning', 'manifest-extensions-ignored', 'plugin.json#/extensions', 'extensions がオブジェクトでないので無視する')
        continue
      }
      // 実装している名前空間は無い。値の中身は見ない（8.1）。値がオブジェクトでないことは Schema の違反で、
      // 5.2 と 11.3 が致命的でない例外として挙げる 2 つに入らないので、拒む。
      for (const [namespace, item] of Object.entries(value)) {
        if (!isObject(item)) invalid('manifest-field-invalid', '/extensions/' + escapePointer(namespace), '名前空間の値はオブジェクトにする')
      }
      manifest.extensions = value
    } else report('warning', 'manifest-unknown-field', 'plugin.json#/' + escapePointer(field), '規格に無い項目なので無視する')
  }
  return valid ? manifest : null
}

function readSkills(root, report) {
  const found = locate(root, root, 'skills')
  if (found.kind === 'absent') return []
  if (found.kind !== 'directory') {
    if (found.kind === 'outside') report('error', 'skills-outside-root', 'skills', 'skills がルートの外へ解決される')
    else report('error', 'skills-invalid-location', 'skills', 'skills がディレクトリでない')
    return []
  }
  let names
  try { names = readdirSync(found.path).sort() } catch {
    report('error', 'skills-invalid-location', 'skills', 'skills の中を読めない')
    return []
  }
  const skills = []
  // 直下だけを見る。もっと深い所にある SKILL.md は探さない（7.1）。
  for (const name of names) {
    const where = `skills/${name}`
    const child = locate(root, found.path, name)
    if (child.kind === 'outside') report('error', 'skill-outside-root', where, 'ルートの外へ解決されるので、中を見ない')
    if (child.kind === 'broken') report('warning', 'skill-unresolved', where, 'リンクの先を確かめられないので、中を見ない')
    if (child.kind !== 'directory') continue
    const file = locate(root, child.path, 'SKILL.md')
    if (file.kind === 'outside') report('error', 'skill-outside-root', where + '/SKILL.md', 'SKILL.md がルートの外へ解決される')
    else if (file.kind !== 'file' && file.kind !== 'absent') report('warning', 'skill-not-file', where + '/SKILL.md', '通常のファイルでないか、確かめられないので、Skill として扱わない')
    if (file.kind !== 'file') continue
    let text
    try { text = decode(readFileSync(file.path)) } catch {
      report('error', 'skill-frontmatter-invalid', where + '/SKILL.md', 'UTF-8 として読めない')
      continue
    }
    const { issues, frontmatter, body } = readSkill(text, name)
    for (const { level, code, pointer, message } of issues) report(level, code, `${where}/SKILL.md${pointer && '#' + pointer}`, message)
    if (!issues.some(issue => issue.level === 'error')) skills.push({ name: frontmatter.name, directory: child.path, frontmatter, body })
  }
  return skills
}

function readServers(root, report) {
  const disabled = { enabled: false, servers: [] }
  const found = locate(root, root, 'mcp.json')
  if (found.kind === 'absent') return disabled
  if (found.kind !== 'file') {
    if (found.kind === 'outside') report('error', 'mcp-outside-root', 'mcp.json', 'mcp.json がルートの外へ解決される')
    else report('error', 'mcp-invalid-location', 'mcp.json', 'mcp.json が通常のファイルでない')
    return disabled
  }
  let source
  try { source = JSON.parse(decode(readFileSync(found.path))) } catch {
    report('error', 'mcp-not-json', 'mcp.json', 'mcp.json を JSON（UTF-8、BOM なし）として読めない')
    return disabled
  }
  if (!isObject(source)) {
    report('error', 'mcp-not-object', 'mcp.json', 'mcp.json の最上位がオブジェクトでない')
    return disabled
  }

  // 外枠の違反は、この種別の全体を無効にする（7.2.2 の 2）。
  let valid = true
  const invalid = (code, pointer, message) => { valid = false; report('error', code, 'mcp.json#' + pointer, message) }
  const identifier = source.$schema
  if (typeof identifier !== 'string' || identifier === '') invalid('mcp-required-field', '/$schema', '$schema が無いか、文字列でない')
  else if (identifier !== schema('mcp')) {
    if (/^https:\/\/agent-plugins\.org\/schemas\/[^/]+\/mcp\.schema\.json$/.test(identifier)) invalid('mcp-version-mismatch', '/$schema', `manifest（${version}）と違う版の $schema`)
    else invalid('mcp-unsupported-version', '/$schema', `対応しない $schema。読めるのは ${schema('mcp')} だけ`)
  }
  if (!isObject(source.mcpServers)) invalid('mcp-required-field', '/mcpServers', 'mcpServers が無いか、オブジェクトでない')
  for (const field of Object.keys(source)) {
    if (field !== '$schema' && field !== 'mcpServers') invalid('mcp-unknown-field', '/' + escapePointer(field), 'mcp.json に書けるのは $schema と mcpServers だけ')
  }
  if (!valid) return disabled

  const servers = []
  for (const [name, config] of Object.entries(source.mcpServers)) {
    const where = 'mcp.json#/mcpServers/' + escapePointer(name)
    const problems = serverProblems(config, root)
    for (const { code, pointer, message } of problems) report('error', code, where + pointer, message)
    if (problems.length) { servers.push({ name, ok: false, config: null, code: problems[0].code }); continue }
    if (config.type === 'sse') {
      // sse の対応は任意（7.2.1）。対応しないこと自体は、誤りではない（11.3 の 4）。
      report('warning', 'server-transport-unsupported', where + '/type', '旧 HTTP+SSE には対応しないので除く')
      servers.push({ name, ok: false, config: null, code: 'server-transport-unsupported' })
      continue
    }
    servers.push({ name, ok: true, config, code: null })
  }
  return { enabled: true, servers }
}
