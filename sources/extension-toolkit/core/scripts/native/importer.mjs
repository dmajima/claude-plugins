// 取り込みと取り込み直し。前回の変換、今回の変換、今の正本の 3 つを比べ、書き足した内容を失わない。
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { catalogs, commitOf, compareVersions, coreOf, gitBlobs, gitOptions, gitText, gitTree, importOf, json, parse, read, readBytes, runGit, sha256, tryGit } from './files.mjs'
import { convertLegacy } from './convert.mjs'
import { readLedger } from './ledger.mjs'
import { isText } from './text.mjs'

const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

// 順に意味の無い、名前の並び（targets.json の一覧と、キーワードなど）。ほかの並び（引数、例文など）は、両方で変わったら人が決める。
const nameLists = /^\/(?:skills|mcpServers|features|shared|keywords|os|targets\/[^/]+\/(?:required|optional)|restrictions\/[^/]+)$/

// JSON は項目ごとに併合する。名前の並びは、足したものと外したものを両方から集める。衝突した項目の値は、ours にして返す。
export function mergeJson(base, ours, theirs, path = '') {
  if (same(ours, theirs) || same(base, theirs)) return { value: ours, conflicts: [] }
  if (same(base, ours)) return { value: theirs, conflicts: [] }
  if (isObject(ours) && isObject(theirs)) {
    const value = {}, conflicts = []
    for (const key of [...new Set([...Object.keys(ours), ...Object.keys(theirs)])]) {
      const merged = mergeJson(base?.[key], ours[key], theirs[key], `${path}/${key}`)
      conflicts.push(...merged.conflicts)
      if (merged.value !== undefined) value[key] = merged.value
    }
    return { value, conflicts }
  }
  const words = list => Array.isArray(list) && list.every(item => typeof item === 'string')
  if (nameLists.test(path) && words(ours) && words(theirs) && (base === undefined || words(base))) {
    const before = base ?? []
    return { value: [...ours.filter(item => !before.includes(item) || theirs.includes(item)), ...theirs.filter(item => !before.includes(item) && !ours.includes(item))], conflicts: [] }
  }
  // 版は、旧構成の版より新構成の版が上なら、そのまま残す。
  if (path === '/version') { try { if (compareVersions(ours, theirs) > 0) return { value: ours, conflicts: [] } } catch { /* 下で衝突にする */ } }
  return { value: ours, conflicts: [path || '/'] }
}

// favor が 'ours' なら、衝突した箇所だけ今の正本を残し、ほかの変更は取り込む。
function mergeText(base, ours, theirs, favor) {
  const folder = mkdtempSync(join(tmpdir(), 'merge-'))
  try {
    const paths = [['ours', ours], ['base', base], ['theirs', theirs]].map(([name, data]) => {
      const path = join(folder, name)
      writeFileSync(path, data)
      return path
    })
    try {
      return { data: execFileSync('git', ['merge-file', '-p', favor === 'ours' ? '--ours' : '--diff3', '-L', '今の正本', '-L', '前回の変換', '-L', '今回の変換', ...paths], { ...gitOptions(), cwd: folder }), clean: true }
    } catch (error) {
      if (typeof error.status !== 'number' || error.status < 0 || error.status > 127 || !error.stdout) throw error
      return { data: error.stdout, clean: false }
    }
  } finally { rmSync(folder, { recursive: true, force: true }) }
}

const orHead = from => from === undefined ? '。この枝の内容を取り込むなら --from HEAD' : ''

// 取り込み元。main の先頭か、--from のコミット。
export function resolveSource(root, name, given) {
  const candidates = given ? [given] : ['origin/main', 'main', 'HEAD']
  for (const revision of candidates) {
    const commit = commitOf(root, revision)
    if (!commit) continue
    const tree = tryGit(root, 'rev-parse', '--verify', '--quiet', `${commit}:./plugins/${name}`)
    if (!tree) throw Error(`${revision} に plugins/${name} が無い`)
    return { commit, tree, revision }
  }
  throw Error(`取り込み元のコミットが無い: ${candidates.join('、')}`)
}

// 前回の取り込み元。コミットが無くなっていれば（まとめてマージした後など）、同じ内容の plugins/<名前> を持つコミットを探す。
function previousSource(root, name, { commit, tree }) {
  if (commitOf(root, commit)) return commit
  const candidates = (tryGit(root, 'log', '--all', '--format=%H', '--', `plugins/${name}`) ?? '').split('\n').filter(Boolean)
  const input = candidates.map(id => `${id}:./plugins/${name}\n`).join('')
  const found = input ? runGit(root, ['cat-file', '--batch-check=%(objectname)'], input).toString().split('\n') : []
  const at = found.indexOf(tree)
  if (at < 0) throw Error(`前回の取り込み元 ${commit} が、このリポジトリに無い。履歴を取得してからやり直す`)
  return candidates[at]
}

