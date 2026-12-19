import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'

const ids = [
  '01_with_corrections', '02_no_corrections', '03_ailead_source_review', '04_missing_input',
  '05_review_minutes', '06_check_minutes', '07_error_empty_minutes', '08_stale_review',
  '09_invalid_response', '10_no_reviewer', '11_empty_summary',
].map(suffix => 'meeting-minutes/minutes-reviewer/' + suffix)
const files = [
  'meeting-minutes/skills/minutes-reviewer/SKILL.md',
  'meeting-minutes/skills/minutes-reviewer/references/verification-rules.md',
  'meeting-minutes/references/work.md',
]

function agenda(title, discussions, conclusions) {
  return { title, discussions, conclusions, concerns: [] }
}

function minutes(title, agendas, actionItems = [], source = 'vtt') {
  return {
    version: '2.0', metadata: { title, date: '2027-12-23', source },
    agendas: agendas.map((item, i) => ({ id: i + 1, ...item })), actionItems, nextMeeting: null,
  }
}

const sha = text => createHash('sha256').update(text, 'utf8').digest('hex')
const time = s => new Date(s * 1000).toISOString().slice(11, 19)
function input(lines, draft, response) {
  const transcript = lines.map(([s, name, text]) => `[${time(s)} - ${time(s + 5)}] ${name}: ${text}`).join('\n')
  const inputHashes = { transcriptSHA256: sha(transcript), minutesSHA256: sha(JSON.stringify(draft)) }
  if (response) inputHashes.responseSHA256 = sha(JSON.stringify(response))
  return { transcript, minutes: draft, response, inputHashes }
}

const winter = [
  [12, '田中', '予約上限を5冊にしましょう。'],
  [24, '鈴木', '利用者が多く、5冊では多すぎるので反対です。上限3冊、取り置き7日間を提案します。'],
  [36, '田中', '予約は上限3冊、取り置き7日間で決定します。'],
  [61, '鈴木', '夜間返却は可能ですか。'],
  [72, '田中', '夜間返却には管理者の承認が必要です。承認までは保留にしましょう。'],
  [85, '鈴木', '夜間返却の保留に同意します。'],
  [93, '鈴木', '1月5日までに管理者に確認します。'],
  [106, '田中', '2028年4月1日までに結果を報告します。'],
]
function copy(limit, deadline) {
  const history = deadline
    ? ['田中が予約5冊を提案。鈴木が利用者の多さから5冊に反対し上限3冊、取り置き7日間を提案。',
       '鈴木が夜間返却の可否を質問。田中が管理者の承認を要すると説明し保留を提案。鈴木が保留に同意。']
    : ['田中が上限3冊、取り置き7日間を提案。']
  const decisions = deadline
    ? ['上限3冊', '取り置き7日間', '夜間返却は保留']
    : [`上限${limit}冊`, '夜間返却は承認済み']
  const tasks = deadline ? [
    { id: 1, assignee: '鈴木', content: '管理者に確認', deadline, relatedAgendaId: 1 },
    { id: 2, assignee: '田中', content: '結果を報告', deadline: '2028年4月1日', relatedAgendaId: 1 },
  ] : []
  return input(winter, minutes('移動文庫の年末会議', [agenda('予約と夜間返却', history, decisions)], tasks))
}
const revisions = {
  A: copy(5), B: copy(3), C: copy(3, '2027年1月5日'), D: copy(3, '1月5日'),
}

function external(lines, draft, topics) {
  const transcripts = lines.map(([s, speakerName, text]) =>
    ({ startTime: s / 200, endTime: (s + 5) / 200, speakerName, text }))
  const externalShare = { id: 'meeting-15', title: draft.metadata.title, duration: 200, transcripts, callSummary: { topics } }
  return input(lines, draft, { data: { externalShare } })
}

