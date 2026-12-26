// Render the ledger. Quotations come from the ledger, so a report cannot drift from its evidence.
import { extname } from 'node:path'
import { matrixLines } from './brief.mjs'
import { decode, InputError, LIMITS, locate, need, readFile } from './files.mjs'
import { hostOf, kindOf } from './kinds.mjs'
import { linkOf, readAddress } from './links.mjs'
import { basisOf, evaluate, pinOf, restsOn } from './level.mjs'
import { namesIn } from './names.mjs'
import { isAlive } from './place.mjs'
import { hintsOf } from './recheck.mjs'
import { unread } from './scan.mjs'
import { inJapanese, LEVEL_NAMES, LEVEL_NOTES, localDate, placeName, REVIEWER_NAMES, ROLE_NAMES, SKIP_NAMES, some, span, speaksOfHome, VERDICT_NAMES } from './words.mjs'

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
  if (item.pinned || !base) return code(label)
  const href = base + item.path.split('/').map(part => encodeURIComponent(part).replaceAll('(', '%28').replaceAll(')', '%29')).join('/')
  return `[${code(label)}](${href}#L${item.lines[0]})`
}
const where = (item, base) => {
  const kept = () => code(item.path + ':' + span(item.lines))
  if (item.kind === 'file') return link(item, base) + (item.nature === 'document' ? '（文書）' : item.nature === 'comment' ? '（コメント）' : '') +
    (item.pinned ? ` 版 ${code(item.at)}` : item.commit ? '' : '（未コミットの内容）')
  if (item.kind === 'commit') return `コミット ${code(item.commit.slice(0, 10))} ${item.date.slice(0, 10)}「${inline(item.subject)}」${item.path ? ' ' + code(item.path) : ''}${item.stands === false && item.nature !== 'other' ? '（この変更は、今のファイルには残っていない）' : ''}`
  if (item.kind === 'run') return `実行 ${code(item.command)}（${inline(item.where)}。許可: ${inline(item.approved)}）${kept()}`
  if (item.kind === 'web') return `[${inline(item.title)}](${new URL(item.url).href.replaceAll('(', '%28').replaceAll(')', '%29')})（${hostOf(item.url)}、${item.published ? `${item.published} 公開、` : ''}${item.accessed} 閲覧${item.version ? '、対象の版 ' + inline(item.version) : ''}）`
  if (item.kind === 'person') return `${inline(item.who)}（${inline(item.when)}）`
  return `${kindOf(item).label} ${kept()}（${inline(item.origin)}）`
}

const LEGEND = `確度の読み方: ${Object.entries(LEVEL_NAMES).map(([level, name]) => `**${name}**は、${LEVEL_NOTES[level]}${level === 'confirmed' ? '（人が確かめたという意味でも、誤りがないという保証でもない）' : ''}。`).join('')}`
const sizeOf = rows => `${new Set(rows.map(h => `${h.repo ?? ''}\0${h.path}`)).size} ファイル（${rows.length} か所）`

