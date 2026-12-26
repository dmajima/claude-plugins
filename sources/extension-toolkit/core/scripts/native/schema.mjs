// JSON Schema（draft 2020-12）の検証器。固定した Schema が使う語だけを扱い、知らない語があれば止まる。
// 語を黙って読み飛ばすと、検査したつもりの規則が効かないため。

const annotations = new Set(['$schema', '$id', '$comment', 'title', 'description', 'default', 'examples', '$defs'])
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const typeOf = value => value === null ? 'null' : Array.isArray(value) ? 'array' : typeof value
const equal = (a, b) => {
  if (typeOf(a) !== typeOf(b)) return false
  if (Array.isArray(a)) return a.length === b.length && a.every((item, i) => equal(item, b[i]))
  if (!isObject(a)) return a === b
  const keys = Object.keys(a)
  return keys.length === Object.keys(b).length && keys.every(key => Object.hasOwn(b, key) && equal(a[key], b[key]))
}
const matchesType = (value, type) => type === 'integer' ? Number.isInteger(value) : typeOf(value) === type
const pointer = key => String(key).replaceAll('~', '~0').replaceAll('/', '~1')
const patterns = new Map()
const pattern = source => {
  if (!patterns.has(source)) patterns.set(source, new RegExp(source, 'u'))
  return patterns.get(source)
}

// 語ごとの規則。(値, 語の値, Schema, 報告, 下の検証) を受け取る。
const rules = {
  type: (value, expected, _, report) => {
    if (![expected].flat().some(type => matchesType(value, type))) report(`型が ${[expected].flat().join('・')} でない（${typeOf(value)}）`)
  },
  const: (value, expected, _, report) => { if (!equal(value, expected)) report(`${JSON.stringify(expected)} でない`) },
  enum: (value, expected, _, report) => { if (!expected.some(item => equal(value, item))) report(`${expected.join('・')} のどれでもない`) },
  minLength: (value, limit, _, report) => { if (typeof value === 'string' && [...value].length < limit) report(`${limit} 文字より短い`) },
  maxLength: (value, limit, _, report) => { if (typeof value === 'string' && [...value].length > limit) report(`${limit} 文字より長い`) },
  pattern: (value, source, _, report) => { if (typeof value === 'string' && !pattern(source).test(value)) report('書式に合わない') },
  minimum: (value, limit, _, report) => { if (typeof value === 'number' && value < limit) report(`${limit} より小さい`) },
  maximum: (value, limit, _, report) => { if (typeof value === 'number' && value > limit) report(`${limit} より大きい`) },
  minItems: (value, limit, _, report) => { if (Array.isArray(value) && value.length < limit) report(`${limit} 件より少ない`) },
  maxItems: (value, limit, _, report) => { if (Array.isArray(value) && value.length > limit) report(`${limit} 件より多い`) },
  uniqueItems: (value, wanted, _, report) => {
    if (wanted && Array.isArray(value) && value.some((item, i) => value.slice(0, i).some(other => equal(item, other)))) report('同じ項目が 2 つ以上ある')
  },
  items: (value, schema, _, __, check) => { if (Array.isArray(value)) value.forEach((item, i) => check(item, schema, i)) },
  minProperties: (value, limit, _, report) => { if (isObject(value) && Object.keys(value).length < limit) report(`項目が ${limit} 件より少ない`) },
  required: (value, keys, _, report) => {
    if (isObject(value)) for (const key of keys) if (!Object.hasOwn(value, key)) report(`必須の項目が無い: ${key}`)
  },
  properties: (value, schemas, _, __, check) => {
    if (isObject(value)) for (const [key, schema] of Object.entries(schemas)) if (Object.hasOwn(value, key)) check(value[key], schema, key)
  },
  additionalProperties: (value, extra, schema, report, check) => {
    if (!isObject(value)) return
    for (const key of Object.keys(value)) {
      if (Object.hasOwn(schema.properties ?? {}, key)) continue
      if (extra === false) report(`知らない項目: ${key}`)
      else if (extra !== true) check(value[key], extra, key)
    }
  },
  propertyNames: (value, schema, _, __, check) => { if (isObject(value)) for (const key of Object.keys(value)) check(key, schema, key) },
  allOf: (value, schemas, _, __, check) => { for (const schema of schemas) check(value, schema) },
  anyOf: (value, schemas, _, report, check) => {
    if (!schemas.some(schema => check.quiet(value, schema))) report('どの形にも合わない')
  },
  oneOf: (value, schemas, _, report, check) => {
    const count = schemas.filter(schema => check.quiet(value, schema)).length
    if (count !== 1) report(count ? '2 つ以上の形に合う' : 'どの形にも合わない')
  },
  not: (value, schema, _, report, check) => { if (check.quiet(value, schema)) report('許されない形') },
  if: (value, condition, schema, _, check) => {
    const next = check.quiet(value, condition) ? schema.then : schema.else
    if (next !== undefined) check(value, next)
  },
  then: () => {},
  else: () => {}
}

// 違反の一覧を [{ path, keyword, message }] で返す。path は JSON Pointer。
export function validateSchema(root, value) {
  const problems = []
  const seen = new Set()
  function known(schema) {
    if (typeof schema === 'boolean' || seen.has(schema)) return
    seen.add(schema)
    for (const key of Object.keys(schema)) {
      if (key !== '$ref' && !annotations.has(key) && !Object.hasOwn(rules, key)) throw Error(`Unsupported schema keyword: ${key}`)
    }
  }
  function resolve(reference) {
    if (!reference.startsWith('#/')) throw Error(`Unsupported schema reference: ${reference}`)
    const found = reference.slice(2).split('/').reduce((node, part) => node?.[part.replaceAll('~1', '/').replaceAll('~0', '~')], root)
    if (found === undefined) throw Error(`Missing schema reference: ${reference}`)
    return found
  }
  function run(data, schema, path, report) {
    if (schema === true) return
    if (schema === false) return report(path, 'false', '置けない')
    known(schema)
    const check = (child, next, key) => run(child, next, key === undefined ? path : `${path}/${pointer(key)}`, report)
    check.quiet = (child, next) => {
      let clean = true
      run(child, next, path, () => { clean = false })
      return clean
    }
    if (schema.$ref !== undefined) run(data, resolve(schema.$ref), path, report)
    for (const [keyword, expected] of Object.entries(schema)) {
      if (Object.hasOwn(rules, keyword)) rules[keyword](data, expected, schema, message => report(path, keyword, message), check)
    }
  }
  run(value, root, '', (path, keyword, message) => problems.push({ path: path || '/', keyword, message }))
  return problems
}