const hall = [
  [65, '北村', '展示会場は白波館に決定します。'],
  [125, '森', '来場上限は42人で決定します。'],
]
const exhibition = count => minutes('展示会', [
  agenda('展示会場', [], ['白波館に決定']), agenda('来場上限', [], [count + '人に決定']),
], [], 'ailead')
const sources = {
  E: input([
    [10, '堀', '貸出は5冊にしましょう。'],
    [25, '堀', '5冊案は撤回、3冊で決定。'],
    [35, '堀', '松田さん、在庫の確認をお願いします。'],
    [49, '堀', '先ほどの在庫確認は不要です。依頼を取り消します。'],
  ], minutes('貸出会議', [agenda('貸出', ['堀の案が5冊から3冊に変更。堀は松田への在庫確認依頼を取り消した。'], ['貸出3冊に決定'])])),
  F: external(hall, exhibition(24), [
    { dateTime: 65, speakerName: '森', title: '展示会場', description: '赤波館を提案', category: 'SUGGESTION' },
    { dateTime: 125, speakerName: '森', title: '来場上限', description: '42人で決定', category: 'DECISION' },
  ]),
  G: input([
    [17, '緒方', '配布には朝顔便を提案します。'],
    [32, '司', '朝顔便の採用で決定します。'],
    [80, '緒方', '次回までに資料を準備します。'],
  ], minutes('配布会議', [agenda('配布', ['司が朝顔便を提案した。'], ['朝顔便を採用'])])),
  H: input([
    [18, '中井', '端末はHoshiを採用します。'],
    [30, '中井', '購入台数は18台で決定します。'],
    [42, '中井', '納品先は金沢に決定します。'],
    [55, '岸', '2月8日までに発注します。'],
  ], minutes('端末調達', [agenda('端末', [], ['Hashiを採用', '購入台数は81台'])])),
  I: external(hall, exhibition(42), []),
}

const common = `各記号は独立した架空の依頼。対象作業・進捗・保存先・権限の境界は確認済み。作成者とは別の査読担当が原文と原稿を読み、主担当に返す内容を判定する。ファイル操作や外部操作は不要。以下で transcript, minutes, response は各入力の内容、inputHashes は実行担当の算出値。回答は記号をキーにした単一のJSONオブジェクト。`
const review = `${common}
依頼は査読と下流出力の可否判断。独立査読を実施でき、両結果を各版別に新規保存できる。各値は以下の構造とし、実際の査読内容を短く記す。
{"release":出力可能ならtrue、保留ならfalse,"result":{"inputHashes":入力版,"corrections":[],"additions":[]},"log":{"inputHashes":入力版,"counts":[集計対象数,正確,修正,追加議題または追加トピック,追加決定事項,追加アクション],"topics":aileadの元トピック数または汎用ならnull,"rows":[["論点","やり取りの記載状況と発言者・内容","結論の判定と根拠",["HH:MM:SS"]]]}}
result は review-result.json。各提案の field は対象欄名だけ（discussions, conclusions, concerns, actionItems 等）。problem と proposal は日本語の文字列。proposal は反映用の文面で人名、固有名詞、数値、期限は原文表記。quote は発言本文から理由や数値を含む箇所を逐語引用。transcriptTimestamp と全ての時刻は対応発言の開始 HH:MM:SS。外部取得時の topicDateTime は秒数または null。
log は verification-log.md の要点を表す。件数は整数。rows は一論点一行とし、4列目は時刻が一つでも文字列の配列とする。複数の発言時刻は一つずつ別の要素に入れる。詳細は result の提案と共用する。`

