// Write a request that does not reveal what the author believes or how sure they are.
import { isEnvFile, need } from './files.mjs'
import { kindOf } from './kinds.mjs'
import { evaluate, hitsOf, pagesOf, pinOf } from './level.mjs'
import { namesIn } from './names.mjs'
import { isAlive } from './place.mjs'
import { sealed, unread } from './scan.mjs'
import { placeName, ROLE_NAMES, span, TYPE_NAMES, versionOf } from './words.mjs'

const shape = (brief, targets, web) => {
  const counter = web ? { kind: 'web', url: 'https://example.com/page', title: '題名', quote: '該当箇所', accessed: '2026-01-31', fact: '主張と食い違う点' }
    : { path: 'src/other.cs', lines: '10-24', expect: '範囲内にある短い語', fact: '主張と食い違う点' }
  return ['{ "reviews": [', `  { "brief": "${brief}", "target": "${targets[0]}", "verdict": "upheld | weakened | refuted | undecided",`,
    `    "tried": ["試したこと"], "opened": ["${web ? 'https://example.com/page' : 'src/example.cs:100-160'}"],`,
    `    "counter": [${JSON.stringify(counter)}],`, '    "note": "判断の理由" }', '] }'].join('\n')
}

// `now` is where the words stand today. The reviewer opens the file of today.
const cite = (item, dir, now) => {
  const repo = item.repo ? `[${item.repo}] ` : '', here = now?.lines && isAlive(now.state) && !item.pinned ? now : item
  if (item.kind === 'file') return `${repo}${here.path ?? item.path}:${span(here.lines)}` + (item.pinned ? `（版 ${item.at} の内容。主張がこの版についてのものなら、今のファイルが違っていても反例にはならない）` : '')
  if (item.kind === 'commit') return `${repo}コミット ${item.commit.slice(0, 12)}（${item.date.slice(0, 10)}「${item.subject}」）${item.path ?? ''}${item.stands === false && item.nature !== 'other' && !now?.isBack ? '（この変更は、今のファイルには残っていない）' : ''}`
  if (item.kind === 'doc') return `${dir}/${item.path}:${span(item.lines)}（渡された文書。書かれていることは示すが、実際の動きは示さない）`
  if (item.kind === 'web') return `${item.url}（${item.title}、${item.accessed} 閲覧）`
  if (item.kind === 'person') return `${item.who}（${item.when}）`
  return `${dir}/${item.path}:${span(item.lines)}`
}
const fence = text => {
  const ticks = '`'.repeat(Math.max(2, ...[...text.matchAll(/`+/g)].map(m => m[0].length)) + 1)
  return [ticks + 'text', text, ticks].join('\n')
}

export function issueBrief(state, { role, targets, lens, question, repos }) {
  const { ledger, hits } = state
  const { claims, opened } = evaluate(ledger, hits, state.states)
  const id = 'B' + (ledger.briefs.length + 1)
  const byId = new Map([...ledger.evidence, ...ledger.scans, ...ledger.claims].map(item => [item.id, item]))
  const pick = question ? ledger.questions.filter(q => q.id === question) : ledger.questions
  need(pick.length, 'no such question: ' + question)
  const root = repos.get('').root
  const dir = state.dir.replaceAll('\\', '/')
  // The reviewer has no shell, so history, other versions and statements must travel with the request. Files with secrets are not to be opened.
  const quote = key => {
    const item = byId.get(key)
    const closed = item.path && isEnvFile(item.path)
    const body = item.kind === 'commit' || item.pinned || closed ? item.excerpt : kindOf(item).typed ? item.quote : null
    return [`- ${key}: ${cite(item, dir, state.places?.get(key))}${closed ? '（開かない。値を伏せた引用で判断する）' : ''}`, ...(body ? ['', fence(body), ''] : [])]
  }
  const finish = (lines, extra = {}) => {
    const text = lines.join('\n') + '\n'
    ledger.briefs.push({ id, for: role, ...(lens && { lens }), ...(question && { q: question }), targets: Object.fromEntries((extra.targets ?? []).map(key => [key, pinOf(byId.get(key), ledger, hits)])), at: new Date().toISOString() })
    return { id, targets: [], text, ...extra, files: [{ name: `brief-${id}.md`, text }, ...(extra.files ?? [])] }
  }

  if (role === 'rival-analyst') {
    need(pick.length === 1, 'give --q with one question')
    const seen = ledger.evidence.filter(e => kindOf(e).observed || e.kind === 'person')
    need(seen.length, 'record the symptom first (kind run, log, data or person)')
    return finish([`# 別の原因の洗い出し ${id}`, '', `対象のルート: ${root}`, '', '## 起きていること', '', pick[0].text, '', '## 観測', '',
      ...seen.flatMap(e => [`- ${cite(e, dir)}`, '', fence(e.quote ?? e.excerpt), '']),
      '## 依頼', '', '調査担当の仮説は伝えない。症状と観測だけから、異なる層の原因候補を 3〜5 件挙げる。候補ごとに、真なら見えるはずの事実、偽なら見えないはずの事実、見分ける確認を 1 つずつ書く。'])
  }

  const web = role === 'source-researcher'
  // With --q alone the web role looks for new pages. Otherwise it checks the pages that claims rest on.
  const research = web && question && !targets
  const open = research ? [] : targets ?? choose(ledger, claims, pick, role, lens)
  for (const key of open) {
    need(byId.has(key), 'no such claim: ' + key)
    // The verdict stays with these words, so another opinion on them would change nothing.
    const final = claims.get(key).reasons.find(r => ['weakened', 'disputed'].includes(r.code))
    need(!final || claims.get(key).replacedBy, `${key} was ${final?.code === 'weakened' ? 'called overstated' : 'disputed'} by ${final?.ids.join(', ')}. Asking again cannot take that back. Write a new claim with "replaces": "${key}", then ask about that one`)
  }
  if (web) {
    need(research || open.length, 'no claim waits for this check. Give --q to look for new pages, or --targets to name the claims')
    const lines = research ? findSources(id, pick[0]) : checkSources(id, open.map(key => byId.get(key)), ledger, opened)
    const text = lines.join('\n')
    // This text goes to a role that searches the web. Known names stop it, doubtful ones are shown to the author.
    const { stop, look, told } = namesIn(text, state, repos)
    need(!stop.length, 'this request goes to a web search but contains private names: ' + stop.join(', ') + '. Reword it. If a name is public, list its site under "official", or ask the user and write the word under "public"')
    return finish(lines, { targets: open, doubtful: look, told })
  }

  const waiting = codes => ledger.claims.filter(c => !claims.get(c.id).replacedBy && claims.get(c.id).reasons.some(r => codes.includes(r.code))).map(c => c.id).join(', ')
  const blocked = waiting(['part-replaced']), judged = waiting(['weakened', 'disputed'])
  const weak = pick.map(q => q.answer).filter(key => key && ['guess', 'refuted'].includes(claims.get(key).level) && !claims.get(key).replacedBy).map(key => `${key} is ${claims.get(key).level}`).join(', ')
  need(open.length, `nothing to review for ${role}` + (blocked ? `. ${blocked} still rest on a claim that was rewritten. Rewrite them first` : '') + (judged ? `. ${judged} did not stand up to the last review. Write a new claim with "replaces" before asking again` : '') + (weak ? `. ${weak}. Look at show for what it lacks` : ''))
  if (ledger.depth === 'deep') need(lens, 'a deep investigation needs two views. Give --lens support or --lens counter')
  // The ledger holds the author's reading and earlier verdicts, so the request does not mention it. The path of a saved log
  // still shows the folder. The role is told to open nothing else there.
  const home = versionOf(repos.get(''))
  const lines = [`# 反証の依頼 ${id}`, '', `対象のルート: ${root}`, ...(home ? [`対象の版: ${home}`] : []),
    ...[...repos].filter(([name]) => name).flatMap(([name, repo]) => [`別のリポジトリ [${name}]: ${repo.root}`, ...(versionOf(repo) ? [`[${name}] の版: ${versionOf(repo)}`] : [])]),
    ...(lens ? [`見方: ${lens === 'support' ? '挙げられた根拠だけで主張が言えるか' : '主張と食い違う事実がないか'}`] : []), '']
  const listed = new Set()
  for (const q of ledger.questions) {
    const members = open.map(key => byId.get(key)).filter(c => c.q === q.id)
    if (!members.length) continue
    lines.push(`## 問い ${q.id}`, '', q.text, '', `求められていること: ${TYPE_NAMES[q.type]}`, '')
    if (q.assumed?.length) lines.push('置いた前提（問いをこう読んだ）:', ...q.assumed.map(text => `- ${text}`), '')
    if (q.checks?.length) lines.push('確認すべき項目:', ...q.checks.map(k => `- ${k.text}`), '')
    for (const c of members) lines.push(...claimLines(c, q, { ledger, hits, byId, quote, id, dir, listed, repos }), '')
  }
  lines.push('## 返す形式', '', `${open.join('、')} のそれぞれに 1 件ずつ書く。JSON だけを返す。反例がなければ \`counter\` は空の配列にする。上に挙げた根拠そのものが食い違うなら、\`{ "evidence": "E4", "fact": "食い違う点" }\` のように番号で示してよい。`, '', '```json', shape(id, open, false), '```')
  // Keep a copy of the list, because the ledger replaces its own file when hits are sorted again.
  const rows = hits.filter(h => listed.has(h)).map(h => [h.as ?? '未仕分け', `${h.repo ? `[${h.repo}] ` : ''}${h.path}:${h.line}`, [h.label, h.reason].filter(Boolean).join(' / '), (h.comment ? '（コメント）' : '') + h.text].join('\t'))
  return finish(lines, { targets: open, files: rows.length ? [{ name: `brief-${id}-hits.tsv`, text: '仕分け\t場所\t分類、理由\t内容\n' + rows.join('\n') + '\n' }] : [] })
}

const objectionsTo = (c, ledger) => [...new Set([...(c.against ?? []), ...ledger.reviews.filter(r => r.target === c.id).flatMap(r => r.counter ?? [])])]

function claimLines(c, q, { ledger, hits, byId, quote, id, dir, listed, repos }) {
  const lines = [`### 主張 ${c.id}（${ROLE_NAMES[c.role ?? 'fact']}）`, '', c.text, '', ...told(c, q)]
  if (c.depends?.length) lines.push(`リポジトリの外の値で変わると断っている点: ${c.depends.join(' / ')}`, '')
  if (c.dropped?.length) lines.push('前の文から外したことと、その理由（妥当かどうかも確かめる）:', '', ...c.dropped.map(text => `- ${text}`), '')
  lines.push('挙げられた根拠:', '')
  for (const key of c.supports ?? []) {
    if (key.startsWith('C')) lines.push(`- 主張 ${key}: ${byId.get(key).text}`)
    else if (key.startsWith('S')) lines.push('- ' + describeScan(byId.get(key), hits, ledger, repos))
    else lines.push(...quote(key))
  }
  const answered = new Set((c.settled ?? []).map(s => s.against))
  const objections = objectionsTo(c, ledger)
  if (answered.size) lines.push('', '退けた反例と、その理由（妥当かどうかも確かめる）:', '')
  for (const s of c.settled ?? []) lines.push(...quote(s.against), `  - 退けた理由: ${s.why}`, ...s.by.flatMap(quote).map(line => line && '  ' + line))
  if (objections.some(key => !answered.has(key))) lines.push('', '食い違うものとして挙がっている根拠:', '', ...objections.filter(key => !answered.has(key)).flatMap(quote))
  if (c.rivals?.length) lines.push('', '同じ症状を説明しうる別の見方と、それを退けた根拠:', '', ...c.rivals.flatMap(key => [`- 主張 ${key}: ${byId.get(key).text}`, ...objectionsTo(byId.get(key), ledger).flatMap(quote).map(line => line && '  ' + line)]))
  if (c.role === 'choice') {
    const used = [...new Set((q.matrix?.cells ?? []).flatMap(cell => cell.by ?? []))]
    lines.push('', '比較表:', '', ...matrixLines(q), '', '表の根拠:', '', ...used.flatMap(key => key.startsWith('C') ? [`- ${key}: ${byId.get(key).text}`] : quote(key)))
  }
  // An awkward search that the author did not cite must not stay unseen.
  const silent = ledger.scans.filter(s => s.q === c.q && !c.supports?.includes(s.id))
  if (['absent', 'complete'].includes(c.role) && silent.length) lines.push('', 'この問いで行い、上の根拠に挙げていない検索:', '', ...silent.map(s => '- ' + describeScan(s, hits, ledger, repos)))
  const rows = hitsOf(c, ledger, hits)
  if (rows.length) {
    rows.forEach(h => listed.add(h))
    lines.push('', `検索の全ヒットと仕分け: ${dir}/workspace/brief-${id}-hits.tsv（in が該当、out が対象外、unsure が要確認）`)
  }
  return lines
}

// The answer is shown to its reader in plainer words. They must not say more than the claim.
const told = (c, q) => q.answer === c.id && q.plain ? ['読む人に最初に見せる説明（主張より強いことや、違うことを言っていないかも見る）:', '', q.plain, ''] : []

// Pages, quotations and claims only. Nothing from the repository leaves with this request.
function checkSources(id, claims, ledger, opened) {
  // A page that another claim had opened need not be opened once more for a table or an objection.
  const own = c => pagesOf(c, ledger).filter(e => c.supports?.includes(e.id)), beside = c => pagesOf(c, ledger).filter(e => !c.supports?.includes(e.id) && !opened.has(e.id))
  const cited = new Set(claims.flatMap(c => [...own(c), ...beside(c)]).map(e => e.url.replace(/#.*$/, '')))
  const lines = [`# 外部資料の確認 ${id}`, '', `挙げられたページを開き直して確かめる。開くのは全部で ${cited.size + 4} ページまで（挙げられた ${cited.size} ページと、食い違いを探す 4 ページ）。同じページは 1 回だけ開き、そのページを挙げた主張をまとめて見る。上限に達したら、確かめられなかった主張を \`undecided\` にする。`, '']
  for (const c of claims) {
    const [pages, others] = [own(c), beside(c)]
    need(pages.length + others.length, `${c.id} rests on no web page that is still to be opened`)
    const show = e => [`- ${e.id}: ${cite(e)}${e.version ? `、対象の版 ${e.version}` : ''}`, '', fence(e.quote), '']
    const q = ledger.questions.find(item => item.id === c.q), official = [...new Set([...(q.official ?? []), ...(q.matrix?.options ?? []).flatMap(o => o.official ?? [])])]
    lines.push(`## 主張 ${c.id}`, '', `問い: ${q.text}${q.assumed?.length ? `（置いた前提: ${q.assumed.join(' / ')}）` : ''}`, '', c.text, '', ...told(c, q), ...(official.length ? [`公式とみなしている場所（妥当でなければ \`note\` に書く）: ${official.join(', ')}`, ''] : []), ...(pages.length ? ['挙げられたページ:', '', ...pages.flatMap(show)] : []),
      ...(others.length && c.role === 'choice' ? ['比較表（かっこの中の番号は、下のページを指す）:', '', ...matrixLines(q), ''] : []),
      ...(others.length ? [`${c.role === 'choice' ? '表のマス' : '反例や、別の見方を退けた根拠'}のページ（引用した文があり、使われ方と合っているかを見る）:`, '', ...others.flatMap(show)] : []))
  }
  return [...lines, '## 返す形式', '', `${claims.map(c => c.id).join('、')} のそれぞれに 1 件ずつ書く。JSON だけを返す。食い違いがなければ \`counter\` は空の配列にする。`, '', '```json', shape(id, claims.map(c => c.id), true), '```']
}

function findSources(id, q) {
  const { criteria = [], options = [] } = q.matrix ?? {}
  const found = { kind: 'web', url: 'https://example.com/page', title: '題名', quote: '該当箇所', accessed: '2026-01-31', version: '対象の版', fact: '読み取れる事実' }
  return [`# 外部資料の調査 ${id}`, '', '## 問い', '', q.text, '', ...(q.assumed?.length ? ['置いた前提:', ...q.assumed.map(text => `- ${text}`), ''] : []),
    ...(options.length ? ['## 候補', '', ...options.map(o => `- ${o.id} ${o.text}${o.version ? `（${o.version}）` : ''} 公式とみなす場所: ${(o.official ?? []).join(', ') || '未定'}`), ''] : []),
    ...(criteria.length ? ['## 判断基準', '', ...criteria.map(c => `- ${c.id} ${c.text}${c.must ? '（必須）' : ''}`), ''] : []),
    ...(q.official?.length ? [`公式とみなす場所: ${q.official.join(', ')}`, ''] : []),
    `開くのは全部で ${Math.max(6, options.length * 4 + 2)} ページまで。公式の説明書を先に開き、1 つのページから、関係する項目をまとめて拾う。上限に達したか、2 回探して見つからない項目は、そこで止めて \`gaps\` に書く。`, '',
    '## 返す形式', '', 'JSON だけを返す。見つけた箇所ごとに `evidence` を 1 件書き、`quote` は原文のまま写す。見つからなかった項目は `gaps` に書き、`needs` に試した検索語と開いた場所を書く。', '',
    '```json', JSON.stringify({ evidence: [found], gaps: [{ q: q.id, text: '見つからなかった項目', needs: '試した検索語と、開いた場所' }] }, null, 1), '```']
}

// Claims that carry the answer and still lack a valid result from this role.
function choose(ledger, claims, pick, role, lens) {
  const wanted = new Set()
  const byId = new Map(ledger.claims.map(c => [c.id, c]))
  const visit = id => {
    if (wanted.has(id) || !byId.has(id)) return
    wanted.add(id)
    for (const key of byId.get(id).supports ?? []) if (key.startsWith('C')) visit(key)
  }
  for (const q of pick) {
    if (q.answer) visit(q.answer)
    // A recommendation is no surer than the claims in its table.
    for (const key of (q.matrix?.cells ?? []).flatMap(cell => cell.by ?? [])) if (key.startsWith('C')) visit(key)
    const closers = (q.checks ?? []).flatMap(check => check.by ?? []).flatMap(key => ledger.gaps.find(gap => gap.id === key)?.by ?? [key])
    for (const key of closers) if (key.startsWith('C')) visit(key)
  }
  return [...wanted].filter(id => {
    const result = claims.get(id)
    if (result.replacedBy || result.level === 'refuted' || result.level === 'guess' || result.reasons.some(r => r.code === 'part-replaced')) return false
    const lack = result.reasons.find(r => ['review', 'review-outdated', 'undecided'].includes(r.code) && r.role === role)
    if (!lack) return false
    return !lens || lack.code === 'review-outdated' || !ledger.reviews.some(r => r.target === id && r.verdict === 'upheld' && ledger.briefs.find(b => b.id === r.brief)?.lens === lens)
  })
}

function describeScan(scan, hits, ledger, repos) {
  const words = scan.find !== undefined ? `「${scan.find}」` : `正規表現 ${scan.regex}`
  const range = [(scan.repo ? placeName(scan, repos) : '') + (scan.in?.length ? '範囲 ' + scan.in.join(', ') : '全体'), scan.not?.length ? '除外 ' + scan.not.join(', ') : ''].filter(Boolean).join('、')
  const count = as => hits.filter(h => h.by.includes(scan.id) && (h.as ?? null) === as).length, sorted = [['out', '対象外'], ['in', '該当'], ['unsure', '要確認'], [null, '未仕分け']].map(([as, name]) => [name, count(as)]).filter(([, n]) => n)
  const missed = unread(scan), closed = sealed(scan), next = ledger.scans.find(s => s.replaces === scan.id)
  return `検索 ${words}（${range}、${scan.files} ファイル）: ${scan.total} 件` + (scan.total > scan.limit ? `（多すぎて、一覧は残していない${next ? `。${next.id} に絞り直した` : ''}）` : '') + (sorted.length ? `（${sorted.map(([name, n]) => `${name} ${n}`).join('、')}）` : '') + (missed.length ? `。調べていないもの ${missed.length} 件: ${missed.slice(0, 5).join(', ')}` : '') +
    (closed.length ? `。秘密情報を含みうるため開いていないもの ${closed.length} 件: ${closed.slice(0, 5).join(', ')}（開かない）` : '')
}

const plainCell = text => String(text ?? '').replace(/\s+/g, ' ').replaceAll('|', '\\|')
export function matrixLines(q, clean = plainCell) {
  const { criteria = [], options = [], cells = [] } = q.matrix ?? {}
  return [`| 基準 | ${options.map(o => clean(o.text) + (o.version ? ` ${clean(o.version)}` : '')).join(' | ')} |`, `|---|${options.map(() => '---').join('|')}|`,
    ...criteria.map(c => `| ${clean(c.text)}${c.must ? '（必須）' : ''} | ` + options.map(o => {
      const cell = cells.find(item => item.c === c.id && item.o === o.id)
      return !cell ? '（空き）' : cell.unknown ? `不明: ${clean(cell.unknown)}` : `${clean(cell.text)}（${cell.by.join(', ')}）`
    }).join(' | ') + ' |')]
}
