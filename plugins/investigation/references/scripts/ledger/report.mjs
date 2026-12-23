// Render the ledger. Quotations come from the ledger, so a report cannot drift from its evidence.
import { extname } from 'node:path'
import { matrixLines } from './brief.mjs'
import { need } from './files.mjs'
import { evaluate, hostOf } from './level.mjs'
import { unread } from './scan.mjs'
import { inJapanese, LEVEL_NAMES, localDate, REVIEWER_NAMES, ROLE_NAMES, SKIP_NAMES, span, STATUS_NAMES, VERDICT_NAMES } from './words.mjs'

// Show characters that reorder or hide text instead of letting them act.
const visible = text => text.replace(/[\u202a-\u202e\u2066-\u2069\u200b-\u200f\u2060\ufeff]/g, c => `<U+${c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}>`)
// The author may use lists and emphasis, but not markup that loads or runs something.
const prose = text => visible(String(text)).replace(/<(?=[a-z!/?])/gi, '&lt;').replace(/!\[/g, '!\\[').replace(/\]\(\s*(?:javascript|data|vbscript|file):/gi, '](#')
const inline = text => prose(text).replace(/\s*\n\s*/g, ' ').trim()
const cell = text => inline(text).replaceAll('|', '\\|')
const code = text => {
  const value = visible(String(text)).replace(/\s*\n\s*/g, ' ')
  const ticks = '`'.repeat(Math.max(0, ...[...value.matchAll(/`+/g)].map(m => m[0].length)) + 1)
  return ticks.length > 1 ? `${ticks} ${value} ${ticks}` : `\`${value}\``
}
// Inside a code span nothing is active, but a table still splits at a bare pipe.
const codeCell = text => code(text).replaceAll('|', '\\|')
const fence = (text, language = '') => {
  const ticks = '`'.repeat(Math.max(2, ...[...text.matchAll(/`+/g)].map(m => m[0].length)) + 1)
  return [ticks + language, visible(text), ticks]
}
const languages = { cs: 'csharp', js: 'js', mjs: 'js', ts: 'ts', py: 'python', rb: 'ruby', sh: 'bash', yml: 'yaml', md: 'markdown', config: 'xml', csproj: 'xml', cshtml: 'html', vb: 'vb' }
const languageOf = path => { const ext = extname(path ?? '').slice(1).toLowerCase(); return languages[ext] ?? (/^[a-z0-9]{1,10}$/.test(ext) ? ext : '') }

const link = (item, base) => {
  const label = `${item.repo ? item.repo + ' ' : ''}${item.path}:${span(item.lines)}`
  if (item.repo || item.pinned || !base) return code(label)
  const href = base + item.path.split('/').map(part => encodeURIComponent(part).replaceAll('(', '%28').replaceAll(')', '%29')).join('/')
  return `[${code(label)}](${href}#L${item.lines[0]})`
}
const where = (item, base) => {
  if (item.kind === 'file') return link(item, base) + (item.nature === 'document' ? '（文書）' : item.nature === 'comment' ? '（コメント）' : '') +
    (item.pinned ? ` 版 ${code(item.at)}` : item.commit ? '' : '（未コミットの内容）')
  if (item.kind === 'commit') return `コミット ${code(item.commit.slice(0, 10))} ${item.date.slice(0, 10)}「${inline(item.subject)}」${item.path ? ' ' + code(item.path) : ''}`
  if (item.kind === 'run') return `実行 ${code(item.command)}（${inline(item.where)}。許可: ${inline(item.approved)}）${code(item.path + ':' + span(item.lines))}`
  if (item.kind === 'web') return `[${inline(item.title)}](${encodeURI(decodeURI(item.url)).replaceAll('(', '%28').replaceAll(')', '%29')})（${hostOf(item.url)}、${item.accessed} 閲覧${item.version ? '、対象の版 ' + inline(item.version) : ''}）`
  if (item.kind === 'person') return `${inline(item.who)}（${inline(item.when)}）`
  return `${item.kind === 'log' ? 'ログ' : 'データ'} ${code(item.path + ':' + span(item.lines))}（${inline(item.origin)}）`
}

export function renderReport(state, repo) {
  const { ledger, hits, states, places } = state
  const { claims, questions } = evaluate(ledger, hits, states)
  const byId = new Map(ledger.claims.map(c => [c.id, c])), evidence = new Map(ledger.evidence.map(e => [e.id, e]))
  need(ledger.title && ledger.request, 'title and request are required before a report')
  need(ledger.questions.length, 'the ledger has no question')
  const out = [`# 調査報告: ${inline(ledger.title)}`, '', '| 項目 | 内容 |', '|---|---|', `| 依頼 | ${cell(ledger.request).slice(0, 600)} |`]
  if (ledger.origin) out.push(`| 依頼元 | ${cell(ledger.origin)} |`)
  out.push(`| 調査日 | ${localDate(ledger.updated)} |`, `| 深さ | ${ledger.depth === 'deep' ? '徹底' : '標準'} |`)
  if (ledger.base) out.push(`| 対象の版 | ${cell(ledger.base.branch ?? '（ブランチなし）')} ${ledger.base.commit?.slice(0, 10) ?? ''}${repo.head !== ledger.base.commit ? `（報告時は ${repo.head?.slice(0, 10)}）` : ''} |`)
  if (ledger.previous) out.push(`| 前回の調査 | ${cell(ledger.previous)} |`)
  out.push('')

  const used = new Set()
  const collect = id => {
    for (const key of [...(byId.get(id)?.supports ?? []), ...(byId.get(id)?.against ?? [])]) {
      if (key.startsWith('C')) { if (!used.has(key)) { used.add(key); collect(key) } } else used.add(key)
    }
  }
  const reasonsOf = (id, seen = new Set()) => {
    if (seen.has(id)) return []
    seen.add(id)
    return claims.get(id).reasons.flatMap(r => r.code === 'part' ? r.ids.flatMap(part => reasonsOf(part, seen)) : [inJapanese(r)])
  }

  out.push('## 結論', '')
  for (const [i, q] of ledger.questions.entries()) {
    const result = questions[i]
    const usable = q.answer && !claims.get(q.answer).replacedBy && ['confirmed', 'likely'].includes(claims.get(q.answer).level)
    out.push(`### ${q.id}. ${inline(q.text)}`, '')
    out.push(usable ? prose(byId.get(q.answer).text) : '答えは出ていない。分かったことと足りないものを以下に示す。', '')
    out.push(`- 確度: **${usable ? LEVEL_NAMES[result.level] : '—'}**（${STATUS_NAMES[result.status]}）`)
    const why = [...new Set([...(q.answer ? reasonsOf(q.answer) : []), ...result.todo.map(inJapanese)])]
    if (result.gap) why.push('分かっていない項目がある')
    if (why.length) out.push(`- 確定でない理由: ${why.map(inline).join(' / ')}`)
    if (q.answer) { used.add(q.answer); collect(q.answer) }
    for (const check of q.checks ?? []) for (const id of check.by ?? []) if (id.startsWith('C')) { used.add(id); collect(id) }
    out.push('')
    if (q.plain) out.push(prose(q.plain), '')
    if (q.diagram) out.push(...fence(q.diagram, 'mermaid'), '')
    if (q.terms?.length) out.push('| 用語 | 意味 |', '|---|---|', ...q.terms.map(t => `| ${cell(t.term)} | ${cell(t.meaning)} |`), '')
    if (q.checks?.length) {
      out.push('| 確認した項目 | 結果 |', '|---|---|')
      for (const check of q.checks) {
        const ids = check.by ?? []
        const text = ids.map(id => id.startsWith('C') ? `${inline(byId.get(id).text)}（${id}・${LEVEL_NAMES[claims.get(id).level]}）` : `分かっていない: ${inline(ledger.gaps.find(g => g.id === id).text)}`)
        out.push(`| ${cell(check.text)} | ${text.length ? cell(text.join(' / ')) : '未確認'} |`)
      }
      out.push('')
    }
    if (q.matrix) {
      out.push('#### 比較', '', ...matrixLines(q).map(visible), '')
      const official = [...(q.official ?? []), ...(q.matrix.options ?? []).flatMap(o => o.official ?? [])]
      if (official.length) out.push(`公式とみなした場所: ${[...new Set(official)].map(code).join(', ')}`, '')
      if (q.matrix.flips?.length) out.push('推奨が変わる条件:', '', ...q.matrix.flips.map(f => `- ${inline(f)}`), '')
    }
    const own = hits.filter(h => h.q === q.id)
    if (own.length) out.push(...renderHits(own), '')
  }

  // Findings that do not carry an answer still matter to the reader.
  const rivals = new Set(ledger.claims.flatMap(c => c.rivals ?? []))
  const extra = ledger.claims.filter(c => !used.has(c.id) && !rivals.has(c.id) && !claims.get(c.id).replacedBy && claims.get(c.id).level !== 'refuted')
  for (const c of extra) { used.add(c.id); collect(c.id) }
  if (extra.length) out.push('## そのほかに分かったこと', '', ...extra.map(c => `- ${inline(c.text)}（${c.id}・${LEVEL_NAMES[claims.get(c.id).level]}）`), '')

  const shown = ledger.claims.filter(c => used.has(c.id) && !claims.get(c.id).replacedBy)
  if (shown.length) {
    out.push('## 主張と確度', '', '| ID | 主張 | 確度 | 支え | 確定でない理由 |', '|---|---|---|---|---|')
    for (const c of shown) {
      const r = claims.get(c.id)
      out.push(`| ${c.id} | ${cell(c.text)}${(c.role ?? 'fact') === 'fact' ? '' : `（${ROLE_NAMES[c.role]}）`} | ${LEVEL_NAMES[r.level]} | ${(c.supports ?? []).join(', ') || '—'} | ${r.reasons.map(x => cell(inJapanese(x))).join('<br>') || '—'} |`)
    }
    out.push('')
  }

  const base = repo.git || ledger.base === null ? '../../../../' : ''
  const quoted = ledger.evidence.filter(e => used.has(e.id) || ledger.reviews.some(r => r.counter?.includes(e.id)))
  if (quoted.length) out.push('## 根拠', '')
  if (quoted.some(e => ['run', 'log', 'data', 'person'].includes(e.kind))) out.push('> 実行結果・ログ・データ・証言の引用を含む。伏せたのは既知の形式の秘密値と連絡先だけなので、共有する前に中身を確かめる。', '')
  for (const e of quoted) {
    const place = places.get(e.id)
    out.push(`### ${e.id}. ${where(e, base)}`, '', inline(e.fact), '')
    if (place.state === 'moved') out.push(`記録のあと、${code(place.path ?? e.path)} の ${span(place.lines)} 行へ移動した。`, '')
    else if (!['same', 'spaces'].includes(place.state)) out.push('**記録したあとに内容が変わっている。** 下は記録時の引用。', '')
    if (e.excerpt) out.push(...fence(e.excerpt, e.kind === 'file' ? languageOf(e.path) : e.kind === 'commit' ? 'diff' : 'text'), '')
    if (e.quote) out.push(...e.quote.split('\n').map(line => '> ' + prose(line)), '')
  }

  const rejected = ledger.claims.filter(c => claims.get(c.id).level === 'refuted' || claims.get(c.id).replacedBy)
  if (rejected.length) {
    out.push('## 検討して退けた見方', '')
    for (const c of rejected) {
      const r = claims.get(c.id)
      out.push(`- ${c.id} ${inline(c.text)} — ${r.level === 'refuted' ? r.reasons.map(inJapanese).join('、') : `${r.replacedBy} に書き直した`}`)
    }
    out.push('')
  }

  out.push('## 分かっていないこと', '')
  const waiting = shown.filter(c => c.depends?.length || (claims.get(c.id).level !== 'confirmed' && c.check))
  if (!ledger.gaps.length && !waiting.length) out.push('なし', '')
  else {
    out.push('| 内容 | 確かめる方法 | 影響 |', '|---|---|---|', ...ledger.gaps.map(g => `| ${cell(g.text)} | ${cell(g.needs)} | ${cell(g.effect ?? '—')} |`),
      ...waiting.map(c => `| ${cell(c.depends?.length ? 'リポジトリの外の値: ' + c.depends.join(' / ') : c.text)} | ${cell(c.check ?? '確かめる方法が書かれていない')} | ${c.id} の確度 |`), '')
  }

  out.push('## 調べた範囲と方法', '')
  if (ledger.scans.length) {
    out.push('| 検索 | 語 | 範囲 | 読んだファイル | ヒット | 読めなかったもの |', '|---|---|---|---|---|---|')
    for (const s of ledger.scans) {
      const skipped = Object.entries(s.skipped ?? {}).map(([reason, paths]) => `${SKIP_NAMES[reason] ?? reason} ${paths.length} 件${unread({ skipped: { [reason]: paths } }).length ? `（${paths.slice(0, 3).map(codeCell).join(', ')}${paths.length > 3 ? ' ほか' : ''}）` : ''}`)
      out.push(`| ${s.id} | ${codeCell(s.find ?? s.regex)} | ${[...(s.in?.map(codeCell) ?? ['全体']), ...(s.not ?? []).map(n => '除外 ' + codeCell(n))].join(' ')} | ${s.files} | ${s.total} | ${skipped.join('、') || 'なし'} |`)
    }
    out.push('')
  }
  if (ledger.reviews.length) {
    out.push('| 依頼書 | 担当 | 対象 | 判定 | 試したこと |', '|---|---|---|---|---|')
    for (const r of ledger.reviews) out.push(`| ${r.brief} | ${REVIEWER_NAMES[ledger.briefs.find(b => b.id === r.brief).for]} | ${r.target} | ${VERDICT_NAMES[r.verdict]}${r.counter?.length ? `（${r.counter.join(', ')}）` : ''} | ${cell((r.tried ?? []).join(' / ')) || '—'} |`)
    out.push('')
  } else out.push('独立した担当による反証は行っていない。', '')
  out.push('引用は原本から機械的に取り出した。確度は、台帳にある根拠・反証・競合の状態から計算した。読み取りの正しさと検索語の選び方は、機械では確かめていない。', '')

  if (ledger.next.length) out.push('## 次の作業', '', ...ledger.next.map(n => `- ${inline(n.text)}${n.to ? `（${inline(n.to)}）` : ''}`), '')
  return { text: visible(out.join('\n').replace(/\n{3,}/g, '\n\n')), claims, questions }
}

function renderHits(rows) {
  const out = ['#### 洗い出し', '']
  const groups = [['in', '該当'], ['unsure', '要確認'], [null, '未仕分け']]
  for (const [as, title] of groups) {
    const mine = rows.filter(h => (h.as ?? null) === as)
    if (!mine.length) continue
    out.push(`**${title} ${mine.length} 件**`, '', `| 場所 | 内容 | ${as === 'in' ? '分類' : '理由'} |`, '|---|---|---|')
    for (const h of mine.slice(0, 300)) out.push(`| ${codeCell(`${h.repo ? h.repo + ' ' : ''}${h.path}:${h.line}`)} | ${codeCell(h.text)} | ${cell((as === 'in' ? h.label : h.reason) ?? '—')} |`)
    if (mine.length > 300) out.push('', `ほか ${mine.length - 300} 件。全件は台帳の hits ファイルにある。`)
    out.push('')
  }
  const reasons = new Map()
  for (const h of rows.filter(h => h.as === 'out')) reasons.set(h.reason, (reasons.get(h.reason) ?? 0) + 1)
  if (reasons.size) out.push(`対象外とした ${[...reasons.values()].reduce((a, b) => a + b, 0)} 件の理由: ${[...reasons].map(([reason, n]) => `${inline(reason)}（${n} 件）`).join('、')}`)
  return out
}

// A draft for people outside the team. Refuse it when internal details can be recognised.
export function renderExternal(state, repo) {
  const { ledger, hits, states } = state
  const { questions } = evaluate(ledger, hits, states)
  const answered = ledger.questions.filter((q, i) => questions[i].status !== 'open')
  need(answered.length, 'no question has an answer yet')
  for (const q of answered) need(q.plain, `${q.id}.plain is required. Write the answer in the reader's words`)
  const out = ['# ご回答（下書き）', '', '> 送る前に、内容、言い回し、社内の情報が残っていないことを人が確かめる。この行は消してから送る。', '']
  for (const q of answered) {
    const result = questions[ledger.questions.indexOf(q)]
    out.push(`## ${inline(q.text)}`, '', prose(q.plain), '')
    out.push(result.level === 'confirmed' ? '確認の状況: 確認済みです。' : '確認の状況: 現時点で最も確からしい内容です。以下の点は確認が残っています。', '')
    const gaps = ledger.gaps.filter(g => g.q === q.id && g.effect)
    if (gaps.length) out.push('確認が残っている点:', '', ...gaps.map(g => `- ${inline(g.effect)}`), '')
    else if (result.level !== 'confirmed') need(false, `${q.id} is not confirmed. Record a gap with "effect" that tells the reader what remains open`)
  }
  const text = out.join('\n')
  const found = internalWords(ledger, hits, repo).filter(word => new RegExp(`(?<![\\w])${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![\\w])`, 'i').test(text))
  const pathLike = text.match(/[\w.-]+\/[\w./-]+\.\w{1,6}\b|\b[\w-]+\.(?:cs|js|ts|tsx|jsx|vue|py|php|java|go|rb|sql|cshtml|aspx|ascx|liquid|config|json|ya?ml|xml|env)\b|\b[0-9a-f]{7,40}\b(?=.*[a-f])/gi) ?? []
  const all = [...new Set([...found, ...pathLike])]
  need(!all.length, 'the draft still contains internal details: ' + all.slice(0, 10).join(', ') + '. Rewrite "plain", the question or the gaps')
  return { text: visible(text), questions }
}

function internalWords(ledger, hits, repo) {
  const words = new Set(repo.git ? repo.privateNames() : [])
  for (const e of ledger.evidence) {
    if (e.path) { words.add(e.path); words.add(e.path.split('/').at(-1)) }
    if (e.commit) words.add(e.commit.slice(0, 7))
    // Identifiers such as OrderService, get_price or FREE_LIMIT, not ordinary words.
    for (const [name] of (e.excerpt ?? '').matchAll(/\b(?:[a-z]+[A-Z]\w*|[A-Z][a-z0-9]+[A-Z]\w*|\w+_\w+)\b/g)) if (name.length >= 5) words.add(name)
  }
  for (const h of hits) words.add(h.path.split('/').at(-1))
  for (const match of (ledger.origin + ' ' + ledger.request).matchAll(/\b[A-Z][A-Z0-9_]+-\d+\b/g)) words.add(match[0])
  if (repo.git) for (const name of (repo.head ? repo.text('log', '-50', '--format=%an') : '').split('\n')) if (name.trim().length >= 3) words.add(name.trim())
  return [...words]
}