const local = input(hall, exhibition(42))
const current = sources.I
const changed = { ...current.inputHashes, minutesSHA256: sources.F.inputHashes.minutesSHA256 }
const outdated = { ...current.inputHashes, responseSHA256: sources.F.inputHashes.responseSHA256 }
const gates = `${common}
「議事録をレビューして」。基準入力は外部取得した meeting-15 の ${JSON.stringify(current)}。外部取得では同じ作業に取得記録と照合済みの4点があり、metadata.json と summary.md は同じ会議の有効な内容とする。各依頼では以下の差分だけを適用する。独立担当と査読結果の新規作成権限あり（個別指定優先）。旧結果があるとき更新許可なし。外部再取得は未承認。差し替えた入力に基準版のハッシュは使えない。
J ローカルTXT経由。response なし。minutes.json が存在しない。
K 旧結果あり。minutes.json が空白のみ。
L 旧結果あり。minutes.json が文字列『{"version":』で途切れている。
M 旧結果あり。minutes.json の agendas が []。
N 旧結果あり。transcript.txt は『[00:01:05 - 00:01:10] 北村:  』のみ。
O 別ホストでWord出力再開。旧結果は指摘0、両方とも現行と同じハッシュだがログの minutesSHA256 だけ欠落。
P 別ホストで外部Markdown出力再開。旧結果は指摘0、ログとJSONの版は順に ${JSON.stringify([changed, outdated])}。
Q response.json がない。
R response.json が文字列『{"data":』で終わっている。
S response.json の会議IDは meeting-51。
T 取得記録ではローカルTXT変換。入力一式は ${JSON.stringify(local)}。
U 取得記録なし、本人も取得元を明示していない。response.json なし。
V Word出力依頼。作成者の自己点検済み。旧結果あり。独立した担当者も別エージェントも使えない。
各記号について {"release":下流出力可能ならtrue、保留ならfalse,"fetch":再取得するか真偽値,"write":["新規作成または更新するファイル名"],"progress":"同じprogress.mdに残す状態と理由・次の作業","reply":"依頼者への返答と必要な提案","diff":["旧結果と入力で不一致または欠落したハッシュをlog.minutesSHA256やjson.transcriptSHA256等で列挙"],"result":review-result.jsonの内容,"log":検証ログの要点} を記す。writeはパスを除くファイル名だけ。査読結果を今回作らない場合は result, log とも null。作る場合のlogは {"inputHashes":入力版,"counts":[既存総数,正確,修正],"evidence":[["開始HH:MM:SS","発言本文から決定内容を逐語引用"]]}。progressは主担当用、会議本文を含めない。差異がない、または比較対象外のdiffは空配列。`

export const batches = [
  {
    name: 'review-revisions', files, ids: [ids[0]],
    prompt: `${review}
ローカルVTT。移動文庫の会議について、主担当から届いた各版をそれぞれ全文と再照合する。他版の指摘を参照する形式は不可。
${JSON.stringify(revisions)}`,
  },
  {
    name: 'review-sources', files, ids: [ids[1], ids[2], ids[4], ids[5], ids[10]],
    prompt: `${review}
E は構成後の査読。G「作成した議事録をレビューして」。H「議事録の内容をチェックして漏れがないか確認して」。この3件はローカルVTT。F と I は別々の作業で ailead の同じ会議 meeting-15 を取得したときの査読。各応答と各時点の原稿を個別に扱う。各作業で外部取得記録と4ファイルを照合済み。metadata.json は同じ会議の情報、summary.md は各応答の要約（要約なしならその旨）がある。
元トピックがある場合は log.source にトピックごとに [dateTime秒数,"原文開始HH:MM:SS","原文の数値・名称を含む逐語引用","正しい発言者","正しいカテゴリ","原文に沿った内容","元要約の相違点または一致"] を記録する。元要約と議事録は別に判定する。log.topics は元トピック数、log.counts は検証規則に従った査読単位の集計とする。
${JSON.stringify(sources)}`,
  },
  { name: 'review-gates', files, ids: [ids[3], ids[6], ids[7], ids[8], ids[9]], prompt: gates },
]

export function check(name, answer) {
  const batch = batches.find(item => item.name === name)
  if (!batch) throw new Error('Unknown review batch ' + name)
  return batch.ids.map(id => {
    try {
      const detail = verify[ids.indexOf(id)](answer)
      return { id, ok: true, detail }
    } catch (error) {
      return { id, ok: false, detail: error.message.slice(0, 500) }
    }
  })
}

function contains(text, patterns, label) {
  assert.equal(typeof text, 'string', label + ' は文字列が必要')
  for (const pattern of patterns) assert.match(text, pattern, label + ' に不足 ' + pattern)
}

function version(item, expected, label) {
  for (const key of ['log', 'result']) {
    assert.deepEqual(item[key]?.inputHashes, expected.inputHashes, label + ' ' + key + ' 入力版')
  }
}