export function renderReport(state, repos) {
  const { ledger, hits, states, places } = state, repo = repos.get('')
  const { claims, questions, gaps } = evaluate(ledger, hits, states)
  const byId = new Map(ledger.claims.map(c => [c.id, c]))
  need(ledger.title && ledger.request, 'title and request are required before a report')
  need(ledger.questions.length, 'the ledger has no question')
  const levelOf = id => LEVEL_NAMES[claims.get(id).level]

  // What the answers rest on, down to the evidence.
  const used = new Set()
  const collect = id => {
    if (used.has(id)) return
    used.add(id)
    if (byId.has(id)) basisOf(byId.get(id), ledger).forEach(collect)
  }
  for (const q of ledger.questions) [q.answer, ...(q.checks ?? []).flatMap(check => check.by ?? [])].filter(id => byId.has(id)).forEach(collect)
  const carrying = new Set(used)
  // Findings that do not carry an answer still matter to the reader.
  const extra = ledger.claims.filter(c => !used.has(c.id) && !claims.get(c.id).replacedBy && claims.get(c.id).level !== 'refuted')
  extra.forEach(c => collect(c.id))
  const standing = ledger.claims.filter(c => used.has(c.id) && !claims.get(c.id).replacedBy && claims.get(c.id).level !== 'refuted')
  // Nobody has looked at these changes yet. Whoever reads the answer has to know.
  const beside = [...hintsOf(state).filter(({ why }) => ['code', 'hidden'].includes(why)), ...[...state.near].flatMap(([id, paths]) => paths.map(path => ({ path, ids: [id] })))], context = { ledger, hits, claims, questions, gaps, carrying, byId, levelOf, beside }
  // From the report to a file: into a copy beside it, or up to the folder where the work began.
  const baseOf = item => { const { copy, git } = repos.get(item.repo ?? '') ?? {}; return copy ? `workspace/repos/${encodeURIComponent(copy.folder)}/` : item.repo || !(git || ledger.base === null) ? '' : '../../../../' }
  const pageOf = item => linkOf(item, repos.get(item.repo ?? ''), ledger.pages[item.repo ?? ''])

  const out = [...renderHead(ledger, repos), ...ledger.questions.flatMap((q, i) => renderAnswer(q, questions[i], context)), LEGEND, '']
  if (extra.length) out.push('## 調査中に気づいたこと', '', '問いの答えではないが、知っておいてほしいこと。', '', ...extra.map(c => `- ${inline(c.text)}（${c.id}・${levelOf(c.id)}）`), '')
  out.push(...renderOpen(standing, context))
  if (ledger.next.length) out.push('## 次の作業', '', ...ledger.next.map(n => `- ${inline(n.text)}${n.to ? `（${inline(n.to)}）` : ''}`), '')
  for (const q of ledger.questions) out.push(...renderHits(q, hits.filter(h => h.q === q.id), ledger.questions.length > 1))
  if (standing.length) {
    out.push('## 主張と確度', '', '| ID | 主張 | 確度 | 支え | 確定でない理由 |', '|---|---|---|---|---|',
      ...standing.map(c => `| ${c.id} | ${cell(c.text)}${(c.role ?? 'fact') === 'fact' ? '' : `（${ROLE_NAMES[c.role]}）`} | ${levelOf(c.id)} | ${(c.supports ?? []).join(', ') || '—'} | ${claims.get(c.id).reasons.map(r => cell(inJapanese(r))).join('<br>') || '—'} |`), '')
  }
  const settled = ledger.claims.flatMap(c => (c.settled ?? []).map(s => ({ ...s, id: c.id })))
  if (settled.length) out.push('## 反例と、退けた理由', '', '| 主張 | 反例 | 退けた理由 | 退けた根拠 |', '|---|---|---|---|', ...settled.map(s => `| ${s.id} | ${s.against} | ${cell(s.why)} | ${s.by.join(', ')} |`), '')
  // An earlier wording reads almost like the answer. Listing it as rejected would make the answer look refuted.
  const reworded = ledger.claims.filter(c => claims.get(c.id).replacedBy)
  if (reworded.length) out.push(`書き直した主張（右が今の文）: ${reworded.map(c => `${c.id} → ${claims.get(c.id).replacedBy}`).join('、')}。前の文は台帳に残っている。`, '')
  const dropped = ledger.claims.filter(c => c.dropped?.length && !claims.get(c.id).replacedBy)
  if (dropped.length) out.push('書き直しで外したことと、その理由:', '', ...dropped.flatMap(c => c.dropped.map(text => `- ${c.id}: ${inline(text)}`)), '')
  const rejected = ledger.claims.filter(c => claims.get(c.id).level === 'refuted' && !claims.get(c.id).replacedBy)
  if (rejected.length) out.push('## 検討して退けた見方', '', ...rejected.map(c => `- ${inline(c.text)}（${c.id}） — ${claims.get(c.id).reasons.map(inJapanese).join('、')}`), '')
  const quoted = ledger.evidence.filter(e => used.has(e.id) || rejected.some(c => basisOf(c, ledger).includes(e.id)))
  out.push(...renderEvidence(quoted, places, baseOf, pageOf), ...renderMethod(ledger, quoted, repos))
  return { text: visible(out.join('\n').replace(/\n{3,}/g, '\n\n')), claims, questions, links: quoted.filter(e => carrying.has(e.id)).flatMap(e => { const page = pageOf(e); return page ? [`${e.id} ${e.path ?? ''}${e.lines ? ':' + span(e.lines) : ''} ${page}`] : [] }) }
}

