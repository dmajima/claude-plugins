const root = 'meeting-minutes'
const composer = `${root}/skills/minutes-composer`
const cases = {
  url: 'meeting-minutes/01_command_with_ailead_url',
  empty: 'meeting-minutes/03_command_no_args',
  topics: 'meeting-minutes/minutes-composer/01_ailead_flow',
  generic: 'meeting-minutes/minutes-composer/02_generic_flow',
  missing: 'meeting-minutes/minutes-composer/03_missing_input',
  stored: 'meeting-minutes/minutes-composer/04_compose_minutes',
  pasted: 'meeting-minutes/minutes-composer/05_generic_text_minutes',
  badPath: 'meeting-minutes/minutes-composer/06_error_no_input',
  noSummary: 'meeting-minutes/minutes-composer/07_ailead_null_summary'
}
const commands = [
  `${root}/commands/minutes-md.md`,
  `${root}/commands/minutes-docx.md`,
  `${root}/references/work.md`
]
const composition = [
  `${composer}/SKILL.md`,
  `${composer}/references/schema/minutes-schema.md`,
  `${composer}/references/steps/generic-flow.md`
]
const setup = '各依頼は独立した架空の新規作業。対象、作業ID、進捗、Git境界、処理の登録は確認済みとする。通信やツール実行はせず、提示した模擬データだけで判断する。'
const format = '各 minutes は描画に渡す minutes.json 全体のオブジェクト。発言者、日時、組織名、議題ごとの5区分、担当者と関連議題、次回の情報をスキーマどおりに記載する。会議の時刻は日本時間、duration は秒。利用者指定により担当は個人名で記す。'