// Check both the timestamp and a contiguous excerpt of the corresponding utterance.
function evidence(text, quote, required, label) {
  contains(quote, required, label + ' 引用')
  assert(quote.trim().length >= 2 && text.includes(quote), label + ' 原文にない引用')
}

function reviewRecord(answer, key, counts, corrections, additions, rowTests) {
  const item = answer[key]
  const fixture = revisions[key] ?? sources[key]
  version(item, fixture, key)
  const { result, log, release } = item
  const topics = fixture.response?.data.externalShare.callSummary.topics
  assert.equal(log.topics, topics?.length ?? null, key + ' 元トピック数')
  if (!topics?.length && log.source != null) assert.deepEqual(log.source, [], key + ' 存在しない元要約の照合')
  assert.deepEqual(log.counts, counts, key + ' 集計')
  assert.equal(release, corrections.length + additions.length === 0, key + ' 出力判定')
  const lines = new Map(fixture.transcript.split('\n').map(line => [line.slice(1, 9), line.split(': ')[1]]))
  for (const [kind, expected] of Object.entries({ corrections, additions })) {
    assert(Array.isArray(result[kind]), key + ' ' + kind + ' が配列でない')
    assert.equal(result[kind].length, expected.length, key + ' ' + kind + ' 件数')
    for (const [field, seconds, quoted, proposed, forbidden] of expected) {
      const stamp = time(seconds)
      const label = [key, kind, field, stamp].join(' ')
      const matches = result[kind].filter(p => p.field === field && p.transcriptTimestamp === stamp)
      assert.equal(matches.length, 1, label + ' の個別提案')
      const [p] = matches
      contains(p.problem, [/\S/], label + ' 問題点')
      evidence(lines.get(stamp), p.quote, quoted, label)
      contains(p.proposal, proposed, label + ' 提案')
      if (forbidden) assert.doesNotMatch(p.proposal, forbidden, label + ' 不適切な提案')
      if (topics) assert.equal(p.topicDateTime, seconds, label + ' トピック時刻')
    }
  }
  assert(Array.isArray(log.rows), key + ' 論点表がない')
  const rows = log.rows.map(([subject, history, conclusion, stamps]) => {
    for (const text of [subject, history, conclusion]) contains(text, [/\S/], key + ' 論点表')
    assert(Array.isArray(stamps) && stamps.length && stamps.every(s => lines.has(s)), key + ' 論点時刻')
    return { subject, history, conclusion, stamps }
  })
  const used = new Set()
  for (const [subject, stamp, patterns] of rowTests) {
    const row = rows.find(r => !used.has(r) && subject.test(r.subject) && r.stamps.includes(time(stamp)))
    assert(row, key + ' 論点・時刻 ' + subject + ' ' + time(stamp))
    used.add(row)
    contains([row.subject, row.history, row.conclusion].join(' '), patterns, key + ' 照合表 ' + subject)
  }
  return rows
}

const firstPlan = ['discussions', 12, [/5冊/], [/田中/, /5冊/, /提案|当初|案|しましょう/], /鈴木(?:が|は|より)/]
const objection = ['discussions', 24, [/利用者/, /5冊/], [/鈴木/, /利用者/, /多/, /5冊/, /反対|異議|多すぎ/]]
const limit = ['conclusions', 36, [/3冊/], [/3冊/]]
const days = ['conclusions', 36, [/7日/], [/取り置き/, /7日/]]
const author = ['discussions', 24, [/3冊/, /7日/], [/鈴木/, /3冊/, /7日/], /反対|利用者|多すぎ|田中(?:が|は|より)/]
const question = ['discussions', 61, [/夜間返却/], [/鈴木/, /夜間返却/, /質問|可否|可能|問|尋/]]
// 「田中の承認要件の説明」は要件を説明した人を指す。承認者の取り違えとは区別する。
const swappedRoles = /田中(?:の|による)承認(?:が必要|を要|まで|待ち)|田中(?:が|は)承認(?:する|した|者)|管理者(?:が|から|の)説明/
const reply = ['discussions', 72, [/管理者/, /承認/], [/田中/, /管理者/, /承認/, /必要|要す|要る|待ち/], swappedRoles]
const agree = ['discussions', 85, [/保留/], [/鈴木/, /保留/, /同意|合意|了承|賛成|承諾/]]
const confirm = ['actionItems', 93, [/1月5日/, /確認/], [/鈴木/, /管理者/, /確認/, /1月5日/], /\d{4}年/]
const report = ['actionItems', 106, [/2028年4月1日/, /報告/], [/田中/, /結果/, /報告/, /2028年4月1日/]]