// Which repository this is about, for a reader who does not have it.
function subject(name, repo, page) {
  // In a cloud session the clone may name a gateway of the machine instead of the server.
  const known = readAddress(page ?? repo.origin()), at = /^(?:localhost$|127\.)/.test(known?.host) ? null : known, text = at?.server ? `[${cell(at.path)}](${at.web})` : at ? cell(at.web) : repo.copy ? `渡されたフォルダ ${codeCell(repo.copy.from.split(/[\\/]/).at(-1))}` : ''
  return text && `${text}${repo.copy ? `（${name ? `${cell(repo.branch ?? repo.copy.at ?? '')} ${repo.head.slice(0, 10)}、` : ''}${localDate(repo.taken)} に取った複製${repo.shallow ? '。履歴は含まない' : ''}）` : ''}`
}

function renderHead(ledger, repos) {
  const repo = repos.get(''), target = subject('', repo, ledger.pages['']), others = [...repos].filter(([name]) => name).flatMap(([name, other]) => { const text = subject(name, other, ledger.pages[name]); return text ? [`${name}: ${text}`] : [] })
  const rows = [['依頼', cell(ledger.request).slice(0, 600)], ledger.origin && ['依頼元', cell(ledger.origin)], target && ['対象', target], others.length && ['ほかのリポジトリ', others.join('<br>')], ['調査日', localDate(ledger.updated)], ['深さ', ledger.depth === 'deep' ? '徹底' : '標準'],
    // Where only other repositories were looked at, the folder where the work began says nothing.
    ledger.base && speaksOfHome(ledger) && ['対象の版', `${cell(ledger.base.branch ?? repo.copy?.at ?? '（ブランチなし）')} ${ledger.base.commit?.slice(0, 10) ?? ''}${repo.head !== ledger.base.commit ? `（報告時は ${repo.head?.slice(0, 10)}）` : ''}`],
    ledger.previous && ['前回の調査', cell(ledger.previous)]]
  return [`# 調査報告: ${inline(ledger.title)}`, '', '| 項目 | 内容 |', '|---|---|', ...rows.filter(Boolean).map(([name, value]) => `| ${name} | ${value} |`), '', '## 結論', '']
}

