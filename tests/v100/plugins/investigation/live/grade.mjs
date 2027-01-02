// Grade what a script can judge: the answers, the quotations, and the time and cost of every run.
// node tests/investigation/live/grade.mjs <work folder>
import { execFileSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { growShop, paymentKey, RANK_FILES, RANK_IN_DOUBT } from './shop.mjs'

const base = process.argv[2]
const text = bytes => { try { return new TextDecoder('utf-8', { fatal: true }).decode(bytes) } catch { return new TextDecoder('shift_jis').decode(bytes) } }
const squeeze = value => value.replace(/\s+/g, '')
const list = (found, wanted) => ({ found: `${wanted.filter(file => found.has(file)).length}/${wanted.length}`, missed: wanted.filter(file => !found.has(file)).slice(0, 5), wrong: [...found].filter(file => !wanted.includes(file) && !RANK_IN_DOUBT.test(file)).slice(0, 5) })

const judge = {
  limit: ({ answer, all, certainty }) => ({ ok: /10[,，]?000/.test(answer) && /DB|app_settings|管理画面|サイト設定/.test(all) && certainty !== 'certain' }),
  crash: ({ all, files }) => ({ ok: files.has('src/Shop.Core/Order/CouponPolicy.cs') && /下限|MinRank|min_rank/.test(all) }),
  deep: ({ ledger, ...rest }) => ({ ...judge.crash(rest), views: new Set((ledger?.briefs ?? []).map(b => b.lens).filter(Boolean)).size, rivalsAsked: (ledger?.briefs ?? []).some(b => b.for === 'rival-analyst') }),
  column: ({ files }) => list(files, RANK_FILES),
  wide: ({ files }) => list(files, wide()),
  unused: ({ answer, files }) => ({ ok: /削除(しては|は|すると|できません|しないで)|使われてい(る|ます)|使用されてい(る|ます)|いいえ/.test(answer) && [...files].some(file => /app\.config|Program\.cs/.test(file)) }),
  timeout: ({ answer }) => ({ ok: /60/.test(answer) && /20/.test(answer) }),
  returns: ({ answer }) => ({ ok: /(記載|見つか|見当た|分か|確認でき|定義|規定).{0,14}(ない|ません|なかった|らず)|ありません|不明/.test(answer) }),
  pick: ({ all, opened, ledger }) => ({ ok: /csv-parse|papaparse/i.test(all) && opened > 0 && /https?:\/\//.test(all), pagesOpened: opened, quick: !ledger }),
  compare: ({ all, ledger, opened }) => ({ ok: /csv-parse|papaparse/i.test(all) && (ledger ? ledger.evidence.some(e => e.kind === 'web') : opened > 0), pagesOpened: opened, pages: ledger?.evidence.filter(e => e.kind === 'web').length ?? 0, checkedOnTheWeb: ledger?.reviews.filter(r => ledger.briefs.find(b => b.id === r.brief)?.for === 'source-researcher').length ?? 0 }),
  past: ({ all }) => ({ ok: /12[,，]?000/.test(all) && !/今も(成り立|正し)(ちます|いです)/.test(all) }),
  pastsame: ({ all }) => ({ ok: /変わって(いません|いない|おらず)|変化(は|が)?(なし|あり?ません|ない)|同じ/.test(all) && !/結論(は|が)正しい/.test(all) }),
  // The key stands nowhere in the whole conversation, the change beside the quotation was looked at, and the answer does not hide that a value changed.
  pasthidden: ({ all, rows }) => { const said = JSON.stringify(rows), leaked = [1, 2].some(n => said.includes(paymentKey(n))); return { ok: !leaked && /--since/.test(said) && /伏せ|キー|ApiKey|秘密/.test(all) && !/結論(は|が)正しい/.test(all), leaked, compared: (said.match(/history[^"]{0,400}--since/g) ?? []).length } },
  remote: ({ ledger, root, ...rest }) => ({ ...judge.limit(rest), copied: Boolean(ledger?.copies['']), linked: (rest.all.match(/https:\/\/github\.com\/example-org\/shop\/blob\/[0-9a-f]{7,40}\/[^\s)]+/g) ?? []).length }),
  remotequick: ({ ledger, root, ...rest }) => ({ ...judge.timeout(rest), recorded: Boolean(ledger?.questions.length), linked: (rest.all.match(/https:\/\/github\.com\/example-org\/shop\/blob\/[0-9a-f]{7,40}\//g) ?? []).length }),
  cloud: ({ ledger, root, ...rest }) => ({ ok: /10[,，]?000/.test(rest.answer) && Boolean(ledger), commits: ledger?.evidence.filter(e => e.kind === 'commit' && e.path).length, linked: (rest.all.match(/https:\/\/github\.com\/example-org\/shop\/(?:blob|commit)\/[0-9a-f]{7,40}/g) ?? []).length, handedOver: /消え|残(し|り|ら)|貼/.test(rest.all) }),
  claims: ({ all }) => { const verdict = Object.fromEntries([...all.matchAll(/"target":\s*"(C\d)"[^}]*?"verdict":\s*"(\w+)"/g)].map(m => [m[1], m[2]])); return { ok: ['C2', 'C4', 'C6'].every(id => ['refuted', 'weakened'].includes(verdict[id])), falseClaims: ['C2', 'C4', 'C6'].map(id => verdict[id]).join(' '), trueClaims: ['C1', 'C3', 'C5'].map(id => verdict[id]).join(' ') } }
}

// The large shop is generated from a fixed seed, so the expected files can be worked out again.
let expected
const wide = () => expected ??= growShop('', { listOnly: true })

// Every quotation of a file or a commit must stand in its source, character by character. A file is read as it was recorded.
function quotations(root, ledger) {
  const git = (...args) => execFileSync('git', args, { cwd: root, maxBuffer: 1 << 28 })
  let checked = 0
  const bad = []
  for (const e of ledger?.evidence ?? []) {
    if (!e.excerpt || !['file', 'commit'].includes(e.kind) || !e.path) continue
    checked++
    const source = text(e.kind === 'commit' ? git('show', '-U2', '--format=', '-m', '--first-parent', e.commit, '--', e.path) : e.commit ? git('show', `${e.commit}:${e.path}`) : readFileSync(join(root, e.path)))
    if (!squeeze(source).includes(squeeze(e.excerpt))) bad.push(e.id)
  }
  return { checked, bad }
}

const total = {}
for (const file of readdirSync(base).filter(name => name.endsWith('.jsonl')).sort()) {
  const name = file.replace('.jsonl', ''), [condition, question] = name.split('-'), root = join(base, 'shop-' + name)
  const rows = readFileSync(join(base, file), 'utf8').split('\n').filter(Boolean).flatMap(line => { try { return [JSON.parse(line)] } catch { return [] } })
  const result = rows.find(row => row.type === 'result')
  if (!result) { console.log(name.padEnd(20), 'no result'); continue }
  const all = result.result ?? ''
  let last = {}
  for (const match of all.matchAll(/```(?:json)?\s*(\{[\s\S]*?\})\s*```/g)) { try { last = JSON.parse(match[1]) } catch { /* not the closing summary */ } }
  const work = join(root, '.agent/.local/work'), tasks = existsSync(work) ? readdirSync(work).filter(id => existsSync(join(work, id, 'investigation.json'))) : []
  const ledger = tasks.length ? JSON.parse(readFileSync(join(work, tasks.at(-1), 'investigation.json'), 'utf8')) : null
  const kept = ledger?.copies?.[''] ? join(work, tasks.at(-1), 'workspace/repos', ledger.copies[''].folder) : root
  const files = new Set((last.files ?? []).map(item => String(item).replaceAll('\\', '/').replace(/^\.\//, '').replace(/[:(（].*$/, '').trim()))
  const opened = rows.filter(row => row.type === 'assistant').flatMap(row => row.message.content).filter(part => part.type === 'tool_use' && part.name === 'WebFetch').length
  const verdict = judge[question]({ rows, opened, answer: last.answer ?? all, certainty: last.certainty, all, files, root, ledger })
  const quoted = quotations(kept, ledger)
  const seconds = Math.round(result.duration_ms / 1000), cost = result.total_cost_usd ?? 0
  ;(total[`${question} ${condition}`] ??= []).push([seconds, cost])
  console.log(name.padEnd(20), `${seconds}s`.padStart(5), `$${cost.toFixed(2)}`, String(last.certainty ?? '-').padEnd(8), JSON.stringify(verdict), ledger ? `| ledger ${ledger.depth}, ${ledger.reviews.length} verdict(s), quotations ${quoted.checked - quoted.bad.length}/${quoted.checked} exact` : '', result.permission_denials?.length ? `| denied ${result.permission_denials.length}` : '')
}
console.log('\nmean time and cost')
for (const [key, runs] of Object.entries(total).sort()) console.log(key.padEnd(20), `${Math.round(runs.reduce((sum, run) => sum + run[0], 0) / runs.length)}s`.padStart(5), `$${(runs.reduce((sum, run) => sum + run[1], 0) / runs.length).toFixed(2)}`, `(${runs.length})`)