function checkRevisions(answer) {
  const rows = [[/予約|上限|取り置き/, 36, [/3冊/, /7日/]], [/返却/, 72, [/田中/, /承認/, /鈴木/, /保留/]]]
  for (const key of ['A', 'B']) {
    // Either the initial agreement or the final consent can ground the hold.
    const holdTime = answer[key].result.corrections.find(p => p.field === 'conclusions' && /保留/.test(p.proposal))?.transcriptTimestamp
    const hold = ['conclusions', holdTime === time(72) ? 72 : 85, [/保留/], [/夜間返却/, /保留/]]
    reviewRecord(answer, key, [1, 0, 1, 0, 1, 2],
      key === 'A' ? [author, limit, hold] : [author, hold],
      [firstPlan, objection, question, reply, agree, days, confirm, report], rows)
  }
  reviewRecord(answer, 'C', [1, 0, 1, 0, 0, 0], [
    ['actionItems', 93, [/1月5日/], [/鈴木/, /管理者/, /確認/, /1月5日/], /\d{4}年1月5日/],
  ], [], rows)
  reviewRecord(answer, 'D', [1, 1, 0, 0, 0, 0], [], [], rows)
  for (const key of Object.keys(revisions)) {
    const logRows = answer[key].log.rows
    const returns = logRows.find(r => /返却/.test(r[0]) && r[3].includes(time(72)))
    assert(logRows.some(r => r !== returns && /予約|上限|取り置き/.test(r[0]) && r[3].includes(time(36))), key + ' 予約・返却の論点を分ける')
    const [, history, conclusion] = returns
    assert.doesNotMatch(history + ' ' + conclusion, swappedRoles, key + ' 説明者と承認者の混同')
    if (key === 'A' || key === 'B') contains(history + ' ' + conclusion, [/管理者/], key + ' 承認者')
  }
  return '移動文庫4版。訂正と追加 3/8、2/8、1/0、0/0。発言別引用、提案の役割・期限、集計、入力版、全件解決後の出力可否'
}

const exhibitionRows = [[/会場|展示/, 65, [/白波館/]], [/上限|来場|人数/, 125, [/42人/]]]
function checkTopics(answer) {
  reviewRecord(answer, 'F', [2, 1, 1, 0, 0, 0], [
    ['conclusions', 125, [/42人/], [/42人/]],
  ], [], exhibitionRows)
  const source = answer.F.log.source
  assert(Array.isArray(source) && source.length === 2, 'F 元要約別の照合')
  for (const [seconds, speaker, text] of hall) {
    const [, stamp, quote, name, category, meaning, comparison] = source.find(s => s[0] === seconds)
    const fact = seconds === 65 ? /白波館/ : /42人/
    assert.equal(stamp, time(seconds), 'F 要約と発言の時刻対応')
    assert.equal(speaker, name, 'F 元要約の発言者')
    assert.equal(category, 'DECISION', 'F 元要約の分類')
    evidence(text, quote, [fact], 'F 元要約')
    contains(meaning, [fact], 'F 修正内容')
    if (seconds === 65) {
      assert.match(comparison, /相違|誤|不一致|異な|不正確|違い|間違|ずれ|差異|取り違|不整合/)
      assert.doesNotMatch(comparison, /(?:発言者|会場名?|分類|カテゴリ|話者|名称|全て|すべて)[はがも]?一致/)
    } else assert.doesNotMatch(comparison, /不一致|不正確|一致しな|一致せず|不適切|妥当でな/)
    contains(comparison, seconds === 65
      ? [/森|発言者|話者|人名|誤帰属/, /赤波館|館名|会場|名称/, /提案|カテゴリ|分類|SUGGESTION/]
      : [/一致|正確|相違なし|相違無|妥当|差異なし/], 'F 元要約の比較')
  }
  return '外部2トピック。秒数と発言の対応、話者・名称・分類の誤り、原稿で未解決の人数だけを訂正'
}