export function convertAt(root, name, commit) {
  const tree = gitTree(root, commit, `plugins/${name}`)
  for (const { mode, path } of tree) if (mode !== '100644') throw Error(`mode が 100644 でない: ${path}（${mode}）`)
  const blobs = gitBlobs(root, tree.map(entry => entry.oid))
  const files = new Map(tree.map(entry => [entry.path, blobs.get(entry.oid)]))
  const entries = { markets: {} }
  for (const [target, key] of [['claude-code', 'claude'], ['codex', 'codex']]) {
    const text = gitText(root, commit, catalogs[target])
    const data = text ? parse(text, catalogs[target]) : null
    if (data) entries.markets[target] = data.name
    entries[key] = data?.plugins?.find(entry => entry.name === name)
  }
  // 登録の仕方は、ルートの README の案内から採る。GitHub の URL は、どのホストでも使える <所有者>/<名前> にする。
  entries.place = /marketplace add (?:https:\/\/github\.com\/)?([\w.-]+\/[\w.-]+?)(?:\.git)?(?=[\s`'")]|$)/m.exec(gitText(root, commit, 'README.md') ?? '')?.[1]
  return convertLegacy(name, files, entries)
}

// 2 つの内容で違う所。JSON なら、項目の場所まで示す。
const changedAt = (a, b, path = '') => same(a, b) ? []
  : (isObject(a) && isObject(b)) || (Array.isArray(a) && Array.isArray(b)) ? [...new Set([...Object.keys(a), ...Object.keys(b)])].flatMap(key => changedAt(a[key], b[key], `${path}/${key}`)) : [path || '/']
function sayChange(before, after) {
  if (before === undefined) return '足された'
  if (after === undefined) return '無くなった'
  const value = content => { try { return typeof content === 'string' ? JSON.parse(content) : content } catch { return content } }
  const places = changedAt(value(before), value(after))
  return places.length === 1 && places[0] === '/' ? '変わった' : `変わった（${places.slice(0, 5).join('、')}${places.length > 5 ? ` ほか ${places.length - 5} か所` : ''}）`
}

// 前回の変換と比べた、人が確かめる箇所。変換しないものは、正本に比べる相手が無いので、変わったことをここで知らせる。
// 前回から変わったか増えたものには fresh を付けて、先に並べる。
function reviewSince(previous, next) {
  if (!previous) return next.review
  const place = item => JSON.stringify([item.path, item.key])
  const [before, after] = [previous, next].map(({ left }) => new Map(left.map(item => [place(item), item])))
  const changed = [...new Set([...before.keys(), ...after.keys()])].sort().filter(name => !same(before.get(name)?.value, after.get(name)?.value)).map(name => {
    const { path, key } = after.get(name) ?? before.get(name)
    return { path, reason: `前回の取り込みから、${key ? `${key} が` : ''}${sayChange(before.get(name)?.value, after.get(name)?.value)}。変換しないので、新構成の対応する所に、人が反映する`, fresh: true }
  })
  const known = new Map()
  const key = ({ path, reason }) => JSON.stringify([path, reason])
  for (const item of previous.review) known.set(key(item), (known.get(key(item)) ?? 0) + 1)
  const rest = next.review.map(item => {
    const count = known.get(key(item)) ?? 0
    known.set(key(item), count - 1)
    return count > 0 ? item : { ...item, fresh: true }
  })
  return [...changed, ...rest.filter(item => item.fresh), ...rest.filter(item => !item.fresh)]
}

const digestsOf = files => Object.fromEntries([...files].map(([path, data]) => [path, sha256(data)]))

// 計画だけを作る。{ changes, kept, conflicts, review, notes, record, again, source }
// ours は、衝突したときに今の正本を残すファイル。衝突した箇所だけを残し、同じファイルのほかの変更は取り込む。
export function planImport(root, name, { from, keepExisting = false, ours = [] } = {}) {
  const source = resolveSource(root, name, from)
  // 凍結の検査は、この枝にコミットされた旧構成と比べる。取り込み元だけが進んでいると、取り込んでも合わない。
  if (tryGit(root, 'rev-parse', '--verify', '--quiet', `HEAD:./plugins/${name}`) !== source.tree) {
    throw Error(`取り込み元（${source.revision} の ${source.commit.slice(0, 12)}）の plugins/${name} が、この枝にコミットされているものと違う。先に ${source.revision} をこの枝へ取り込んでから、やり直す${orHead(from)}`)
  }
  const recordPath = importOf(name)
  const text = read(root, recordPath)
  const notes = []
  let record = text === null ? null : parse(text, recordPath)
  const next = convertAt(root, name, source.commit)
  let converted = null
  if (record) converted = convertAt(root, name, previousSource(root, name, record.source))
  else {
    // 取り込みの記録だけが無いときは、台帳にある前回の取り込み元から変換し直す。初回とみなすと、旧構成の変更を取り込み損ねる。
    const last = readLedger(root, name)?.events.findLast(event => event.type === 'imported')
    if (last) {
      converted = convertAt(root, name, previousSource(root, name, last.source))
      record = { source: last.source, files: digestsOf(converted.files) }
      notes.push(`取り込みの記録（${recordPath}）が無いので、台帳にある前回の取り込み元 ${last.source.commit.slice(0, 12)} から変換し直した`)
    }
  }
  const previous = converted?.files
  // 読んだものの要約値。書く前に、変わっていないことを確かめ直す（計画の間に復元が進むと、「変えない」とみなしたものが古くなる）。
  const seen = new Map([[recordPath, text === null ? null : sha256(text)]])
  const changes = [], kept = [], conflicts = [], merged = [], review = reviewSince(converted, next)
  const digests = {}
  const chosen = new Set()
  // 衝突。--ours で指定したファイルなら、keep が返す内容を使う。
  const conflict = (path, reason, { preview, keep } = {}) => {
    if (!ours.includes(path)) return conflicts.push({ path, reason, ...(preview && { preview }) })
    chosen.add(path)
    kept.push({ path, reason: `指定により、今の内容を残した（${reason}）` })
    const data = keep?.()
    const current = readBytes(root, path)
    if (data && !data.equals(current)) {
      changes.push({ path, before: current, after: data })
      merged.push(path)
    }
  }
  for (const path of [...new Set([...next.files.keys(), ...Object.keys(record?.files ?? {})])].sort()) {
    const current = readBytes(root, path)
    seen.set(path, current && sha256(current))
    const incoming = next.files.get(path) ?? null
    const known = record?.files[path]
    if (incoming) digests[path] = sha256(incoming)
    const untouched = current !== null && known !== undefined && sha256(current) === known
    const upstreamSame = known !== undefined && incoming !== null && sha256(incoming) === known
    const write = after => { if (!(current === null && after === null) && !(current && after && current.equals(after))) changes.push({ path, before: current, after }) }
    if (current && incoming && current.equals(incoming)) continue
    if (known === undefined) {
      if (current === null) write(incoming)
      else if (keepExisting) kept.push({ path, reason: '先に書いてあった内容を残す' })
      else conflict(path, '変換の結果と違う内容が、既に置いてある')
      continue
    }
    if (incoming === null) {
      if (current === null) continue
      if (untouched) write(null)
      else conflict(path, '旧構成で無くなったが、新構成で手を入れている')
      continue
    }
    if (current === null) {
      if (upstreamSame) kept.push({ path, reason: '新構成で外したままにする' })
      else conflict(path, '新構成で外したファイルが、旧構成で変わった')
      continue
    }
    if (untouched) { write(incoming); continue }
    const before = previous?.get(path)
    // 前回の取り込みの後に、変換の規則が変わっている。前回の変換の結果はもう作れないので、新しい規則の分は併合に現れない。
    if (before && sha256(before) !== known) review.unshift({ path, reason: '変換の規則が前回から変わったが、手を入れたファイルなので反映していない。今回の変換の結果と見比べる', fresh: true })
    if (upstreamSame || (before && before.equals(incoming))) { kept.push({ path, reason: '旧構成が変わっていないので、手を入れた内容を残す' }); continue }
    const accept = data => {
      if (data.equals(current)) return kept.push({ path, reason: '旧構成の変更は、今の内容に既に入っている' })
      write(data)
      merged.push(path)
    }
    if (path.endsWith('.json') && before) {
      const result = mergeJson(parse(before.toString('utf8'), path), parse(current.toString('utf8'), path), parse(incoming.toString('utf8'), path))
      const data = Buffer.from(json(result.value))
      if (result.conflicts.length) conflict(path, `両方で変わった項目: ${result.conflicts.join('、')}`, { keep: () => data })
      else accept(same(result.value, parse(current.toString('utf8'), path)) ? current : data)
      continue
    }
    if (!isText(path, current) || !before) { conflict(path, '両方で変わった。自動では併合できない'); continue }
    const result = mergeText(before, current, incoming)
    if (result.clean) accept(result.data)
    else conflict(path, '同じ箇所が両方で変わった', { preview: result.data.toString('utf8'), keep: () => mergeText(before, current, incoming, 'ours').data })
  }
  const unused = ours.filter(path => !chosen.has(path))
  if (unused.length) throw Error(`--ours で指定したファイルは、衝突していない: ${unused.join('、')}。綴りを確かめるか、指定を外す`)
  const updated = { formatVersion: 1, plugin: name, source: { commit: source.commit, tree: source.tree }, files: digests }
  const version = parse(next.files.get(`${coreOf(name)}/plugin.json`).toString('utf8'), 'plugin.json').version
  return { changes, kept, conflicts, merged, review, notes, seen, record: { path: recordPath, before: text === null ? null : Buffer.from(text), after: Buffer.from(json(updated)) }, again: record !== null, source: { ...source, version }, legacy: [...next.files.keys()].length }
}