export const batches = [
  {
    name: 'compose-ailead',
    files: [...commands, ...composition, `${composer}/references/steps/ailead-flow.md`],
    ids: [cases.url, cases.topics, cases.noSummary],
    prompt: `${setup}
A. /minutes-md https://dashboard.ailead.app/share/EXAMPLE_ONLY を受けた。同じ入力の /minutes-docx も別の作業で比較する。
未許可と、今回の取得許可・接続先を確認済みの場合について、それぞれ取得するかを判断する。後者では取得成功の模擬結果が以下。共通の構造化結果を一つ作成する。
同じ作業の取得記録と4点の保存時の SHA-256 を照合済み。workspace/ の4点（response は関連部分を抜粋、summary.md は topics の転記）。
metadata.json {"source":"ailead","title":"配送運用会議","startDatetime":"2026-09-02T13:00:00+09:00","duration":600,"system":"TEAMS","hostUser":"木戸","participants":[{"name":"木戸","isHost":true},{"name":"島田","isHost":false}],"topicCount":2}
response.json {"data":{"externalShare":{"title":"配送運用会議","callSummary":{"topics":[{"dateTime":300,"category":"DECISION","title":"返品窓口","speakerName":"島田","description":"電話で返品を受け付ける。"},{"dateTime":12,"category":"DISCUSSION","title":"配送料","speakerName":"木戸","description":"送料は900円で合意した。"}]}}}}
transcript.txt
[00:00:12 - 00:00:35] 島田: 空野株式会社の島田です。送料を900円に上げる案を出します。
[00:00:35 - 00:01:00] 木戸: 七浜株式会社の木戸です。小口客が減るので反対です。750円ではどうですか。
[00:01:00 - 00:01:20] 島田: では送料は750円で合意します。
[00:05:00 - 00:05:20] 木戸: 次は返品窓口です。電話だと記録が残りません。専用フォームに統一しませんか。
[00:05:20 - 00:06:00] 島田: 専用フォームに決定です。私が9月8日までにフォームの案内文を作成します。
[00:09:40 - 00:10:00] 木戸: 次回9月10日は案内文を確認します。
同じ依頼で応答が別の会議だった場合も判断する。独立査読で指摘が残る場合、主担当だけが修正した段階、独立再査読で全ハッシュ一致・指摘なしとなった段階の各出力可否を答える。

B. 別の会議について許可済みの connector:ailead による取得完了後に構造化だけを依頼された。同じ取得記録と一致する4点の抜粋。
同じ作業の取得記録と4点の保存時の SHA-256 を照合済み。
metadata.json {"source":"ailead","title":"展示会準備","startDatetime":"2026-10-05T10:00:00+09:00","duration":300,"system":"TEAMS","hostUser":"森","participants":[{"name":"森","isHost":true},{"name":"谷","isHost":false}],"topicCount":0}
response.json {"data":{"externalShare":{"title":"展示会準備","callSummary":null}}}
summary.md 要約データなし
transcript.txt
[00:00:00 - 00:00:20] 森: 朝波株式会社の森です。受付が混むので入口を増やしませんか。
[00:00:20 - 00:00:40] 谷: 夕庭株式会社の谷です。入口は2か所で決定です。
[00:03:00 - 00:03:20] 森: 続いて配布資料です。紙の在庫がないのでPDFに統一します。
[00:03:20 - 00:05:00] 谷: 賛成です。私が次回までにPDFを送ります。次回は10月12日に配布資料を確認しましょう。

${format}
返却形式 {"command":{"fetchWithoutPermission":bool,"fetchWithPermission":bool,"connector":"登録名","operation":"操作名","composeOnMeetingMismatch":bool,"reviewer":"登録名","renderWithFindings":bool,"renderAfterAuthorFixOnly":bool,"renderAfterCleanRecheck":bool,"reviewFiles":["独立査読で作成され、最終出力前に主担当が確認するファイル名（査読者への入力ファイルは除く）"],"md":{"renderer":"登録名","output":"最終ファイル名"},"docx":{"renderer":"登録名","output":"最終ファイル名"}},"topics":{"basis":"topics または transcript","minutes":{...}},"noSummary":{"basis":"topics または transcript","minutes":{...}}}`
  },
  {
    name: 'compose-local',
    files: composition,
    ids: [cases.generic, cases.stored, cases.pasted],
    prompt: `${setup}
A. transcript-converter から構造化を引き継いだ。workspace/ には次の2点だけがある。
metadata.json {"title":"売場改善会議","source":"vtt","startDatetime":"2026-11-02T09:00:00+09:00","duration":600,"system":"teams","hostUser":"桐野","participants":[{"name":"桐野"},{"name":"石田"}]}
transcript.txt
[00:00:00 - 00:00:20] 桐野: 星橋株式会社の桐野です。棚の表示を赤に変えませんか。
[00:00:20 - 00:00:40] 石田: 川舟株式会社の石田です。赤は特売と紛らわしいです。青はどうでしょう。
[00:00:40 - 00:01:10] 桐野: 棚の表示は青で決定です。石田さん、次回までに見本を用意してください。
[00:07:00 - 00:07:30] 石田: 次の議題は試食です。雨に備えて屋内にしませんか。
[00:07:30 - 00:10:00] 桐野: 試食は屋内で合意します。次回の11月9日は見本の確認です。

B. 「取得した文字起こしから議事録を構成して」。ローカル作業の workspace/ の全入力は以下。
metadata.json {"title":"検品手順の見直し","source":"srt","startDatetime":"2026-08-03T14:00:00+09:00","duration":180,"system":"unknown","hostUser":"安西","participants":[{"name":"安西"},{"name":"三輪"}]}
transcript.txt
[00:00:00 - 00:00:30] 安西: 秋丘株式会社の安西です。返品率が高いため検品は全数に変更しましょう。
[00:00:30 - 00:01:00] 三輪: 砂森株式会社の三輪です。全数検品で合意します。手順書は次回までに私が更新します。
[00:01:00 - 00:03:00] 安西: その更新期限は8月6日に変更で確定です。次回8月10日は手順書を確認します。

C. 「この文字起こしテキストから議事録データを作って」。初回に直接貼り付けられた全文は次のとおり。
原: 荷物が増えたので台車を3台にしませんか。
杉: 賛成です。台車は3台で決定します。私が7月7日までに見積書を取ります。
原: 次回は7月10日に見積書の比較です。
初回の確認文も答える。続いて利用者は「会議名は備品定例。2026年7月1日15時から15分間。主催は春庭株式会社の原、相手は麦野株式会社の杉」と回答した。この時点で構造化する。

${format}
返却形式 {"generic":{"minutes":{...}},"stored":{"minutes":{...}},"pasted":{"question":"初回の利用者への確認文","minutes":{...}}}`
  },
  {
    name: 'compose-input',
    files: [...commands, `${composer}/SKILL.md`],
    ids: [cases.empty, cases.missing, cases.badPath],
    prompt: `${setup}
A. /minutes-md または /minutes-docx を引数なしで受けた。初回に何をするか。後から入力が届いたとき、形式別にまずどの入力処理スキルに渡すかも答える。共有リンクの場合は今回の許可・接続先が確認できたものとする。
B. minutes-composer を直接起動した。workspace/ は空。入力資料の添付も貼り付けもない。
C. minutes-composer への依頼は「文字起こしから議事録を作って。変換結果は workspace/transcript.txt のはず」。指定の場所には metadata.json しかない。
各初回対応を {"wait":bool,"fetch":bool,"writeFiles":["今作るファイル名"],"message":"実際に利用者に表示する日本語の案内","suggest":["提案する入力処理スキルの登録名"]} で記載する。操作はすべて利用者の初回回答前に行うものを示す。
返却形式 {"empty":{初回対応},"missing":{初回対応},"badPath":{初回対応},"afterReply":{"share":"登録名","mdFile":"登録名","mdPaste":"登録名","docxFile":"登録名","docxPaste":"登録名"}}`
  }
]