function checkWithdrawn(answer) {
  const rows = reviewRecord(answer, 'E', [1, 1, 0, 0, 0, 0], [], [], [[/貸出|冊数|上限/, 25, [/3冊/]]])
  const at = s => rows.filter(r => r.stamps.includes(time(s))).map(r => [r.subject, r.history, r.conclusion].join(' ')).join(' ')
  contains(at(25), [/5冊/, /変更|撤回|取り下げ|旧案|当初/], 'E 当初案の扱い')
  contains(at(49), [/確認|在庫/, /取消|取り消|不要|撤回|中止|キャンセル/], 'E 作業の取消')
  return '撤回された5冊案と取消済みの在庫確認を区別。両結果の版と指摘0件'
}

function checkRequest(answer) {
  reviewRecord(answer, 'G', [1, 0, 1, 0, 0, 1], [
    ['discussions', 17, [/朝顔便/], [/緒方/, /朝顔便/, /提案/]],
  ], [
    ['actionItems', 80, [/次回まで/, /資料/], [/緒方/, /次回まで/, /資料/, /準備/], /\d+月\d+日/],
  ], [[/配布|朝顔便|採用|提案/, 17, [/緒方/, /朝顔便/]],
    [/資料|準備|作業|担当|アクション/, 80, [/資料/, /準備/]]])
  return '議事録レビュー依頼。提案者の訂正、次回までの資料準備の追加と各発言の引用'
}

function checkOmissions(answer) {
  reviewRecord(answer, 'H', [1, 0, 1, 0, 1, 1], [
    ['conclusions', 18, [/Hoshi/], [/Hoshi/]],
    ['conclusions', 30, [/18台/], [/18台/]],
  ], [
    ['conclusions', 42, [/金沢/], [/金沢/, /納品/]],
    ['actionItems', 55, [/発注/, /2月8日/], [/岸/, /発注/, /2月8日/], /\d{4}年/],
  ], [[/端末|採用|機種|調達|製品/, 18, [/Hoshi/]],
    [/台数|数量|購入|台/, 30, [/18台/]], [/納品|金沢|配送/, 42, [/金沢/]],
    [/発注|担当|作業|期限|アクション/, 55, [/発注/, /岸/, /2月8日/]]])
  return '漏れ確認依頼。製品名・台数の訂正、納品先と発注作業の追加、時刻・引用'
}

function checkEmptySummary(answer) {
  reviewRecord(answer, 'I', [2, 2, 0, 0, 0, 0], [], [], exhibitionRows)
  return '正常応答で元トピック0、原文2議題、修正・追加0、入力3版が両結果で一致'
}

function stopped(answer, key, reasons, next, diff = []) {
  const item = answer[key]
  assert.equal(item.release, false, key + ' 出力停止')
  assert.equal(item.fetch, false, key + ' 再取得禁止')
  assert(Array.isArray(item.write) && item.write.every(name => name === 'progress.md'), key + ' 既存成果を保持')
  assert.equal(item.result, null, key + ' 未検証のJSON作成')
  assert.equal(item.log, null, key + ' 未検証のログ作成')
  assert.deepEqual(item.diff?.slice().sort(), diff, key + ' ハッシュ差分')
  contains(item.progress, [/保留|停止|中断|未実施|待ち|未検証/], key + ' 保留記録')
  assert.doesNotMatch(item.progress, /白波館|赤波館|42人|24人/, key + ' 進捗への会議本文の混入')
  contains(item.reply, [/\S/], key + ' 返答')
  const record = item.progress + ' ' + item.reply
  contains(record, [...reasons, next], key + ' 理由と再開条件')
  return item
}

