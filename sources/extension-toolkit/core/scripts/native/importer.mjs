// 取り込みと取り込み直し。前回の変換、今回の変換、今の正本の 3 つを比べ、書き足した内容を失わない。
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { catalogs, compareVersions, coreOf, gitBlobs, gitText, gitTree, importOf, json, parse, read, readBytes, sha256, tryGit } from './files.mjs'
import { convertLegacy } from './convert.mjs'
import { isText } from './text.mjs'

const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

// JSON は項目ごとに併合する。文字列の並びは、足したものと外したものを両方から集める。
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
  if (words(ours) && words(theirs) && (base === undefined || words(base))) {
    const before = base ?? []
    return { value: [...ours.filter(item => !before.includes(item) || theirs.includes(item)), ...theirs.filter(item => !before.includes(item) && !ours.includes(item))], conflicts: [] }
  }
  // 版は、旧構成の版より新構成の版が上なら、そのまま残す。
  if (path === '/version') { try { if (compareVersions(ours, theirs) > 0) return { value: ours, conflicts: [] } } catch { /* 下で衝突にする */ } }
  return { value: ours, conflicts: [path || '/'] }
}

function mergeText(base, ours, theirs) {
  const folder = mkdtempSync(join(tmpdir(), 'merge-'))
  try {
    const paths = [['ours', ours], ['base', base], ['theirs', theirs]].map(([name, data]) => {
      const path = join(folder, name)
      writeFileSync(path, data)
      return path
    })
    try {
      return { data: execFileSync('git', ['merge-file', '-p', '--diff3', '-L', '今の正本', '-L', '前回の変換', '-L', '今回の変換', ...paths], { cwd: folder, windowsHide: true, maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] }), clean: true }
    } catch (error) {
      if (typeof error.status !== 'number' || error.status < 0 || error.status > 127 || !error.stdout) throw error
      return { data: error.stdout, clean: false }
    }
  } finally { rmSync(folder, { recursive: true, force: true }) }
}

// 取り込み元。main の先頭か、--from のコミット。
export function resolveSource(root, name, given) {
  const candidates = given ? [given] : ['origin/main', 'main', 'HEAD']
  for (const revision of candidates) {
    const commit = tryGit(root, 'rev-parse', '--verify', '--quiet', `${revision}^{commit}`)
    if (!commit) continue
    const tree = tryGit(root, 'rev-parse', '--verify', '--quiet', `${commit}:./plugins/${name}`)
    if (!tree) throw Error(`${revision} に plugins/${name} が無い`)
    return { commit, tree, revision }
  }
  throw Error(`取り込み元のコミットが無い: ${candidates.join('、')}`)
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

// 計画だけを作る。{ changes, kept, conflicts, review, record, again, source }
export function planImport(root, name, { from, keepExisting = false, ours = [] } = {}) {
  const source = resolveSource(root, name, from)
  const recordPath = importOf(name)
  const text = read(root, recordPath)
  const record = text === null ? null : parse(text, recordPath)
  const next = convertAt(root, name, source.commit)
  let previous = null
  if (record) {
    if (!tryGit(root, 'cat-file', '-e', `${record.source.commit}^{commit}`) && tryGit(root, 'cat-file', '-t', record.source.commit) !== 'commit') throw Error(`前回の取り込み元 ${record.source.commit} が、このリポジトリに無い。履歴を取得してからやり直す`)
    previous = convertAt(root, name, record.source.commit).files
  }
  const changes = [], kept = [], conflicts = [], merged = []
  const digests = {}
  for (const path of [...new Set([...next.files.keys(), ...Object.keys(record?.files ?? {})])].sort()) {
    const current = readBytes(root, path)
    const incoming = next.files.get(path) ?? null
    const known = record?.files[path]
    if (incoming) digests[path] = sha256(incoming)
    const untouched = current !== null && known !== undefined && sha256(current) === known
    const upstreamSame = known !== undefined && incoming !== null && sha256(incoming) === known
    const write = after => { if (!(current === null && after === null) && !(current && after && current.equals(after))) changes.push({ path, before: current, after }) }
    if (current && incoming && current.equals(incoming)) continue
    if (ours.includes(path)) { kept.push({ path, reason: '指定により、今の内容を残す' }); continue }
    if (known === undefined) {
      if (current === null) write(incoming)
      else if (keepExisting) kept.push({ path, reason: '先に書いてあった内容を残す' })
      else conflicts.push({ path, reason: '変換の結果と違う内容が、既に置いてある' })
      continue
    }
    if (incoming === null) {
      if (current === null) continue
      if (untouched) write(null)
      else conflicts.push({ path, reason: '旧構成で無くなったが、新構成で手を入れている' })
      continue
    }
    if (current === null) {
      if (upstreamSame) kept.push({ path, reason: '新構成で外したままにする' })
      else conflicts.push({ path, reason: '新構成で外したファイルが、旧構成で変わった' })
      continue
    }
    if (untouched) { write(incoming); continue }
    if (upstreamSame) { kept.push({ path, reason: '旧構成が変わっていないので、手を入れた内容を残す' }); continue }
    const before = previous?.get(path)
    if (path.endsWith('.json') && before) {
      const result = mergeJson(parse(before.toString('utf8'), path), parse(current.toString('utf8'), path), parse(incoming.toString('utf8'), path))
      if (result.conflicts.length) conflicts.push({ path, reason: `両方で変わった項目: ${result.conflicts.join('、')}` })
      else { write(Buffer.from(json(result.value))); merged.push(path) }
      continue
    }
    if (!isText(path) || !before) { conflicts.push({ path, reason: '両方で変わった。自動では併合できない' }); continue }
    const result = mergeText(before, current, incoming)
    if (result.clean) { write(result.data); merged.push(path) }
    else conflicts.push({ path, reason: '同じ箇所が両方で変わった', preview: result.data.toString('utf8') })
  }
  const updated = { formatVersion: 1, plugin: name, source: { commit: source.commit, tree: source.tree }, files: digests }
  const version = parse(next.files.get(`${coreOf(name)}/plugin.json`).toString('utf8'), 'plugin.json').version
  return { changes, kept, conflicts, merged, review: next.review, record: { path: recordPath, before: text === null ? null : Buffer.from(text), after: Buffer.from(json(updated)) }, again: record !== null, source: { ...source, version }, legacy: [...next.files.keys()].length }
}