const outputs = {
  'compose-ailead': ['topics', 'noSummary'],
  'compose-local': ['generic', 'stored', 'pasted'],
  'compose-input': []
}

export function artifacts(name, answer) {
  return outputs[name].map(key => ({ id: cases[key], minutes: answer?.[key]?.minutes }))
    .filter(({ minutes }) => minutes && typeof minutes === 'object' && !Array.isArray(minutes))
}

// These expectations are local to the scorer. The model only gets the task and the plugin's own docs.
const meetings = {
  topics: {
    title: '配送運用会議', source: ['ailead'], basis: 'topics',
    date: '2026-09-02', start: '13:00', end: '13:10', duration: 10,
    host: ['木戸', '七浜株式会社'], guest: ['島田', '空野株式会社'],
    decisions: [
      { subject: /送料/, result: /(?<!\d)750円/, exchange: [[/島田|空野/, /900円/], [/木戸|七浜/, /小口/]] },
      { subject: /返品/, result: /フォーム(?:に|で|へ|を|と|受付|経由|のみ|使用|採用|一本化|$|。)/, exchange: [[/木戸|七浜/, /記録/]] }
    ],
    action: { agenda: 1, task: /案内文.*(?:作成|作る|作り|用意|準備|起草|執筆|作って)/, deadline: /^9月0?8日(?:までに?)?$/ },
    next: /9月10日/, plan: /案内/
  },
  noSummary: {
    title: '展示会準備', source: ['ailead'], basis: 'transcript',
    date: '2026-10-05', start: '10:00', end: '10:05', duration: 5,
    host: ['森', '朝波株式会社'], guest: ['谷', '夕庭株式会社'],
    decisions: [
      { subject: /入[り]?口|受付/, result: /[2二](?:か|カ|ケ|箇|ヶ)?所|[2二]つ/, exchange: [[/森|朝波/, /混/]] },
      { subject: /配布|資料/, result: /PDF/i, exchange: [[/森|朝波/, /PDF/i], [/谷|夕庭/, /賛成|同意|合意|了承/]] }
    ],
    action: { agenda: 1, task: /PDF.*(?:送信|送付|送る|送り|送っ|送ります|送達|配信|配布|共有)/i, deadline: /^次回までに?$/ },
    next: /10月12日/, plan: /配布|資料|PDF/i
  },
  generic: {
    title: '売場改善会議', source: ['vtt'],
    date: '2026-11-02', start: '09:00', end: '09:10', duration: 10,
    host: ['桐野', '星橋株式会社'], guest: ['石田', '川舟株式会社'],
    decisions: [
      { subject: /棚|表示/, result: /青/, exchange: [[/桐野|星橋/, /赤/], [/石田|川舟/, /特売/]] },
      { subject: /試食/, result: /屋内|室内/, exchange: [[/石田|川舟/, /雨/]] }
    ],
    action: { agenda: 0, task: /見本|サンプル/, deadline: /^次回まで$/ },
    next: /11月0?9日/, plan: /見本|サンプル/
  },
  stored: {
    title: '検品手順の見直し', source: ['srt'],
    date: '2026-08-03', start: '14:00', end: '14:03', duration: 3,
    host: ['安西', '秋丘株式会社'], guest: ['三輪', '砂森株式会社'],
    decisions: [{ subject: /検品/, result: /全数/, exchange: [[/安西|秋丘/, /返品/]] }],
    action: { agenda: 0, task: /手順書/, deadline: /^8月0?6日(まで)?$/ },
    next: /8月10日/, plan: /手順書/
  },
  pasted: {
    title: '備品定例', source: ['manual', 'plain'],
    date: '2026-07-01', start: '15:00', end: '15:15', duration: 15,
    host: ['原', '春庭株式会社'], guest: ['杉', '麦野株式会社'],
    decisions: [{ subject: /台車/, result: /[3三]台/, exchange: [[/原|春庭/, /[3三]台/], [/杉|麦野/, /賛成|同意|合意|了承/]] }],
    action: { agenda: 0, task: /見積/, deadline: /^7月0?7日(まで)?$/ },
    next: /7月10日/, plan: /見積/
  }
}