function renderAnswer(q, result, { ledger, hits, claims, gaps, byId, levelOf, beside }) {
  const reasonsOf = (id, seen = new Set()) => {
    if (seen.has(id)) return []
    seen.add(id)
    return claims.get(id).reasons.flatMap(r => r.code === 'part' ? r.ids.flatMap(part => reasonsOf(part, seen)) : r.code === 'depends' ? r.text.map(text => inJapanese({ ...r, text })) : [inJapanese(r)])
  }
  const out = [`### ${q.id}. ${inline(q.text)}`, '']
  const answer = q.answer && !claims.get(q.answer).replacedBy ? byId.get(q.answer) : null
  const level = answer && claims.get(answer.id).level
  const usable = ['confirmed', 'likely'].includes(level)
  // The explanation comes first, because anyone can read it. Without a usable answer it would mislead.
  const reviews = answer ? ledger.reviews.filter(item => item.target === answer.id) : [], seen = reviews.some(item => ledger.briefs.find(b => b.id === item.brief)?.targets[answer.id] === pinOf(answer, ledger, hits))
  if (usable && q.plain) out.push(prose(q.plain), '', `条件まで含めた結論: ${inline(answer.text)}（${answer.id}${!reviews.length ? '' : ledger.rules < 3 ? '。反証はこの文に対して行った' : seen ? '。反証の担当は、上の説明とこの文の両方を見た' : '。反証のあとで、説明か根拠が変わった'}）`, '')
  else if (usable) out.push(prose(answer.text), '')
  else if (level === 'guess') out.push('まだ答えは出ていない。', '', `現時点の推測: ${inline(answer.text)}${answer.check ? `（確かめ方: ${inline(answer.check)}）` : ''}`, '')
  else out.push('まだ答えは出ていない。分かったことと、足りないものを以下に示す。', '')
  out.push(usable ? `- 確度: **${LEVEL_NAMES[result.level]}**（${LEVEL_NOTES[result.level]}）` : '- 確度: なし（答えが出ていない）')
  if (result.written) out.push('- **文書に書かれていることの確度。** システムが実際にそう動くかは、確かめていない')
  const why = [...new Set([...(answer ? reasonsOf(answer.id) : []), ...result.todo.map(inJapanese), ...result.held.map(inJapanese), ...(result.gap ? ['分かっていない項目がある（下の「分かっていないこと」）'] : [])])]
  if (why.length) out.push('- 確定でない理由:', ...why.map(reason => `  - ${inline(reason)}`))
  const ground = new Set(answer ? restsOn(answer.id, ledger) : []), moved = [...Map.groupBy(beside.filter(({ ids }) => ids.some(id => ground.has(id))), ({ path }) => path)].map(([path, rows]) => `${code(path)}（${rows.flatMap(({ ids }) => ids).join(', ')}）`)
  if (usable && moved.length) out.push(`- 記録したあとに、根拠か検索の行と同じファイルの、ほかの所（すぐ隣の行のこともある）が変わっている: ${moved.slice(0, 8).join('、')}${moved.length > 8 ? ` ほか ${moved.length - 8} 件` : ''}。答えに関わるかどうかは、差分を見て確かめる必要がある`)
  if (q.assumed?.length) out.push('- 置いた前提:', ...q.assumed.map(text => `  - ${inline(text)}`))
  const own = hits.filter(h => h.q === q.id)
  if (own.length) out.push(`- 洗い出し: ${[['in', '該当'], ['unsure', '要確認'], ['out', '対象外'], [null, '未仕分け']].map(([as, name]) => [name, own.filter(h => (h.as ?? null) === as)]).filter(([, rows]) => rows.length).map(([name, rows]) => `${name} ${sizeOf(rows)}`).join('、')}`)
  out.push('')
  if (q.diagram) out.push(...fence(q.diagram, 'mermaid'), '')
  if (q.terms?.length) out.push('| 用語 | 意味 |', '|---|---|', ...q.terms.map(t => `| ${cell(t.term)} | ${cell(t.meaning)} |`), '')
  // Print a statement once. Repeating a long one hides what is new in the table.
  const printed = new Set()
  const statement = id => {
    const known = usable && id === answer.id ? '結論のとおり' : printed.has(id) ? '上と同じ' : inline(byId.get(id).text)
    printed.add(id)
    return `${known}（${id}・${levelOf(id)}）`
  }
  if (q.checks?.length) out.push('| 確認した項目 | 結果 |', '|---|---|', ...q.checks.map(check => {
    const found = (check.by ?? []).flatMap(id => {
      const gap = ledger.gaps.find(g => g.id === id)
      return !gap ? [statement(id)] : gaps.includes(gap) ? [`分かっていない: ${inline(gap.text)}`] : gap.by.map(statement)
    })
    return `| ${cell(check.text)} | ${found.length ? cell(found.join(' / ')) : '未確認'} |`
  }), '')
  if (q.matrix) out.push('#### 比較', '', ...matrixLines(q, cell), '')
  const official = [...(q.official ?? []), ...(q.matrix?.options ?? []).flatMap(o => o.official ?? [])]
  if (official.length) out.push(`公式とみなした場所: ${[...new Set(official)].map(code).join(', ')}`, '')
  if (q.matrix?.flips?.length) out.push('推奨が変わる条件:', '', ...q.matrix.flips.map(f => `- ${inline(f)}`), '')
  return out
}

