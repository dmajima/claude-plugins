// 期待値の側の判定器。生成器の検証器（schema.mjs など）とは別に書き、両方が同じ誤りをしたときに気付けるようにする。
import { posix } from 'node:path'

const kind = value => value === null ? 'null' : Array.isArray(value) ? 'array' : typeof value
const isObject = value => kind(value) === 'object'

// 公式の 2 つの Schema が使う語だけの検証。知らない語は、読み飛ばさずに止まる。違反の一覧を返す。
export function conform(schema, value, root = schema, path = '') {
  if (schema.$ref) return conform(schema.$ref.slice(2).split('/').reduce((node, key) => node[key], root), value, root, path)
  const problems = []
  const fail = text => problems.push(`${path || '/'}: ${text}`)
  for (const [word, wanted] of Object.entries(schema)) {
    switch (word) {
      case '$schema': case '$id': case '$defs': case 'title': case 'description': break
      case 'type': if (kind(value) !== wanted) fail(`${wanted} でない`); break
      case 'const': if (value !== wanted) fail(`${wanted} でない`); break
      case 'enum': if (!wanted.includes(value)) fail('列挙に無い'); break
      case 'minLength': if (typeof value === 'string' && [...value].length < wanted) fail('短い'); break
      case 'maxLength': if (typeof value === 'string' && [...value].length > wanted) fail('長い'); break
      case 'pattern': if (typeof value === 'string' && !new RegExp(wanted, 'u').test(value)) fail('書式'); break
      case 'required': if (isObject(value)) for (const key of wanted) if (!(key in value)) fail(`${key} が無い`); break
      case 'items': if (Array.isArray(value)) value.forEach((item, i) => problems.push(...conform(wanted, item, root, `${path}/${i}`))); break
      case 'properties': if (isObject(value)) for (const [key, next] of Object.entries(wanted)) if (key in value) problems.push(...conform(next, value[key], root, `${path}/${key}`)); break
      case 'additionalProperties':
        if (isObject(value)) for (const key of Object.keys(value).filter(name => !(name in (schema.properties ?? {})))) {
          if (wanted === false) fail(`知らない項目 ${key}`)
          else problems.push(...conform(wanted, value[key], root, `${path}/${key}`))
        }
        break
      case 'propertyNames': if (isObject(value)) for (const key of Object.keys(value)) problems.push(...conform(wanted, key, root, `${path}/${key}`)); break
      case 'not': if (!conform(wanted, value, root, path).length) fail('許されない値'); break
      case 'oneOf': if (wanted.filter(next => !conform(next, value, root, path).length).length !== 1) fail('1 つの形に決まらない'); break
      default: throw Error(`照合器が知らない Schema の語: ${word}`)
    }
  }
  return problems
}

// 設計書 2.2 節の表を、Schema を使わずに書いたもの。
export function manifestProblems(manifest) {
  const problems = []
  const known = ['$schema', 'name', 'version', 'description', 'author', 'homepage', 'repository', 'license', 'keywords', 'extensions']
  for (const key of Object.keys(manifest)) if (!known.includes(key)) problems.push(`標準に無い項目 ${key}`)
  if (manifest.$schema !== 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json') problems.push('$schema')
  const { name } = manifest
  if (typeof name !== 'string' || name.length < 1 || name.length > 64 || !/^[a-z0-9.-]+$/.test(name) || !/^[a-z0-9]/.test(name) || !/[a-z0-9]$/.test(name) || name.includes('--') || name.includes('..')) problems.push('name')
  for (const key of ['version', 'description', 'homepage', 'repository', 'license']) if (key in manifest && typeof manifest[key] !== 'string') problems.push(key)
  for (const [key, value] of Object.entries(manifest.author ?? {})) if (!['name', 'email', 'url'].includes(key) || typeof value !== 'string') problems.push(`author.${key}`)
  if ('keywords' in manifest && !(Array.isArray(manifest.keywords) && manifest.keywords.every(item => typeof item === 'string'))) problems.push('keywords')
  return problems
}

// SKILL.md を、frontmatter の行と本文に分ける。
export function splitSkill(text) {
  const found = /^---\n([\s\S]*?)\n---\n([\s\S]*)$/.exec(text)
  if (!found) throw Error('frontmatter が無い')
  return { lines: found[1].split('\n'), keys: found[1].split('\n').map(line => /^([A-Za-z][\w-]*):/.exec(line)?.[1]).filter(Boolean), body: found[2] }
}

// Markdown の相対リンク（コードの中を除く）を、そのファイルから解決した結果。
export function relativeLinks(path, text) {
  const plain = text.replace(/^(```|~~~)[\s\S]*?^\1\s*$/gm, '').replace(/`[^`\n]*`/g, '')
  return [...plain.matchAll(/\]\(([^)\s]+)\)/g)].map(found => found[1]).filter(link => !/^(https?:|mailto:|#)/.test(link))
    .map(link => ({ link, target: posix.normalize(posix.join(posix.dirname(path), decodeURIComponent(link.split('#')[0]))).replace(/\/$/, '') }))
}
