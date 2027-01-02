// Prepare and render submitted observations. Never run code from a patch or call a provider.
import { createHash } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

const severity = ['Critical', 'High', 'Medium', 'Low']
const views = ['implementation', 'testing', 'security', 'architecture', 'frontend']
const utf8 = new TextDecoder('utf-8', { fatal: true })
const maxInputBytes = 16 * 1024 * 1024
function requireThat(value, message) {
  if (!value) throw Error(message)
}
function checkIndexSize(bytes) {
  requireThat(bytes <= maxInputBytes, 'Review index exceeds 16 MiB. Pause this task and confirm the scope under the same task ID. Do not create another task.')
}
function plain(value) {
  requireThat(typeof value === 'string' && value.trim() && !/[\x00-\x1f\x7f\u2028\u2029]/.test(value),
    'Expected a nonempty single line')
  // Keep supplied strings inert in Markdown output.
  return value.replace(/[\\`*_{}\[\]()<>#+.!|~&-]/g, '\\$&')
}

function readInput(path) {
  const info = lstatSync(path)
  requireThat(info.isFile() && info.nlink === 1 && info.size <= maxInputBytes,
    'Expected an unlinked input file of at most 16 MiB. Pause this task and confirm the scope under the same task ID.')
  const raw = readFileSync(path)
  const text = utf8.decode(raw)
  requireThat(text.trim() && !text.includes('\0'), 'Empty or binary input')
  return { text, sha256: createHash('sha256').update(raw).digest('hex') }
}

// Accept text hunks from unified Git patches. Paths are labels only and are never opened.
function describeDiff({ text, sha256 }) {
  // Iterate lazily so a patch with millions of short lines can stop early.
  const lines = text.matchAll(/([^\n]*?)(?:\r?\n|$)/g)
  const changes = []
  let changeBytes = 0
  function addChange(path, side, line) {
    const change = { path, side, line }
    // Compact records give a lower bound before formatting the complete index.
    changeBytes += Buffer.byteLength(JSON.stringify(change))
    checkIndexSize(changeBytes)
    changes.push(change)
  }
  let file, oldFile, newFile, hunk = false
  function label(raw, prefix) {
    if (raw === '/dev/null') return null
    requireThat(raw.startsWith(prefix), 'Expected unquoted a/ and b/ paths')
    const name = raw.slice(2)
    requireThat(name.split('/').every(part => part && part !== '.' && part !== '..' &&
      !/[:\\\x00-\x1f]/.test(part)), 'Invalid patch path')
    return name
  }
  for (const [, line] of lines) {
    if (line.startsWith('diff --git ')) {
      requireThat(!file || hunk, 'Unsupported non-text change')
      file = line
      oldFile = newFile = null
      hunk = false
    } else if (line.startsWith('--- ')) {
      oldFile = label(line.slice(4).replace(/\t$/, ''), 'a/')
      const header = lines.next().value?.[1]
      requireThat(header?.startsWith('+++ '), 'Missing new file header')
      newFile = label(header.slice(4).replace(/\t$/, ''), 'b/')
      requireThat(oldFile || newFile, 'Missing file name')
    } else if (line.startsWith('@@ ')) {
      const match = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/.exec(line)
      requireThat(match && (oldFile || newFile), 'Malformed hunk')
      let [, oldLine, removed, newLine, added] = match.map(n => n === undefined ? 1 : Number(n))
      requireThat([oldLine, removed, newLine, added].every(Number.isSafeInteger), 'Invalid line count')
      while (removed > 0 || added > 0) {
        const row = lines.next().value?.[1]
        if (row === '\\ No newline at end of file') continue
        requireThat(row && [' ', '-', '+'].includes(row[0]), 'Incomplete hunk')
        if (row[0] === '-') addChange(oldFile, 'old', oldLine)
        if (row[0] === '+') addChange(newFile, 'new', newLine)
        if (row[0] !== '+') { removed--; oldLine++ }
        if (row[0] !== '-') { added--; newLine++ }
        requireThat(removed >= 0 && added >= 0, 'Inconsistent hunk')
      }
      hunk = true
    } else {
      requireThat(!line || /^(index |new file mode |deleted file mode |old mode |new mode |similarity index |rename (from|to) |\\ No newline at end of file$)/.test(line),
        'Unsupported patch format')
    }
  }
  requireThat(hunk && changes.length && changes.every(c => c.path && c.line > 0), 'No reviewable changes')
  return { sha256, views, changes }
}

function render(index, result) {
  requireThat(result.sha256 === index.sha256, 'Results are for a different patch')
  requireThat(Array.isArray(result.reviews) && result.reviews.length === views.length &&
    views.every(v => result.reviews.some(r => r.view === v)), 'Supply each review perspective once')
  const locations = new Set(index.changes.map(c => JSON.stringify([c.path, c.side, c.line])))
  const items = []
  const coverage = []
  let skipped = false
  for (const row of result.reviews) {
    requireThat(['EXECUTED', 'SKIPPED', '対象外'].includes(row.status) && Array.isArray(row.findings),
      'Missing status or findings')
    requireThat(row.status === 'EXECUTED' || !row.findings.length, 'Unevaluated view has findings')
    if (row.status === 'SKIPPED') skipped = true
    coverage.push(`- ${row.view}　${row.status}　${plain(row.basis)}`)
    for (const f of row.findings) {
      requireThat(severity.includes(f.severity) && Number.isInteger(f.confidence) &&
        f.confidence >= 0 && f.confidence <= 100, 'Invalid severity or confidence')
      requireThat(locations.has(JSON.stringify([f.path, f.side, f.line])), 'Finding outside the supplied changes')
      items.push({ ...f, view: row.view, issue: plain(f.issue), evidence: plain(f.evidence), fix: plain(f.fix) })
    }
  }
  const visible = items.filter(f => f.confidence >= 60)
    .sort((a, b) => severity.indexOf(a.severity) - severity.indexOf(b.severity))
  const uncertain = items.filter(f => f.confidence < 60 && f.severity === 'Critical')
  const summary = ['# ローカル差分レビュー', '', `差分 SHA-256　${index.sha256}`, '',
    '## 指摘と改善提案', '']
  for (const [i, f] of visible.entries()) {
    summary.push(`### CR-${String(i + 1).padStart(3, '0')}　${f.severity}　${f.issue}`, '',
      `- 観点　${f.view}（信頼度 ${f.confidence}）`, `- 箇所　${plain(f.path)}　${f.side} ${f.line} 行目`,
      `- 根拠　${f.evidence}`, `- 提案　${f.fix}`, '')
  }
  if (!visible.length) summary.push('掲載対象の指摘なし。', '')
  summary.push('## 観点別の確認範囲', '', ...coverage, '', '## 未確認事項と制約', '',
    `- 低信頼のため除外　${items.length - visible.length - uncertain.length} 件`,
    '- テスト・ビルドは未実施。PR 投稿、外部照会、マージ可否の確定は対象外。')
  for (const f of uncertain) summary.push(`- 要人間確認（低信頼）　${plain(f.path)}　${f.side} ${f.line} 行目　${f.issue}`)
  if (skipped) summary.push('- SKIPPED の観点は未確認。')
  requireThat(Array.isArray(result.nextTests) && result.nextTests.length, 'Specify the next tests')
  const tests = ['# 次のテスト（未実施）', '', `差分 SHA-256　${index.sha256}`, '',
    ...result.nextTests.map(item => `- [ ] ${plain(item)}`)]
  return { 'review-summary.md': summary.join('\n') + '\n', 'next-tests.md': tests.join('\n') + '\n' }
}