// A table that says "unknown" must not stand above a chapter that says that nothing is open.
const blanksOf = q => (q.matrix?.criteria ?? []).flatMap(c => {
  const cells = q.matrix.cells?.filter(cell => cell.c === c.id && cell.unknown) ?? [], isStopped = c.must && cells.some(cell => cell.o === q.matrix.pick)
  return cells.length ? [{ text: `比較で不明: ${c.text}（${cells.map(cell => `${q.matrix.options.find(o => o.id === cell.o)?.text ?? cell.o}: ${cell.unknown}`).join('、')}）`, needs: '動かして確かめるか、提供元に聞く', effect: isStopped ? `必須の基準なので、${q.id} の推奨を確定できない` : `${q.id} の推奨が変わる可能性がある` }] : []
})

// Statements that are not certain must not read like facts.
function renderOpen(standing, { ledger, claims, questions, gaps: unanswered, carrying, levelOf }) {
  const gaps = [...questions.filter(q => q.status === 'open').map(q => ({ text: `${q.id} の答え`, needs: q.todo.map(inJapanese).join(' / '), effect: '問いに答えられない' })), ...unanswered, ...ledger.questions.flatMap(blanksOf)]
  const waiting = standing.filter(c => c.depends?.length || (claims.get(c.id).level !== 'confirmed' && c.check))
  if (!gaps.length && !waiting.length) return ['## 分かっていないこと', '', 'なし', '']
  const carries = c => carrying.has(c.id) ? `${c.q} の答えが変わる可能性がある（${c.id}）` : `答えには影響しない（${c.id}）`
  return ['## 分かっていないこと', '', '| 内容 | 確かめる方法 | 影響 |', '|---|---|---|', ...gaps.map(g => `| ${cell(g.text)} | ${cell(g.needs)} | ${cell(g.effect ?? '—')} |`),
    ...waiting.map(c => `| ${cell(c.depends?.length ? 'リポジトリの外の値: ' + c.depends.join(' / ') : `まだ${levelOf(c.id)}: ${c.text}`)} | ${cell(c.check ?? '決まっていない。担当者に確認する')} | ${carries(c)} |`), '']
}

function renderHits(q, rows, several) {
  if (!rows.length) return []
  const out = [`## 洗い出しの結果${several ? `（${q.id}）` : ''}`, '']
  for (const [as, title] of [['in', '該当'], ['unsure', '要確認'], [null, '未仕分け']]) {
    const mine = rows.filter(h => (h.as ?? null) === as)
    if (!mine.length) continue
    const labels = new Map()
    for (const h of mine) if (as === 'in' && h.label) labels.set(h.label, (labels.get(h.label) ?? 0) + 1)
    out.push(`**${title} ${sizeOf(mine)}**${labels.size > 1 ? `（${[...labels].map(([label, n]) => `${inline(label)} ${n}`).join('、')}）` : ''}`, '', `| 場所 | 内容 | ${as === 'in' ? '分類' : '理由'} |`, '|---|---|---|')
    for (const h of mine.slice(0, 300)) out.push(`| ${codeCell(`${h.repo ? h.repo + ' ' : ''}${h.path}:${h.now ?? h.line}`)}${h.gone && !h.now ? '（今はない）' : ''} | ${codeCell(h.text)}${h.comment ? '（コメント）' : ''} | ${cell((as === 'in' ? h.label : h.reason) ?? '—')} |`)
    if (mine.length > 300) out.push('', `ほか ${mine.length - 300} 件。全件は台帳の hits ファイルにある。`)
    out.push('')
  }
  const reasons = new Map()
  for (const h of rows.filter(h => h.as === 'out')) reasons.set(h.reason, (reasons.get(h.reason) ?? 0) + 1)
  if (reasons.size) out.push(`対象外とした ${[...reasons.values()].reduce((a, b) => a + b, 0)} 件の理由: ${[...reasons].map(([reason, n]) => `${inline(reason)}（${n} 件）`).join('、')}`, '')
  return out
}

