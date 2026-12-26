// 設定の Schema の検証器。JSON Schema（draft 2020-12）のうち、rules と notes の語だけを使える。知らない語を読み飛ばすと、
// 検査したつもりの規則が効かないので、値を見る前に Schema の全体を調べて止める。
import { Refusal, check } from './report.mjs'

const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const isScalar = value => value === null || ['string', 'number', 'boolean'].includes(typeof value)
const isCount = value => Number.isSafeInteger(value) && value >= 0
const isPattern = source => { try { return typeof source === 'string' && Boolean(new RegExp(source, 'u')) } catch { return false } }
const tests = {
  object: isObject, array: Array.isArray, string: value => typeof value === 'string', boolean: value => typeof value === 'boolean',
  number: value => typeof value === 'number', integer: Number.isInteger, null: value => value === null
}
const length = value => [...value].length
// 長い値に当てると、書き方によっては終わらなくなるので、これより長い文字列は、合わないものとして扱う。
const patternLimit = 10_000

const notes = ['$schema', '$id', '$comment', 'title', 'description', 'default', 'examples']
// 語ごとに、[語の書き方が正しいか, 値が合うか, 合わないときの文]。合わない型の値は、その語では調べない。
const rules = {
  type: [names => [names].flat().length > 0 && [names].flat().every(name => Object.hasOwn(tests, name)),
    (value, names) => [names].flat().some(name => tests[name](value)), names => `型を ${[names].flat().join(' か ')} にする`],
  const: [isScalar, (value, wanted) => value === wanted, wanted => `${JSON.stringify(wanted)} にする`],
  enum: [list => Array.isArray(list) && list.length > 0 && list.every(isScalar), (value, list) => list.includes(value),
    list => `${list.map(item => JSON.stringify(item)).join('・')} のどれかにする`],
  pattern: [isPattern,
    (value, source) => typeof value !== 'string' || (value.length <= patternLimit && new RegExp(source, 'u').test(value)), () => '書き方が合わない'],
  minLength: [isCount, (value, limit) => typeof value !== 'string' || length(value) >= limit, limit => `${limit} 文字以上にする`],
  maxLength: [isCount, (value, limit) => typeof value !== 'string' || length(value) <= limit, limit => `${limit} 文字までにする`],
  minimum: [Number.isFinite, (value, limit) => typeof value !== 'number' || value >= limit, limit => `${limit} 以上にする`],
  maximum: [Number.isFinite, (value, limit) => typeof value !== 'number' || value <= limit, limit => `${limit} 以下にする`],
  minItems: [isCount, (value, limit) => !Array.isArray(value) || value.length >= limit, limit => `${limit} 件以上にする`],
  maxItems: [isCount, (value, limit) => !Array.isArray(value) || value.length <= limit, limit => `${limit} 件までにする`],
  required: [keys => Array.isArray(keys) && keys.every(key => typeof key === 'string'),
    (value, keys) => !isObject(value) || keys.every(key => Object.hasOwn(value, key)),
    (keys, value) => `${keys.filter(key => !Object.hasOwn(value, key)).join('・')} が要る`],
  properties: [isObject, () => true],
  items: [isObject, () => true],
  additionalProperties: [extra => typeof extra === 'boolean' || isObject(extra), () => true]
}

const step = (path, key) => `${path}/${String(key).replaceAll('~', '~0').replaceAll('/', '~1')}`
const inner = schema => [...Object.entries(schema.properties ?? {}), ...(schema.items ? [['items', schema.items]] : []),
  ...(isObject(schema.additionalProperties) ? [['additionalProperties', schema.additionalProperties]] : [])]

// 使える Schema であることを確かめて返す。
export function readSchema(data) {
  let root
  try { root = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data)) } catch {
    throw new Refusal('SCHEMA_INVALID', 'UTF-8 の JSON として読めない')
  }
  const visit = (schema, path) => {
    check(isObject(schema), 'SCHEMA_INVALID', `${path || '/'} をオブジェクトにする`)
    for (const [word, expected] of Object.entries(schema)) {
      if (notes.includes(word)) continue
      check(Object.hasOwn(rules, word), 'SCHEMA_INVALID', `使えない語がある: ${step(path, word)}`)
      check(rules[word][0](expected), 'SCHEMA_INVALID', `書き方が正しくない: ${step(path, word)}`)
    }
    for (const [key, next] of inner(schema)) visit(next, step(path, key))
  }
  visit(root, '')
  return root
}

// key の値に当てる Schema。項目に定めが無ければ、additionalProperties に従う。
const schemaFor = (schema, key) => (Object.hasOwn(schema.properties ?? {}, key) ? schema.properties[key] : schema.additionalProperties)

// 合わない所の一覧 [{ path, message }]。path は JSON Pointer。値そのものは入れない。
export function problemsIn(schema, value, path = '') {
  const problems = Object.keys(rules).filter(word => Object.hasOwn(schema, word) && !rules[word][1](value, schema[word]))
    .map(word => ({ path: path || '/', message: rules[word][2](schema[word], value) }))
  if (Array.isArray(value) && schema.items) problems.push(...value.flatMap((item, i) => problemsIn(schema.items, item, step(path, i))))
  if (isObject(value)) for (const [key, item] of Object.entries(value)) {
    const next = schemaFor(schema, key)
    if (next === false) problems.push({ path: step(path, key), message: '定めの無い項目' })
    else if (isObject(next)) problems.push(...problemsIn(next, item, step(path, key)))
  }
  return problems
}

// path の項目が、名前を挙げて定められているか。配列の番号の段は、items をたどる。
export function defines(schema, path) {
  let at = schema
  for (const [i, key] of path.entries()) {
    if (!isObject(at)) return false
    if (typeof key === 'number') at = at.items
    else if (i === path.length - 1) return Object.hasOwn(at.properties ?? {}, key)
    else at = schemaFor(at, key)
  }
  return false
}