function main() {
  const { values, positionals } = parseArgs({ allowPositionals: true,
    options: { root: { type: 'string' }, task: { type: 'string' }, apply: { type: 'boolean' } } })
  const [mode] = positionals
  requireThat(positionals.length === 1 && ['prepare', 'report'].includes(mode) && values.root?.trim() &&
    /^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(values.task ?? '') && !values.task.endsWith('.'),
    'Expected prepare|report --root <repo> --task <ID> [--apply]')
  const root = resolve(values.root)
  function safe(relative) {
    let target = root
    for (const part of ['', '.agent', '.local', 'work', values.task, ...relative.split('/')]) {
      target = join(target, part)
      const info = lstatSync(target, { throwIfNoEntry: false })
      if (info) requireThat(!info.isSymbolicLink() && realpathSync.native(target) === target, 'Unexpected link')
    }
    return target
  }
  const read = rel => readInput(safe(rel))
  const progress = read('progress.md')
  const index = describeDiff(read('inputs/changes.diff'))
  const indexPath = 'workspace/review-input.json'
  const serialized = JSON.stringify(index, null, 2) + '\n'
  checkIndexSize(Buffer.byteLength(serialized))
  let outputs
  if (mode === 'prepare') outputs = { [indexPath]: serialized }
  else {
    requireThat(read(indexPath).text === serialized, 'Patch or index changed')
    outputs = render(index, JSON.parse(read('workspace/review-results.json').text))
  }
  for (const path of Object.keys(outputs)) {
    requireThat(!lstatSync(safe(path), { throwIfNoEntry: false }), 'Output already exists: ' + path)
  }
  if (values.apply) {
    requireThat(read('progress.md').sha256 === progress.sha256 &&
      read('inputs/changes.diff').sha256 === index.sha256, 'Input changed')
    if (mode === 'prepare') mkdirSync(safe('workspace'), { recursive: true })
    for (const [path, text] of Object.entries(outputs)) writeFileSync(safe(path), text, { flag: 'wx' })
  }
  console.log(JSON.stringify({ preview: !values.apply, task: values.task, sha256: index.sha256,
    changedLines: index.changes.length, outputs: Object.keys(outputs) }))
}

try { main() } catch (error) {
  console.error(error instanceof SyntaxError ? 'Invalid JSON' : error.message)
  process.exitCode = 1
}