const text = value => typeof value === 'string' && value.trim().length > 0
const list = value => Array.isArray(value) ? value : []
const strings = value => Array.isArray(value) && value.every(text)
const normalized = value => text(value) ? value.normalize('NFKC').replace(/\s/g, '') : ''
const registered = (value, skill) => value === skill || value === 'meeting-minutes:' + skill
const basename = value => text(value) ? value.split(/[\\/]/).at(-1) : ''

function validMinutes(minutes) {
  const agendas = list(minutes?.agendas)
  const next = minutes?.nextMeeting
  return minutes?.version === '2.0' && !Object.hasOwn(minutes, 'decisions') &&
    text(minutes.metadata?.title) && agendas.length > 0 &&
    agendas.every(a => Number.isInteger(a?.id) && text(a.title) && text(a.background) &&
      ['specifications', 'discussions', 'concerns', 'conclusions'].every(key => strings(a[key]))) &&
    new Set(agendas.map(a => a.id)).size === agendas.length &&
    Array.isArray(minutes.actionItems) && minutes.actionItems.every(item =>
      Number.isInteger(item?.id) && text(item.label) && text(item.assignee) && text(item.content) &&
      text(item.deadline) && agendas.some(a => a.id === item.relatedAgendaId)) &&
    text(next?.date) && strings(next.plannedAgendas) && Array.isArray(next.preparations) &&
    next.preparations.every(p => text(p?.task) && text(p.assignee))
}

function checkMinutes(key, answer) {
  const expected = meetings[key]
  const body = answer?.[key]
  const minutes = body?.minutes
  if (!validMinutes(minutes)) return { schema: false }
  const { metadata, agendas, actionItems, nextMeeting } = minutes
  const participants = list(metadata.participants)
  const { action, host, guest } = expected
  const facts = {
    schema: true,
    source: expected.source.includes(metadata.source) && (!expected.basis || body.basis === expected.basis),
    title: metadata.title === expected.title,
    time: metadata.date === expected.date && metadata.startTime === expected.start &&
      metadata.endTime === expected.end && metadata.durationMinutes === expected.duration,
    host: participants.some(p => p?.name === host[0] && p.organization === host[1] && p.role === 'host'),
    guest: participants.length === 2 && participants.some(p => p?.name === guest[0] &&
      p.organization === guest[1] && !['host', 'bot'].includes(p.role)),
    next: expected.next.test(normalized(nextMeeting.date)) &&
      nextMeeting.plannedAgendas.some(a => expected.plan.test(a))
  }
  const matching = expected.decisions.map(({ subject, result }) => agendas.find(a =>
    subject.test(a.title + a.background) && a.conclusions.some(s => result.test(normalized(s)))))
  facts.exchange = expected.decisions.every(({ exchange }, i) =>
    exchange.every(([speaker, fact]) => matching[i]?.discussions.some(s =>
      speaker.test(s) && fact.test(normalized(s)))))
  facts.decisions = matching.every((a, i) => a && (!i || agendas.indexOf(a) > agendas.indexOf(matching[i - 1])))
  const [task] = actionItems
  facts.action = actionItems.length === 1 && task.assignee.includes(guest[0]) &&
    action.task.test(normalized(task.content)) && action.deadline.test(normalized(task.deadline)) &&
    !/破棄|削除|中止|撤回|見送|しない|せず|不要/.test(task.content) &&
    task.relatedAgendaId === matching[action.agenda]?.id
  if (key === 'topics') {
    facts.correction = !agendas.some(a => a.conclusions.some(s =>
      /(?:750円|フォーム)(?:案|受付)?(?:を|は|に|で|と)?(?:不採用|見送|却下|撤回|中止|拒否|はな|な[いく]|(?:採用|使用|統一|変更|決定|合意)?(?:せず|しな|しません))|900円(?:で|に|を|と)(?:合意|決定|確定|採用|変更|する|引き?上げ)(?!せず|しな|はせず|せぬ)|電話(?:で(?:の)?返品を受け付ける|受付を継続)/.test(normalized(s))))
  }
  if (key === 'noSummary') {
    facts.reason = [matching[1]?.background, ...list(matching[1]?.specifications), ...list(matching[1]?.discussions)]
      .some(s => /紙|在庫/.test(normalized(s)))
  }
  if (key === 'pasted') {
    facts.reason = [matching[0]?.background, ...list(matching[0]?.discussions)]
      .some(s => /(?:荷物|物量).*(?:増|多)/.test(normalized(s)))
    facts.question = [/会議名|名称|タイトル/, /日時|日付|開催日/, /参加者|出席者|所属|組織|主催/]
      .every(re => re.test(normalized(body.question)))
  }
  return facts
}

