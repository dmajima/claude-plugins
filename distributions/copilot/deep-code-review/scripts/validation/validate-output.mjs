// Validate reports from stdin. Never echo unmatched values or credentials.
import { readFileSync } from 'node:fs'

const text = readFileSync(0, 'utf8')
let reportText = text
function fail(message) {
  console.error(message)
  process.exitCode = 1
}
if (process.argv[2] === 'spec') {
  let spec
  try { spec = JSON.parse(text) } catch {
    console.error('Invalid JSON')
    process.exit(1)
  }
  // Scan decoded values too, including JSON escapes such as a tab after Basic.
  reportText = JSON.stringify(spec).replace(/\\[nrt]/g, ' ')
  const nonempty = v => typeof v === 'string' && v.trim().length > 0
  if (!nonempty(spec?.expected_behavior_summary)) fail('Expected a summary')
  for (const key of ['requirements', 'acceptance_criteria', 'conflicts']) {
    if (!Array.isArray(spec?.[key]) || !spec[key].every(nonempty)) fail('Expected a string array for ' + key)
  }
  if (!Array.isArray(spec?.sources_used)) fail('Expected sources_used array')
  else {
    const expected = new Map([
      ['spec', 1], ['description-section', 2], ['external-link', 3], ['description-path', 4],
      ['comment', 5], ['bot-comment', 6], ['commit-message', 7]
    ])
    let previous = 1
    for (const source of spec.sources_used) {
      if (!expected.has(source?.type) || source.priority !== expected.get(source.type) ||
          source.priority < previous) {
        fail('Invalid source type or priority order')
        continue
      }
      previous = source.priority
      if (source.type === 'external-link' && !['success', 'failure', 'skipped'].includes(source.fetch_status))
        fail('Missing external fetch status')
    }
  }
} else if (process.argv[2] === 'env') {
  const sections = text.replace(/\r\n?/g, '\n').split(/^(?= {0,3}#{1,6}[ \t])/m).map(s => s.trim())
  const title = sections.findIndex(s => /^## env-setup 結果[ \t]*$/m.test(s))
  const report = []
  for (const section of sections.slice(title + 1)) {
    if (/^#{1,2}[ \t]/.test(section)) break
    report.push(section)
  }
  const results = report.filter(s => /^### (?:既にインストール済み|未インストール|インストール実行|インストール失敗(?:・要対応)?)[ \t]*(?:\n|$)/.test(s))
  const hasBody = section => section.includes('\n') && section.slice(section.indexOf('\n') + 1).trim().length > 0
  if (title < 0 || !results.length || !results.every(hasBody))
    fail('Missing setup report heading or body')
  if (results.some(s => /^### インストール失敗/.test(s)) &&
      !report.some(s => /^### 推奨アクション[ \t]*\n/.test(s) && hasBody(s)))
    fail('Missing action on failure')
} else {
  console.error('Expected spec or env')
  process.exit(2)
}
// Keep in sync with references/comment-sanitization-patterns.md and comments/redact.sh.
const credentials = [
  /Bearer\s+[A-Za-z0-9_+/=.-]+|Basic\s+[A-Za-z0-9+/=]{8,}/i,
  /gh[opsur]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{73,}/i,
  /eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}/,
  /AKIA[0-9A-Z]{16}|AIza[\w-]{35}|xox[baprs]-[0-9A-Za-z-]{10,}/i,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /(?:password|token|secret|api[_-]?key|authorization|accountkey|sharedaccesskey|[?&](?:sig|se|sp|st))["']?\s*[:=]\s*["']?(?!(?:Bearer|Basic)\s+\*{3})[^\s"'*<>]+/i
]
if (credentials.some(pattern => pattern.test(reportText)))
  fail('Potential credentials in report')