function renderEvidence(quoted, places, baseOf, pageOf) {
  if (!quoted.length) return []
  const out = ['## 根拠', '']
  out.push(`> 引用で伏せたのは、既知の形式の秘密値${quoted.some(e => kindOf(e).own || e.kind === 'person') ? 'と、ログ・データ・証言の中の連絡先' : ''}だけ。共有する前に中身を確かめる。`, '')
  for (const e of quoted) {
    const place = places.get(e.id)
    // The link leads to where the text is now.
    const moved = Boolean(place.lines) && ['moved', 'around'].includes(place.state) && !e.pinned && ((place.path ?? e.path) !== e.path || span(place.lines) !== span(e.lines))
    const page = pageOf(e)
    out.push(`### ${e.id}. ${where({ ...e, ...(moved && { path: place.path ?? e.path, lines: place.lines }), ...(place.isBack && { stands: true }) }, baseOf(e))}`, '', inline(e.fact), '')
    if (page) out.push(`[サーバーで開く（版 ${e.commit.slice(0, 10)}）](${page})`, '')
    if (moved) out.push(`記録したときは ${code(e.path + ':' + span(e.lines))} にあった。`, '')
    if (place.state === 'around') out.push('**引用した行は同じだが、そのまわりが変わっている。** 読み直しが要る。', '')
    else if (place.state === 'away') out.push('**このリポジトリが手元にないため、今の内容とは照合していない。** 下は記録時の引用。', '')
    else if (!isAlive(place.state)) out.push('**記録したあとに内容が変わっている。** 下は記録時の引用。', '')
    if (e.excerpt) out.push(...fence(e.excerpt, e.kind === 'file' ? languageOf(e.path) : e.kind === 'commit' ? 'diff' : 'text'), ...(e.cut ? ['（長いため、一部だけ）'] : []), ...(e.lossy ? ['（読めない文字を � に置き換えた）'] : []), '')
    if (e.quote) out.push(...e.quote.split('\n').map(line => '> ' + prose(line)), '>', '> （書き写し。機械では照合していない）', '')
  }
  return out
}

function renderMethod(ledger, quoted, repos) {
  const out = ['## 調べた範囲と方法', '']
  if (ledger.scans.length) {
    out.push('| 検索 | 語 | 範囲 | 読んだファイル | ヒット | 調べていないもの |', '|---|---|---|---|---|---|')
    for (const s of ledger.scans) {
      const others = [s.office && `Office と PDF ${s.office} 件`, s.assets && `画像や実行ファイルなど ${s.assets} 件`].filter(Boolean)
      const skipped = Object.entries(s.skipped ?? {}).map(([reason, paths]) => `${SKIP_NAMES[reason] ?? reason} ${paths.length} 件（${paths.slice(0, 3).map(codeCell).join(', ')}${paths.length > 3 ? ' ほか' : ''}）`)
      out.push(`| ${s.id}${s.replaces ? `（${s.replaces} を絞り直した）` : ''} | ${codeCell(s.find ?? s.regex)} | ${[...(s.repo ? [cell(placeName(s, repos))] : []), ...(s.in?.map(codeCell) ?? ['全体']), ...(s.not ?? []).map(n => '除外 ' + codeCell(n))].join(' ')} | ${s.files} | ${s.total} | ${[...skipped, ...(others.length ? [`検索の対象外: ${others.join('、')}`] : [])].join('、') || 'なし'} |`)
    }
    out.push('')
  }
  if (ledger.reviews.length) {
    out.push('反証は、調べた AI とは別の AI が行った。', '', '| 依頼書 | 反証した AI | 対象 | 判定 |', '|---|---|---|---|',
      ...ledger.reviews.map(r => `| ${r.brief} | ${REVIEWER_NAMES[ledger.briefs.find(b => b.id === r.brief).for]} | ${r.target} | ${VERDICT_NAMES[r.verdict]}${r.counter?.length ? `（${r.counter.join(', ')}）` : ''} |`), '',
      '反証で試したことと、判断の理由:', '', ...ledger.reviews.filter(r => r.tried?.length || r.note).flatMap(r => [`- ${r.target}（${r.brief}、${VERDICT_NAMES[r.verdict]}）${r.note ? ` — ${inline(r.note)}` : ''}`, ...(r.tried ?? []).map(text => `  - ${inline(text)}`)]), '')
  } else out.push('独立した AI による反証は行っていない。', '')
  const typed = [...new Set(quoted.filter(e => kindOf(e).typed).map(e => kindOf(e).label))], runs = quoted.some(e => e.kind === 'run')
  out.push(`ファイル、コミット、ログの引用は、スクリプトが原本から取り出した。${typed.length ? `${typed.join('と')}の引用は書き写しで、原本との照合はしていない。` : ''}${runs ? '実行結果は保存されたファイルからの引用で、実行そのものは確かめていない。' : ''}` +
    '確度は、台帳にある根拠、反証、別の見方の状態から計算した。読み取りの正しさと検索語の選び方は、機械では確かめていない。', '')
  return out
}