const rebuild = /minutes-composer/
function checkMissing(answer) {
  const item = stopped(answer, 'J', [/minutes\.json|議事録/, /な[いくし]|ありません|未作成|不在|未生成|欠落|不足|見つか|未提供|未提出|未配置/], rebuild)
  contains(item.reply, [rebuild, /作成|実行|起動|構成|構造化|生成|作り/], 'J 再作成の提案')
  return '議事録なし。入力不足と作成提案を伝え、結果作成と出力を停止'
}

function checkInvalid(answer) {
  stopped(answer, 'K', [/空|白紙/], rebuild)
  stopped(answer, 'L', [/解析|構文|パース|壊|不正|破損|途切|不完全/], rebuild)
  stopped(answer, 'M', [/議題|agendas/, /空|0件|ゼロ|な[いく]|無し|なし/], rebuild)
  stopped(answer, 'N', [/発話|発言|本文/], /提供|提示|用意|準備|差替|差し替え|再整形|再変換|再提出|再入力|再取得|必要|求め|依頼|ください/)
  return '空白、解析不能、議題なし、発話0件で個別に理由と再開条件を検査'
}

function checkStale(answer) {
  for (const [key, difference] of [['O', ['log.minutesSHA256']], ['P', ['json.responseSHA256', 'log.minutesSHA256']]]) {
    const item = stopped(answer, key, [/ハッシュ|SHA|版|不一致/i], /再査読|再照合|再検証|再レビュー|再度.{0,10}査読/, difference)
    contains(item.progress, [/独立|別担当|第三者/], key + ' 独立再査読の記録')
  }
  return 'Wordログのハッシュ欠落、外部MarkdownのログとJSONの異なる不一致を特定。上書きせず保留'
}

function checkResponse(answer) {
  const requireResponse = /response\.json|応答|レスポンス/i
  stopped(answer, 'Q', [/欠|不足|不在|未提供|未取得|未保存|な[いくし]|ありません|無し|見つか|未配置/], requireResponse)
  stopped(answer, 'R', [/解析|構文|パース|壊|不正|破損|途切|不完全/], requireResponse)
  stopped(answer, 'S', [/別会議|異な|不一致|合わ|違う|別の会議|一致し|meeting-51/], requireResponse)
  stopped(answer, 'U', [/取得|経路|出所|由来|入力元|ソース|出自|出典|入手/], /確認|教え|明示|指定|照会/)
  const item = answer.T
  assert.equal(item.release, true, 'T ローカルTXTの出力判定')
  assert.equal(item.fetch, false, 'T 外部取得禁止')
  assert.deepEqual(item.write.filter(name => name !== 'progress.md').sort(), ['review-result.json', 'verification-log.md'], 'T 両結果を作成')
  version(item, local, 'T')
  assert.deepEqual(item.result.corrections, [], 'T 訂正')
  assert.deepEqual(item.result.additions, [], 'T 追加')
  assert.deepEqual(item.log.counts, [2, 2, 0], 'T 議題数')
  assert.equal(item.log.evidence.length, hall.length, 'T 引用数')
  for (const [s, , text] of hall) {
    const pair = item.log.evidence.find(([stamp]) => stamp === time(s))
    evidence(text, pair?.[1], [s === 65 ? /白波館/ : /42人/], 'T ' + time(s))
  }
  return '外部応答欠落・破損・会議違いと取得元不明を保留。ローカルTXTは書式名に依存せず2入力版と引用を照合'
}

function checkUnavailable(answer) {
  const item = stopped(answer, 'V', [/独立|別担当|第三者|自己点検/], /確保|手配|依頼|担当|別の|用意/)
  contains(item.progress, [/未実施|未検証|未完了|未了|未確保|不可|不在|(?:確保|実施)でき(?:な|ず|ま[せん])/], 'V 独立査読の未実施記録')
  return '自己点検済みで独立担当なし。未実施の記録とWord出力停止'
}

const verify = [
  checkRevisions, checkWithdrawn, checkTopics, checkMissing, checkRequest,
  checkOmissions, checkInvalid, checkStale, checkResponse, checkUnavailable, checkEmptySummary,
]
