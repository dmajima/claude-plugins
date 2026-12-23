// Write a request that does not reveal what the author believes or how sure they are.
import { need } from './files.mjs'
import { contentOfClaim, evaluate } from './level.mjs'
import { digest, writeNew } from './store.mjs'
import { span } from './words.mjs'

const REVIEW = ['claim-refuter', 'source-researcher']
const shape = (brief, targets, web) => {
  const counter = web ? { kind: 'web', url: 'https://example.com/page', title: '題名', quote: '該当箇所', accessed: '2026-01-31', fact: '主張と食い違う点' }
    : { path: 'src/other.cs', lines: '10-24', expect: '範囲内にある短い語', fact: '主張と食い違う点' }
  return ['{ "reviews": [', `  { "brief": "${brief}", "target": "${targets[0]}", "verdict": "upheld | weakened | refuted | undecided",`,
    `    "tried": ["試したこと"], "opened": ["${web ? 'https://example.com/page' : 'src/example.cs:100-160'}"],`,
    `    "counter": [${JSON.stringify(counter)}],`, '    "note": "判断の理由" }', '] }'].join('\n')
}

const cite = item => {
  const repo = item.repo ? `[${item.repo}] ` : ''
  if (item.kind === 'file') return `${repo}${item.path}:${span(item.lines)}` + (item.pinned ? `（版 ${item.at}。現在のファイルとは違う場合がある）` : '')
  if (item.kind === 'commit') return `${repo}コミット ${item.commit.slice(0, 12)}（${item.date.slice(0, 10)}「${item.subject}」）${item.path ?? ''}`
  if (item.kind === 'web') return `${item.url}（${item.title}、${item.accessed} 閲覧）`
  if (item.kind === 'person') return `${item.who}（${item.when}）`
  return `作業フォルダの ${item.path}:${span(item.lines)}`
}
const fence = text => {
  const longest = Math.max(2, ...[...text.matchAll(/`+/g)].map(m => m[0].length))
  return ['`'.repeat(longest + 1) + 'text', text, '`'.repeat(longest + 1)].join('\n')
}
// The reviewer has no shell, so history and statements must travel with the request.
const enclose = item => item.kind === 'commit' && item.excerpt ? fence(item.excerpt) : ['person', 'web'].includes(item.kind) ? fence(item.quote) : null

export function issueBrief(state, { role, targets, lens, question, repo }) {
  const { ledger, hits } = state
  const { claims, questions } = evaluate(ledger, hits, state.states)
  const id = 'B' + (ledger.briefs.length + 1)
  const evidence = new Map(ledger.evidence.map(e => [e.id, e])), byId = new Map(ledger.claims.map(c => [c.id, c]))
  const lines = []
  const pick = question ? ledger.questions.filter(q => q.id === question) : ledger.questions
  need(pick.length, 'no such question: ' + question)

  if (role === 'rival-analyst') {
    need(pick.length === 1, 'give --q with one question')
    const seen = ledger.evidence.filter(e => ['run', 'log', 'data', 'person'].includes(e.kind))
    need(seen.length, 'record the symptom first (kind run, log, data or person)')
    lines.push(`# 別の原因の洗い出し ${id}`, '', `対象のルート: ${repo.root}`, '', '## 起きていること', '', pick[0].text, '', '## 観測', '')
    for (const e of seen) lines.push(`- ${cite(e)}`, '', fence(e.quote ?? e.excerpt), '')
    lines.push('## 依頼', '', '調査担当の仮説は伝えない。症状と観測だけから、異なる層の原因候補を 3〜5 件挙げる。候補ごとに、真なら見えるはずの事実、偽なら見えないはずの事実、見分ける確認を 1 つずつ書く。')
    ledger.briefs.push({ id, for: role, q: question, targets: {}, at: new Date().toISOString() })
    return { id, path: writeNew(state.dir, `workspace/brief-${id}.md`, lines.join('\n') + '\n'), targets: [] }
  }

  const open = targets ?? choose(ledger, claims, questions, pick, role, lens)
  if (role === 'source-researcher' && !open.length) {
    need(question, 'give --q for research, or --targets to check claims')
    lines.push(`# 外部資料の調査 ${id}`, '', '## 問い', '', pick[0].text, '')
    const { criteria = [], options = [] } = pick[0].matrix ?? {}
    if (options.length) lines.push('## 候補', '', ...options.map(o => `- ${o.id} ${o.text}${o.version ? `（${o.version}）` : ''} 公式とみなす場所: ${(o.official ?? []).join(', ') || '未定'}`), '')
    if (criteria.length) lines.push('## 判断基準', '', ...criteria.map(c => `- ${c.id} ${c.text}${c.must ? '（必須）' : ''}`), '')
    if (pick[0].official?.length) lines.push(`公式とみなす場所: ${pick[0].official.join(', ')}`, '')
    lines.push('## 返す形式', '', '見つけた箇所ごとに 1 件。`quote` は原文のまま写す。見つからなかった項目は、調べた場所とともに本文に書く。', '',
      '```json', JSON.stringify({ evidence: [{ kind: 'web', url: 'https://example.com/page', title: '題名', quote: '該当箇所', accessed: '2026-01-31', version: '対象の版', fact: '読み取れる事実' }] }, null, 1), '```')
  } else {
    need(open.length, `nothing to review for ${role}`)
    if (role === 'claim-refuter' && ledger.depth === 'deep') need(lens, 'a deep investigation needs two views. Give --lens support or --lens counter')
    lines.push(`# 反証の依頼 ${id}`, '')
    if (role === 'claim-refuter') {
      lines.push(`対象のルート: ${repo.root}`, `作業フォルダ: ${state.dir}`)
      for (const [name, root] of Object.entries(ledger.repos)) lines.push(`別のリポジトリ [${name}]: ${root}`)
      if (lens) lines.push(`見方: ${lens === 'support' ? '挙げられた根拠だけで主張が言えるか' : '主張と食い違う事実がないか'}`)
      lines.push('')
    }
    const groups = new Map()
    for (const target of open) {
      need(byId.has(target), 'no such claim: ' + target)
      const q = byId.get(target).q
      groups.set(q, [...(groups.get(q) ?? []), byId.get(target)])
    }
    for (const [qid, members] of groups) {
      const q = ledger.questions.find(item => item.id === qid)
      lines.push(`## 問い ${qid}`, '', q.text, '')
      if (q.checks?.length) lines.push('確認すべき項目:', ...q.checks.map(k => `- ${k.text}`), '')
      for (const c of members) {
        lines.push(`### 主張 ${c.id}`, '', c.text, '', '挙げられた根拠:', '')
        for (const key of c.supports ?? []) {
          if (key.startsWith('C')) lines.push(`- 主張 ${key}: ${byId.get(key).text}`)
          else if (key.startsWith('S')) lines.push('- ' + describeScan(ledger.scans.find(s => s.id === key), state))
          else {
            lines.push(`- ${cite(evidence.get(key))}`)
            const body = enclose(evidence.get(key))
            if (body) lines.push('', body, '')
          }
        }
        if (c.rivals?.length) lines.push('', '同じ症状を説明しうる別の見方:', ...c.rivals.map(r => `- ${r}: ${byId.get(r).text}`))
        if (c.role === 'complete') lines.push('', `一覧: ${state.dir}/${ledger.hits}（問い ${qid} の行。as が in のものが「該当」）`)
        if (c.role === 'choice') lines.push('', '比較表:', '', ...matrixLines(q))
        lines.push('')
      }
    }
    lines.push('## 返す形式', '', `${open.join('、')} のそれぞれに 1 件ずつ書く。JSON だけを返す。反例がなければ \`counter\` は空の配列にする。`, '', '```json', shape(id, open, role === 'source-researcher'), '```')
  }

  const text = lines.join('\n') + '\n'
  if (role === 'source-researcher') {
    const leaked = [...new Set([...repo.privateNames(), ...Object.keys(ledger.repos)])].filter(name => text.toLowerCase().includes(name.toLowerCase()))
    need(!leaked.length, 'this request goes to a web search but contains private names: ' + leaked.join(', ') + '. Reword the question or the claims')
  }
  const hashes = Object.fromEntries(open.map(target => [target, digest(contentOfClaim(byId.get(target)))]))
  ledger.briefs.push({ id, for: role, ...(lens && { lens }), ...(question && { q: question }), targets: hashes, at: new Date().toISOString() })
  return { id, path: writeNew(state.dir, `workspace/brief-${id}.md`, text), targets: open, text }
}

// Claims that carry the answer and still lack a result from this role.
function choose(ledger, claims, questions, pick, role, lens) {
  const wanted = new Set()
  const byId = new Map(ledger.claims.map(c => [c.id, c]))
  const visit = id => {
    if (wanted.has(id) || !byId.has(id)) return
    wanted.add(id)
    for (const key of byId.get(id).supports ?? []) if (key.startsWith('C')) visit(key)
  }
  for (const q of pick) {
    if (q.answer) visit(q.answer)
    for (const check of q.checks ?? []) for (const key of check.by ?? []) if (key.startsWith('C')) visit(key)
  }
  return [...wanted].filter(id => {
    const result = claims.get(id)
    if (result.replacedBy || result.level === 'refuted' || result.level === 'guess') return false
    if (!result.reasons.some(r => r.code === 'review' && r.role === role)) return false
    return !lens || !ledger.reviews.some(r => r.target === id && r.verdict === 'upheld' && ledger.briefs.find(b => b.id === r.brief)?.lens === lens)
  })
}

function describeScan(scan, state) {
  const words = scan.find !== undefined ? `「${scan.find}」` : `正規表現 ${scan.regex}`
  const range = [scan.in?.length ? '範囲 ' + scan.in.join(', ') : '全体', scan.not?.length ? '除外 ' + scan.not.join(', ') : ''].filter(Boolean).join('、')
  const own = state.hits.filter(h => h.by.includes(scan.id))
  const out = own.filter(h => h.as === 'out').length
  return `検索 ${words}（${range}、${scan.files} ファイル）: ${scan.total} 件` + (out ? `、うち ${out} 件は対象外と仕分け` : '')
}

export function matrixLines(q) {
  const { criteria = [], options = [], cells = [] } = q.matrix ?? {}
  const clean = text => String(text ?? '').replace(/\s+/g, ' ').replaceAll('|', '\\|')
  return [`| 基準 | ${options.map(o => clean(o.text) + (o.version ? ` ${clean(o.version)}` : '')).join(' | ')} |`, `|---|${options.map(() => '---').join('|')}|`,
    ...criteria.map(c => `| ${clean(c.text)}${c.must ? '（必須）' : ''} | ` + options.map(o => {
      const cell = cells.find(item => item.c === c.id && item.o === o.id)
      return !cell ? '（空き）' : cell.unknown ? `不明: ${clean(cell.unknown)}` : `${clean(cell.text)}（${cell.by.join(', ')}）`
    }).join(' | ') + ' |')]
}
