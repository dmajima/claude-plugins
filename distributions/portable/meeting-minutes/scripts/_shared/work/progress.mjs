// 作業 ID と progress.md の書式。前の版の work.mjs と、整理の処理（完了した作業だけを候補にする）が、同じ行を読む。
import { Refusal, check } from './report.mjs'
import { isDeviceName } from './storage.mjs'

export const states = ['進行中', '保留', '引き継ぎ待ち', '完了']
// 状態を読めなかったことを表す。完了とはみなさない。
export const unknownState = '未知'

const defaultZone = 'Asia/Tokyo'
const answers = { add: '追記した', skip: '追記しない' }

// --- 作業 ID ------------------------------------------------------------------------------------------------

const isTopic = topic => /^[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(topic) && !topic.endsWith('.')

// 新しい作業の名前。文字に分類されていても、目に見えないもの（ハングルの埋め草など）は使わせない。
export function checkTopic(given) {
  const topic = given.normalize('NFC')
  check(isTopic(topic) && !isDeviceName(topic) && !/\p{Default_Ignorable_Code_Point}/u.test(topic), 'TOPIC_INVALID',
    '1〜80 文字で、文字か数字で始め、以降は文字・数字・_・-・. だけを使う。末尾のピリオドと、Windows の予約名は使えない')
  return topic
}

// 日付と番号。target は、作業 ID か、その先頭の yyyyMMdd_nn。
export function checkNumber(target) {
  const [, year, month, day, number] = /^(\d{4})(\d\d)(\d\d)_(\d\d)(?:_|$)/.exec(target) ?? []
  const date = `${year}-${month}-${day}`
  const time = Date.parse(date)
  check(Number.isFinite(time) && new Date(time).toISOString().startsWith(date), 'TASK_INVALID',
    '先頭は yyyyMMdd_nn で、日付は暦にあるものにする')
  check(number !== '00', 'TASK_INVALID', '番号は 01〜99')
}

// 既にある作業の ID。前の版が作れた名前は、今は新しく使えないもの（con など）も、続きを再開できるように通す。
export function checkId(given) {
  const task = given.normalize('NFC')
  checkNumber(task)
  check(isTopic(task.slice('yyyyMMdd_nn_'.length)), 'TASK_INVALID', 'yyyyMMdd_nn_作業内容 の形にする')
  return task
}

// --- 文書の行 -----------------------------------------------------------------------------------------------

const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
function decode(data, reason, name) {
  try { return decoder.decode(data) } catch { throw new Refusal(reason, `${name} が UTF-8 ではない`) }
}

// コードフェンスの外の行。見分け方は、整理の処理（maintenance の cleanup-preview）と同じにする。違えると、片方だけが
// 完了と読むことになる。
function outsideFences(text) {
  const lines = []
  let fence
  for (const line of text.replace(/^\ufeff/, '').split(/\r?\n/)) {
    if (fence) {
      const trimmed = line.trim()
      if (trimmed.startsWith(fence) && !trimmed.slice(fence.length).trim()) fence = undefined
    } else {
      fence = /^ {0,3}(`{3,}|~{3,})/.exec(line)?.[1]
      lines.push(line)
    }
  }
  return { lines, closed: !fence }
}

// 「- 名前　値」の行。区切りは全角の空白で、読むときは半角の空白とタブも受ける。
const row = (name, value) => `- ${name}\u3000${value}`
const valueOf = (line, name) => /^[\t \u3000]+(.+)$/.exec(line.slice(name.length + 2))?.[1].trim()
const startingWith = (lines, name) => lines.filter(line => line.startsWith(`- ${name}`))
const valuesOf = (lines, name) => startingWith(lines, name).map(line => valueOf(line, name)).filter(value => value !== undefined)

// 最後の状態行。4 値のどれでもないとき、状態行が無いとき、コードフェンスが閉じていないときは「未知」。
// 「- 状態」で始まるのに値を読めない行が最後にあるときも、整理の処理と同じく、前の行の値を採らない。
export function stateIn(contents) {
  const { lines, closed } = outsideFences(contents)
  const last = startingWith(lines, '状態').at(-1)
  const state = last && valueOf(last, '状態')
  return closed && states.includes(state) ? state : unknownState
}

// 未除外の扱いについての、最後の答え（add か skip）。記録が無ければ null。
export function answerIn(contents) {
  const value = valuesOf(outsideFences(contents).lines, '未除外の扱い').at(-1)
  return Object.keys(answers).find(answer => answers[answer] === value) ?? null
}

// --- 日付 ---------------------------------------------------------------------------------------------------

// タイムゾーンを決めているように見える行。箇条書き・表・地の文の先頭に「タイムゾーン」があり、その語で終わるか、空白・コロン・
// 等号・かっこが続くもの。見出しと、「タイムゾーンの…」のような文は数えない。同じ文字を続けて 2 か所で受けると、長い空白の行で、
// 時間が長さの 2 乗で伸びるので、2 か所目は、別の文字の後にだけ置く。
const zoneLike = /^[\s|]*(?:(?:[-*+・]|\d+[.)])[\s|*_`]*|[*_`][\s|*_`]*)?タイムゾーン[*_`]*(?:[\s:：=＝|(（]|$)/

// .agent/project.md の「- タイムゾーン　<IANA 名>」の行。ファイルか行が無ければ日本時間。書き方の違う行を読み飛ばすと、案件の
// 指定に気付かずに日本時間を使うことになるので、止まる。
export function zoneIn(data) {
  if (data === null) return defaultZone
  const { lines } = outsideFences(decode(data, 'TIMEZONE_INVALID', '.agent/project.md'))
  const rows = lines.filter(line => zoneLike.test(line))
  const zones = new Set(rows.map(line => (line.startsWith('- タイムゾーン') ? valueOf(line, 'タイムゾーン') : undefined)))
  check(!zones.has(undefined), 'TIMEZONE_INVALID', '「- タイムゾーン　<IANA 名>」の形（名前との間は空白）で書かれていない行がある')
  check(zones.size < 2, 'TIMEZONE_INVALID', '行が 2 つ以上あり、値が違う')
  const [zone = defaultZone] = zones
  check(isZone(zone), 'TIMEZONE_INVALID', `IANA のタイムゾーン名（例: Asia/Tokyo）ではない: ${zone}`)
  return zone
}

// Intl は、IANA 名のほかに、時差（+09:00）と、ICU だけが知る 3 文字の略称（JST など）も受け付ける。
function isZone(zone) {
  const short = ['CET', 'EET', 'EST', 'GMT', 'HST', 'MET', 'MST', 'PRC', 'ROC', 'ROK', 'UCT', 'UTC', 'WET']
  if (!/^[a-z]/i.test(zone) || (zone.length === 3 && !short.includes(zone.toUpperCase()))) return false
  try { return Boolean(new Intl.DateTimeFormat('en', { timeZone: zone })) } catch { return false }
}

// その地域での日付（yyyyMMdd）。
export function dayIn(zone, now) {
  const parts = new Intl.DateTimeFormat('en-u-ca-gregory-nu-latn',
    { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now)
  return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type).value.padStart(2, '0')).join('')
}

// --- progress.md --------------------------------------------------------------------------------------------

const answerRows = gitignore => (gitignore ? [row('未除外の扱い', answers[gitignore])] : [])

// 新しい作業の本文。行の順と見出しは、前の版と同じにする。
export function firstContents({ goal, branch, head, now, gitignore }) {
  return ['# 作業進捗', '', row('目的・完了条件', goal), row('対象ブランチ／基準コミット', `${branch} / ${head}`),
    row('状態', '進行中'), row('完了', 'なし'), row('未完了', goal), row('決定・制約', '指定の作業範囲を守る'),
    row('成果物', 'なし'), row('次の作業', '入力と規約を確認'), row('更新日時', now.toISOString()),
    ...answerRows(gitignore), ''].join('\n')
}

// 更新のたびに末尾に足す塊と、足した後の本文。改行コードは元の本文に合わせる。
export function addUpdate(contents, { status, done, decision, next, now, artifact, gitignore }) {
  const lines = ['## 更新', row('状態', status), row('完了', done), ...(decision ? [row('決定・制約', decision)] : []),
    row('次の作業', next), row('更新日時', now.toISOString())]
  if (artifact) {
    const href = artifact.split('/').map(name =>
      encodeURIComponent(name).replaceAll('(', '%28').replaceAll(')', '%29')).join('/')
    lines.push(row('成果物', `[成果](${href})`))
  }
  const end = contents.includes('\r\n') ? '\r\n' : '\n'
  const changes = [...lines, ...answerRows(gitignore), ''].join(end)
  return { changes, updated: contents + end + changes }
}

// 本文と、対象の行（ブランチと基準コミット）、成果物へのリンク。条件は前の版と同じ。
export function readProgress(data) {
  const contents = decode(data, 'PROGRESS_INVALID', 'progress.md')
  const targets = contents.split(/\r\n?|\n/).map(line => line.trim())
    .filter(line => /^(?:- +)?(?:対象ブランチ／基準コミット|対象)(?:\s|$)/.test(line))
  check(targets.length === 1, 'PROGRESS_INVALID', `「対象ブランチ／基準コミット」の行が 1 つだけ要る（今は ${targets.length}）`)
  const [, branch, commit] =
    /^(?:- +)?(?:対象ブランチ／基準コミット|対象)[ \u3000]+(\S+) \/ (?:基準コミット )?([a-f0-9]{7,64})$/.exec(targets[0]) ?? []
  check(branch, 'PROGRESS_INVALID', '「対象ブランチ／基準コミット」の行は、<ブランチ> / <SHA> の形にする')
  return { contents, branch, commit, artifacts: linksIn(contents) }
}

// リンクの宛先。括弧は対になっているものとして読む。
function linksIn(contents) {
  const paths = []
  for (let i = contents.indexOf(']('); i >= 0; i = contents.indexOf('](', i)) {
    const start = i + 2
    let depth = 1
    for (i = start; i < contents.length && depth && !/[\r\n]/.test(contents[i]); i++) {
      if (contents[i] === '(') depth++
      if (contents[i] === ')') depth--
    }
    check(!depth, 'PROGRESS_INVALID', '閉じていないリンクがある')
    const target = contents.slice(start, i - 1)
    if (target.startsWith('#')) continue
    try { paths.push(decodeURIComponent(target.split('#')[0])) } catch { throw new Refusal('ARTIFACT_INVALID', target) }
  }
  return paths
}