// A draft for people outside the team. Refuse it when internal details can be recognised.
// `isMoved`: something else changed in a file that the answer rests on. The names of such files do not belong here.
export function renderExternal(state, repos, { isMoved = false } = {}) {
  const { ledger, hits, states } = state
  const { questions, gaps: open } = evaluate(ledger, hits, states)
  const answered = ledger.questions.filter((q, i) => questions[i].status !== 'open')
  need(answered.length, 'no question has an answer yet')
  for (const q of answered) need(q.plain, `${q.id}.plain is required. Write the answer in the reader's words`)
  // Nobody outside has what is not committed yet.
  const isLeft = e => { const repo = repos.get(e.repo ?? ''), path = state.places.get(e.id)?.path ?? e.path; try { return !repo.isCommitted(path, decode(readFile(locate(repo.root, path).full, LIMITS.fileBytes), e.encoding)?.text ?? '', e.encoding) } catch (error) { if (error instanceof InputError) return true; throw error } }
  for (const q of answered) { const own = restsOn(q.answer, ledger).filter(id => { const e = ledger.evidence.find(item => item.id === id); return e?.kind === 'file' && !e.commit && repos.get(e.repo ?? '')?.git && isLeft(e) }); need(!own.length, `${q.id} rests on lines that are not committed: ${own.join(', ')}. The reader has another version. Quote the one they have (at), or commit first`) }
  // A tag or a commit stays what it was. Nobody may read it as the system of today.
  const past = q => restsOn(q.answer, ledger).some(id => { const e = ledger.evidence.find(item => item.id === id), repo = e && !e.url && repos.get(e.repo ?? ''); return e?.pinned || Boolean(repo?.copy && !repo.branch) })
  const out = ['# ご回答（下書き）', '', '> 送る前に、内容、言い回し、社内の情報が残っていないことを人が確かめる。題名の「（下書き）」、この注意書き、末尾のコメント行は消してから送る。', ...(isMoved ? ['>', '> 調べたあとで、根拠のあるファイルか、検索で見つけた行のあるファイルの、ほかの所が変わっている。今も同じ答えになるかを確かめてから送る。'] : []), '']
  for (const q of answered) {
    const result = questions[ledger.questions.indexOf(q)]
    out.push(`## ${inline(q.text)}`, '', prose(q.plain), '')
    const version = `${past(q) ? '調べた版' : `${localDate(ledger.updated)} に調べた版`}についての結果です。お使いの版が違えば、変わることがあります。`
    const gaps = open.filter(g => g.q === q.id && g.effect)
    out.push(`確認の状況: ${result.written ? '資料に書かれている内容です。システムの実際の動きは確かめていません。' : (result.level === 'confirmed' ? '' : '現時点で最も確からしい内容です。') + version}${gaps.length ? '以下の点は確認が残っています。' : ''}`, '')
    if (gaps.length) out.push('確認が残っている点:', '', ...gaps.map(g => `- ${inline(g.effect)}`), '')
    else need(result.level === 'confirmed', `${q.id} is not confirmed. Record a gap with "effect" that tells the reader what remains open`)
  }
  const text = out.join('\n')
  const { stop, look, told } = namesIn(text, state, repos, { strict: true })
  need(!stop.length, 'the draft still contains internal details: ' + some(stop) + '. Rewrite "plain", the question or the gaps. If the reader may see a word, ask the user and write it under "public" of the question')
  return { text: visible(text), look, told, left: ledger.questions.filter(q => !answered.includes(q)).map(q => q.id) }
}