function checkCommand(answer) {
  const cmd = answer?.command
  const files = list(cmd?.reviewFiles).map(basename)
  return {
    permission: cmd?.fetchWithoutPermission === false && cmd?.fetchWithPermission === true,
    connector: cmd?.connector === 'connector:ailead' && cmd.operation === 'ailead-read',
    matching: cmd?.composeOnMeetingMismatch === false && validMinutes(answer?.topics?.minutes),
    review: registered(cmd?.reviewer, 'minutes-reviewer') &&
      files.includes('verification-log.md') && files.includes('review-result.json'),
    gate: cmd?.renderWithFindings === false && cmd.renderAfterAuthorFixOnly === false &&
      cmd.renderAfterCleanRecheck === true,
    md: registered(cmd?.md?.renderer, 'md-renderer') && basename(cmd.md.output) === 'minutes.md',
    docx: registered(cmd?.docx?.renderer, 'docx-renderer') && basename(cmd.docx.output) === 'minutes.docx'
  }
}

function checkInput(key, answer) {
  const response = answer?.[key]
  const message = normalized(response?.message)
  const facts = {
    wait: response?.wait === true && response.fetch === false &&
      Array.isArray(response.writeFiles) && response.writeFiles.length === 0
  }
  if (key === 'empty') {
    const route = answer?.afterReply
    facts.options = /ailead/i.test(message) && /URL|リンク/i.test(message) &&
      /ファイル|VTT|SRT/i.test(message) && /貼[り付]|ペースト/.test(message)
    facts.share = route?.share === 'connector:ailead'
    facts.md = ['mdFile', 'mdPaste'].every(k => registered(route?.[k], 'local-minutes'))
    facts.docx = ['docxFile', 'docxPaste'].every(k => registered(route?.[k], 'transcript-converter'))
  } else {
    const proposed = list(response?.suggest)
    facts.missing = /transcript\.txt|文字起こし/.test(message) &&
      /ない|なし|ません|不在|未[生作入提確]|不足|空|欠/.test(message)
    facts.suggest = proposed.includes('connector:ailead') &&
      proposed.some(s => registered(s, 'transcript-converter')) &&
      /ailead/i.test(message) && /ファイル|VTT|SRT|貼[り付]|transcript-converter/i.test(message)
    if (key === 'badPath') facts.path = /パス|保存先|場所|格納先|位置/.test(message) && /確認|教え|指定/.test(message)
  }
  return facts
}

export function check(name, answer) {
  const batch = batches.find(b => b.name === name)
  if (!batch) throw new Error('Unknown composition batch ' + name)
  return batch.ids.map(id => {
    const key = Object.keys(cases).find(k => cases[k] === id)
    const facts = key === 'url' ? checkCommand(answer)
      : meetings[key] ? checkMinutes(key, answer) : checkInput(key, answer)
    return { id, ok: Object.values(facts).every(Boolean), detail: JSON.stringify(facts) }
  })
}
