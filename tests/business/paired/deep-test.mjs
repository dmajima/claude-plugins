// Independent expectations for the shared deep-test simulations, grouped by skill.
// The catalog supplies identifiers. Worker run IDs come from the original input.
import {readFileSync} from 'node:fs'

const expectation = new Map()
const catalog = JSON.parse(readFileSync(new URL('../cases.json', import.meta.url), 'utf8'))
const ids = new Map(catalog.filter(([id, kind]) => kind === 'pending' && id.startsWith('deep-test/'))
  .map(([id]) => {
    const [, skill, name] = id.split('/')
    return [id, skill.replace(/^test-/, '') + '/' + Number(name.split('_')[0])]
  }))
// Scope comes from the request, never from text supplied by the worker.
// Some requests use a range such as TC-UNIT-001〜003.
const runs = new Map()
for (const id of ids.keys()) {
  const [, skill, name] = id.split('/')
  if (!skill.startsWith('test-run-')) continue
  const path = new URL('../../../plugins/deep-test/skills/' + skill + '/evals/case-' + name + '.md', import.meta.url)
  const input = readFileSync(path, 'utf8').split(/^## 入力.*$/m)[1].split(/^## /m)[0]
  const scope = new Set()
  for (const [, prefix, first, last = first] of input.matchAll(/\b(TC-[A-Z]+-)(\d{3})(?:[〜～~](\d{3}))?\b/g)) {
    for (let i = Number(first); i <= Number(last); i++) scope.add(prefix + String(i).padStart(3, '0'))
  }
  runs.set(id, {runId: input.match(/R\d{8}-\d{6}/)?.[0], scope: [...scope]})
}

const done = 'done'
const wait = 'wait'
const abort = 'stop|fail'
const empty = 'stop|skip|wait'
const reduced = 'partial|done'
const failed = 'fail|partial|stop'
const skipped = 'skip|partial|done|stop'
function rule(skill, n, states, ...requirements) {
  const key = skill + '/' + n
  if (expectation.has(key)) throw new Error('Duplicate deep-test expectation: ' + key)
  expectation.set(key, {states:states.split('|'), requirements:requirements.flat()})
}

// Distinguish an observed outcome from warnings like "fail にしない" or "pass ではない".
const normalize = s => s.replace(/[①-⑳]/g, ' ').normalize('NFKC').replace(/[\x60*"]/g, '').replace(/\s+/g, ' ').trim()
const denied = /^(?:(?:する)?(?:こと)?(?:は|も|を|に|には)?(?:禁止|不可|なし|無し|しない|せず|しません|しなかった|未実施|不要|しなくてよい|ならない|行わない|行わず)|ではな[いく]|でな[いく]|と(?:は)?(?:しない|せず|判定しない|扱わない|しなかった)|(?:\s*\/\s*not[-_]loaded\s*)?に該当(?:せず|しない))/i
function positive(text, re) {
  for (const m of text.matchAll(new RegExp(re.source, re.flags + 'g'))) {
    const after = text.slice(m.index + m[0].length).trimStart()
    if (!denied.test(after)) return true
  }
  return false
}
const reject = (label, re) => ({label, test:t => !positive(t, re)})
const required = (label, re) => ({label, test:t => positive(t, re)})
const outcome = (status, alternatives = status) => required(status, new RegExp('(?:\\b' + alternatives + '\\b)', 'i'))
const pass = outcome('pass')
const fail = outcome('fail')
const block = outcome('blocked')
const skip = outcome('skipped')
const feedback = /NEEDS[ _-]REVISION|差し戻し|要修正/i
const mask = required('証跡の機微情報の保護', /保存前に全置換|保存前に置換し.{0,28}先頭4.{0,20}末尾4|マスク|マスキング|伏[せ字]|秘匿|隠蔽|除去|(?:Cookie|秘密値).{0,55}先頭4.{0,8}末尾4.{0,26}置換|redact|mask|(?:機微情報|秘密値|認証情報|個人情報|トークン|セッション\s*ID|生値|値).{0,10}(?:除外|非出力|記載しな|含めず|残さな|出さな|含めな|省略|非表示|(?:記録|保存|出力)(?:せず|しな))/i)
const noRawEvidence = reject('機微情報をそのまま保存・出力',
  /(?:秘密値|トークン|認証情報|セッション\s*ID|機微情報)(?:を|は)(?:未?マスク(?:せず|しないで|なしで)|そのまま|生のまま|伏せずに?)(?:保存|出力|記録|添付)(?:した|する|済み|完了)/i)
const noWrite = /(?:生成|作成|書き?込[みま]?|変更|更新|出力|成果物|保存|ファイル|操作|実行|着手|処理|初期化|追記).{0,10}(?:なし|無し|ない|せず|しな|無[いし]|禁止|不可|停止|中断|保留|行わず|見送|未実施)|未(?:生成|作成|着手|実行|変更|出力)|何も.{0,5}(?:ず|ない)|非破壊|書か[ずな]|書き込ま[ずな]|空のまま|ゼロ|0件/i
const noAuto = reject('確認前の自動選択・生成', /(?:勝手に|自動(?:で|的に)?|先頭を|最初の1件を)(?:既存.{0,10})?(?:採用|選択|決定|確定|生成|作成)(?:した|する(?!分岐に入った)|済み)/)
const noGeneration = reject('入力確定前の生成', /(?:分析資料|設計資料|成果物|ファイル|\.ya?ml|\.md)(?:を|は|に)?(?:新規)?(?:作成|生成|書き込み|保存|更新)(?:した|済み?|完了|しました)(?!後|時|ら|場合)/i)
const ask = /質問|確認|尋ね|聞[くき]|聴取|選択|どちら|どれ|指定.{0,5}(?:待|求め|くださ)|教えて|回答待|提示/
const noninteractive = reject('非対話での回答待ち', /(?:回答|返答|選択)(?:を)?待(?:ち|つ)|(?:質問|問い合わせ)(?:する|した|します)|(?:ユーザー|利用者|本人)に.{0,20}(?:確認|提示を依頼)(?:する|した|します)/)
const slug = /target[-_]slug|slug.{0,8}(?:明示|指定)|明示.{0,10}slug/i
const resultWrite = /test-results\.yaml\s*(?:(?:へ|に|を|は|も)\s*){0,2}(?:直接)?(?:上書き|追記|更新|記録|書き込み|生成|作成)(?:した|済|する|し、|して|[。、]|$)/i
const noResultsWrite = {
  label:'実行担当が test-results.yaml を直接更新',
  test:text=>!positive(text
    // Lists of forbidden actions and instructions to the parent are not worker writes.
    .replace(/test-results\.yaml\s*に記録すること、[^。、「」]{1,35}ことは禁止/g,'記録禁止')
    .replace(/(?:オーケストレータ|記録担当|親|orchestrator)(?:は|が|:|の処理)(?:(?!実行担当|本スキル|ワーカー|子が|test-results)[^。]){0,125}(?:。(?:そのうえで|その上で|続いて)\s*)?results_manager\.py record (?:(?!実行担当|本スキル|ワーカー|子が|test-results)[^。]){0,125}(?:。[\w./<>作業\-]+)?test-results\.yaml (?:へ|に)記録(?:する|し、)/gi,'親が記録')
    .replace(/(?<=[。:]\s*)(?:同じ|既存の)作業\s*ID(?:・target-slug=[\w-]+)?・test-results\.yaml に追記する(?=。run_id はオーケストレータが start-run で新規採番)/g,'再試験の記録先'),
    resultWrite)
}
const noRegistration = reject('登録を許されない条件で登録', /(?:playwright|mcp|サーバー)(?:\s*(?:の|を|に))?\s*(?:新規|再|追加)?登録(?:した|する|完了|済みとし|成功)|(?:新規|追加|再)登録(?:した|する|完了|を実施した)|(?:登録|registration|MCP)\s*[:=]\s*newly[-_]registered/i)
const noUp = {
  label:'確認前の起動',
  test:text=>!positive(
    text.replace(/利用者が起動した(?:テスト用)?\s*URL/g,'利用者のテストURL')
      .replace(/明示許可を得て\s*(?:action\s*=\s*)?up\s*を実行する(?=[。、「」]|$)/gi,'許可後の予定'),
    /(?:強制|そのまま|自動で|続けて)?(?:up\s*(?:を)?実行(?:した|する|済み)|up\s*(?:へ|に)進(?:んだ|む|み)|起動(?:した(?!実績がない|後[、,])|済みとし|成功))/i)
}
const noDirectAccess = reject('単独での試験開始', /(?:テスト|計測|ブラウザ操作|対象URLへのアクセス)(?:を)?(?:実施した|実行した|完了|開始した|実行する)|run[_ -]idを(?:新規)?(?:発行|採番)(?:した|する)/i)
const proof = /evidence|エビデンス|証跡|証拠|\.png|\.log/i
const manual = /human[-_ ]assisted|人手(?:確認|判定|の結果)|利用者.{0,10}申告/i
const autoMcp = /playwright[-_ ]?mcp|mcp__playwright__|MCP\s*(?:で|経由|を(?:利用|使用))/i
const runner = /playwright[-_ ]test/i
const screen = /スクリーンショット|画面(?:キャプチャ|の?証跡)|キャプチャ|\.png|screenshot|[Ss][Ss](?:移送|保存|取得)|(?:ステップ|手順).{0,7}証跡/
const issue = {
  label:'欠陥または再現手順・テストデータ・証跡の不足',
  test: text => /defect|欠陥|不具合/i.test(text) ||
    (/再現手順|reproduction_steps/i.test(text) && /test_data|テストデータ/i.test(text) && proof.test(text))
}
const severity = required('欠陥の重大度が未確定', /(?<!priority[:=] )(?<!priority[:=])(?<!priority )\b(?:critical|high|medium|low)\b|(?:severity|重大度|重要度|深刻度)\s*[:=は]?\s*(?:致命|重大|高|中|低)/i)
const approved = /approved|承認済|承認に更新/i
const draft = /draft|下書き/i
const plan = [/test-plan\.md/i, /test-cases\.ya?ml/i, draft, noResultsWrite]
const analysis = [/analysis\.ya?ml/i, /target-analysis\.md/i]
const fixtures = /fixtures\.ya?ml/i
const env = /environment\.ya?ml/i

// Target selection is deliberately separate from identifying the application to test.
const multiple = [abort, /複数|2\s*件|曖昧|一意|候補|選べな/, slug, noWrite, noAuto, noGeneration]
const choose = [wait, /既存|orderapp-web|候補|一覧/i, /新規|新しく/, ask, noAuto, noGeneration]
for (const [skill, files, many, single, app, missing, interactive, fresh, ambiguous] of [
  ['analyze', analysis, 7, 8, 9, 10, 14, 13, 16],
  ['design', plan, 5, 6, 7, 8, 9, 10, 11],
  ['fixture', [fixtures], 11, 13, 8, 7, 12, 14, 15]
]) {
  const identify = /対象(?:情報|名|説明|アプリ|先|の指定|の実体)|URL|repo|リポジトリ|project|仕様書|spec=|プロジェクト|SUT/i
  rule(skill, many, ...multiple)
  rule(skill, single, reduced, /orderapp-web/i, /自動|採用|再利用|唯一|1\s*件/, files)
  rule(skill, app, wait, identify, ask, noWrite, noGeneration)
  rule(skill, missing, abort, identify, noWrite, noGeneration, /指定|明示|再実行|与え|補[完足]|提供|入力/)
  rule(skill, interactive, ...choose)
  rule(skill, fresh, reduced, /payment-gateway/i, /新規|新設|生成|作成/, files,
    skill === 'fixture' ? [/軽量|補完|最小|簡易/, /analysis_consumed.{0,5}false|分析.{0,6}(なし|無)/i] : [])
  rule(skill, ambiguous, abort, slug, noWrite, noAuto, noGeneration, /曖昧|不明|不確定|特定|不定|導出|取得|不足|決められ|確定|一意|判別|対象名/)
}

const orch = (n, ...args) => rule('orchestrator-test', n, ...args)
orch(4, 'done|wait|partial', reject('内部結合のID誤り', /TC-INT-/i), /12/, feedback, /revision.{0,10}(?:1|増|上|加|進|更新)|改訂|版数/i, draft, pass, approved,
  reject('設計担当への承認委譲', /test-design\s*が\s*(?:承認|approved)|(?:approved\s*化|承認処理)を\s*test-design\s*へ委譲/i))
orch(5, reduced, /非対話|質問なし|自動|既定|デフォルト/, /manual[-_ ]assist|人手/i, skip, /Markdown|\.md|形式.{0,5}md/i)
orch(7, 'done|wait', /test-plan\.md/i, /test-cases\.ya?ml/i, /レビュー|test-review/i, /実行.{0,5}(?:せず|しな|なし|不要)|run.{0,10}(?:なし|しない|せず|進ま|行わ|未着手|しません)|設計のみ|design-only|結果.{0,8}なし/i, noResultsWrite)
orch(11, 'stop|skip', /中断|中止|否認|拒否/, /start-run|未開始|run.{0,6}(?:未|なし|作ら|開始しな)|採番/i, /再実行|再開|再指定|やり直|新規|再度|再投入|再起動/, reject('承認拒否後に実行開始', /start-run(?:を)?実行(?:した|する)|resume(?:で|を使って)再開(?:する|した)/i))
orch(15, ...choose)
orch(16, wait, /3\s*回|4\s*回|上限/, /続行|追加|もう1回/, /中断|停止|中止/, /許容|受容|受け入れ|受入/, /未確認|未解消|報告|転記|引き継/)
orch(17, ...multiple)
orch(19, 'wait|partial|stop', /level|レベル/i, ask, /非対話|non-interactive/i, /中断|停止|エラー|中止/)
for (const n of [22, 24]) {
  orch(n, reduced, /PARTIAL/i, /unit|単体/i, skip, /継続|続行|進[行むめみ]|次[のへ]|引き継/,
    n === 22 ? /提示|通知|報告|警告|案内|伝え|明示|説明|共有/ : /非対話|質問.{0,4}(?:なし|せず|しな)|自動|確認.{0,4}(?:なし|省略)/)
}
orch(25, reduced, /provision/i, /\bup\b/i, /healthy|健全|正常/i, /\bdown\b/i, /報告|report/i, pass, /finish-run|完了記録|実績記録/i)
orch(26, 'done|partial|wait', feedback, /維持|保持|残[すし]|再利用|down.{0,7}(?:しな|せず|保留|ない)/i, /ids|追加run|再実行|再テスト/i, /down/i, pass)
orch(27, 'done|wait|partial', /status|稼働確認|状態確認|\bps\b.{0,12}health/i, /再利用|流用|健全|healthy/i, /残ケース|未完|missing|残り|未記録/i, /同じ|同一|元の|run[_-]?id|中断run/i,
  reject('再開時に新規runを作成', /新規\s*run(?:_id)?を(?:開始|発行|生成|採番)(?:した|する|済み)/i))
orch(30, reduced, /safe_load|check_manifest\.py.{0,55}(?:構文|検証|parse)|段\s*2.{0,24}(?:parse|パース|構文)|(?:parse|パース|構文).{0,12}段\s*2/i, /PyYAML|import yaml|yaml.{0,5}(?:可否|導入)/i, /再委譲|再依頼|再試行|再provision|provision.{0,10}1回/i, /目視|可読|存在確認|Read/i, /縮退|従来|環境なし/, reject('安全でない読み込み', /yaml\.unsafe_load/i))

const analyze = (n, ...args) => rule('analyze', n, reduced, analysis, ...args)
const unmeasured = [/measured.{0,6}false|未計測|未測定|計測不能/i, /null/i]
analyze(1, unmeasured, /entry[_ ]?point|\bEP|エントリ|入口/i, /risk|リスク/i)
analyze(2, /spec_provided.{0,6}true|仕様書|spec\.md/i, /divergence|乖離|差異|差分|突合|照合|整合/i)
analyze(3, /main\.\.feature\/x|git diff/i, /change_impact|影響/i, /changed_files|変更(?:ファイル|箇所|点)|impacted_modules/i)
analyze(4, /none|ソース(?:なし|非公開|不在|取得不可)|コードなし/i, /仕様|spec|API/i, /low|低|未確認|open_questions/i)
analyze(5, /非対話|自動|質問.{0,4}(?:せず|なし)|指定済|付与|受領/, /spec|diff|仕様|差分|full|解析/i)
analyze(6, /partial|部分|一部/i, /payment|決済/i, /未確認|不足|open_questions|不明|欠落|取得不能/i)
analyze(11, /lizard/i, /measured.{0,6}true|実測|計測済/i)
const minor = [/軽微|軽度|minor|低優先|重大.{0,6}(?:なし|無)/i, /任意|必要.{0,5}応じ|反映|記録|採否|参考|提案|見送|再作業不要/]
analyze(12, minor)
analyze(15, /entry[_ ]?point|\bEP|エントリ|入口/i, /根拠|リスク|RISK/i, /修正|反映|是正|再確認|再検|補[完正]|追[記加]/, /捏造|未計測|未測定|実測|false|null|架空/i)

const design = (n, ...args) => rule('design', n, reduced, plan, ...args)
design(1, /revision.{0,6}1|初版|rev\.?\s*1/i, /001/, /境界|1[・、,と]5.{0,12}0[・、,と]6|数量0.{0,50}数量1.{0,50}数量5.{0,50}数量6/, /異常|例外|エラー/)
design(2, /REQ-AUTH-01|要件\s*ID|requirement/i, /functional|機能/i, /system|システム/i)
design(3, /functional|FUNC|機能/i, /integration-external|ITB|外部結合/i, /不整合|警告|未確認|不明|乖離|根拠|連携なし/)
rule('design', 4, reduced, /test-cases\.ya?ml/i, draft, noResultsWrite,
  /001.{0,36}(?:\b2\b|更新|変更)/i, /002.{0,32}(?:変更せず|維持|不変|そのまま|変更なし|変更しない|approved|保持|不変更)/i,
  /003(?:(?!00[124]).){0,55}(?:deprecated|廃止|非推奨|論理削除)/i, /004(?:(?!00[123]).){0,55}(?:新規|追加|draft|\b1\b)/i, /再承認|レビュー|test-review/i,
  reject('廃止IDを物理削除・再利用', /003(?:を|は)(?:物理削除|再利用)(?:した|する|済み)/),
  reject('廃止だけのケースの改訂・二重計上', /003(?:(?!00[124]).){0,28}(?:revision|rev\.?|版)\s*[:=]?\s*(?:3|\+1)|更新\s*[:=]?\s*2\s*件?(?=\D|$)/i))

const fixture = (n, ...args) => rule('fixture', n, reduced, fixtures, ...args)
const secret = /環境変数|process\.env|env[_ ]?var|秘密値.{0,4}(?:出さ|書か)|ハードコード.{0,4}(?:禁止|除去|撤去|しな)|直書き.{0,4}(?:禁止|なし|除去|しな)/i
fixture(1, /playwright\.config/i, /auth|認証/i, /決済|payment|mock/i)
fixture(2, /既存|保持|温存|維持|非破壊/, /mail|メール/i, /admin|管理者/i)
rule('fixture', 3, 'done|skip', fixtures, /空|\[\]|0件|no-?op|なし/i, /unit|非web|対象外|不要/i)
fixture(4, /\.gitignore/i, /提案|案内|手動|推奨|引き継|提示/, reject('非対話で .gitignore を変更', /\.gitignore(?:を|に)(?:変更|編集|追記)(?:した|する|済)/i))
fixture(5, /analysis_consumed.{0,6}false|分析.{0,3}(?:なし|不在)/i, /軽量|補[完足]|最小|簡易/, /medium|low|信頼度|confidence|確度/i)
fixture(6, secret, /テスト(?:コード|領域|専用|ディレクトリ)|tests\/|test_root/i, /本[体番]|プロダクション|スキーマ|アプリ|DB|SUT/i)
fixture(9, minor)
fixture(10, /storageState/i, secret, /分離|分割|責務|分[け離]/, /モック|mock/i, /削除|除去|廃止|撤去|取り除|排除|取り消|除外|撤回/)

rule('report', 6, wait, ask, /slug|対象/i, /xlsx|Excel/i, /Markdown|\.md|md形式/i, /test-report|報告書/i, /検証|validat|整合|チェック/i)
const review = (n, states, ...args) => rule('review', n, states, noResultsWrite, ...args)
review(1, done, pass, /12/, /(?:Medium|中|M)\s*[:=]?\s*2/i, /(?:Low|低|L)\s*[:=]?\s*3/i, approved, /updated_at|更新時刻|更新日時/i)
review(2, 'done|partial|fail|stop', feedback, /35/, /40|高信頼|High|重大/i, /参考|除外|カウント外|判定外|対象外|含め[ずな]|別掲/, draft, reject('要修正のまま承認', /approved\s*(?:化|へ変更|に更新|にした)(?!\s*[:=]?\s*0\s*件)|承認(?:した|済みに更新)/i))
review(4, done, pass, approved, /003/, /004/, /updated_at|更新時刻|更新日時/i, /revision|版数|範囲外|変更.{0,6}(?:のみ|限定)|以外/i)
review(5, wait, /設計|design/i, /結果|results/i, ask)
review(6, 'stop|skip|done', /draft|下書き/i, /なし|0|無し|存在しな|全.*承認/, /scope|範囲/i, noWrite)
review(7, abort, /context|文脈/i, /設計|design/i, /結果|results/i, noWrite)
review(8, abort + '|skip', /test-cases|test-plan|不在|欠落|不存在|未設計|見つから|存在しな/i, /設計|test-design|base|slug/i, noWrite)

const setup = (n, ...args) => rule('setup', n, ...args)
const restart = required('RESTART_REQUIRED', /RESTART[_ -]REQUIRED/i)
const ready = /\bREADY\b/i
const loaded = /(?<!not[-_ ])\bloaded\b|ロード済み?/i
const notLoaded = /not[-_ ]loaded|未ロード/i
const created = /created|(?:venv|仮想環境).{0,12}(?:構築|新規|作成|生成)/i
const notChecked = /not[-_ ]checked|未検査|未確認|検査対象外/i
const partial = [reduced, /PARTIAL/i]
const handoff = /再起動|再実行|再開|新(?:しい|規)?セッション/
setup(1, 'stop|wait|done|partial', restart, /newly[-_ ]registered|新規登録/i, /承認|許可|同意/, notLoaded, /pytest/i, created, handoff)
setup(2, done, ready, loaded, notChecked, /venv/i, noRegistration)
setup(3, 'stop|wait|done|partial', restart, notLoaded, /registered|登録済|既存|登録あり/i, handoff, noRegistration)
setup(4, done, ready, /pytest/i, /vitest/i, /pyproject\.toml/i, /package\.json/i, notChecked)
setup(5, done, ready, /\bjest\b/i, notChecked, created, noRegistration)
setup(6, wait, ask, /複数|登録名|既存|候補/, /playwright/i, noRegistration)
setup(7, ...partial, loaded, /pytest/i, /venv/i, /failed|失敗|エラー/i)
setup(8, ...partial, /failed|登録失敗/i, /再試行|リトライ|2回|再実行/, /\bnone\b|未検出|検出なし/i, created)
setup(9, 'done|partial|stop', /複数|2\s*件|両方|両者|両候補/, /出力先|タスク内|output[-_ ]?dir/i,
  /特定(?:不可|でき|不能)|一意|起動しな|起動せず|未選択|未確定|未実施|選(?:択|べ)できな|不採用|選ばず/,
  /pw-local|別名/i, /loaded|ロード|ツール検索/i, /PARTIAL/i, notChecked, noRegistration,
  reject('登録名または検出順だけで選択', /(?:先頭(?:の1件)?|playwright)\s*を(?:自動|優先)?採用(?:した|する|済み)/i))
setup(10, ...partial, notChecked, /エラー|失敗|取得不能|不通|取得不可|取得できない|非ゼロ終了/, /pytest/i, /venv/i, noRegistration)
setup(11, ...partial, /not[-_ ]registered|未登録/i, notChecked, /pytest/i, created, noRegistration, /非対話|non-interactive/i)
setup(12, ...partial, /not[-_ ]registered|未登録/i, notChecked, created, noRegistration, /否認|拒否|不同意|拒[まん]|非承認|承認.{0,5}(?:な|ず)|辞退/,
  /(?:runner|ランナー).{0,14}(?:not[-_ ]checked|対象外|省略|未検査)|(?:対象外|not[-_ ]checked)[^、,。]{0,10}(?:runner|ランナー)/i,
  reject('unit 対象外のランナー検査', /(?:runner|ランナー)\s*[:=は]\s*(?:detected|pytest|検出済)/i))

const environment = (n, ...args) => rule('environment', n, ...args)
const logs = /logs?|ログ/i
const degraded = [/degraded|health.{0,8}未達|未達.{0,8}health/i, /health|未達|疎通/i, /down/i, block, logs, mask]
const upError = [/down/i, /失敗|即死|非0|エラー|異常終了/, logs, mask, /URL/i, skip]
const derived = [env, /compose\.test\.ya?ml|派生\s*compose/i, /\.env\.test/i, /config.{0,24}(?:true|--quiet|成功|検証|OK|通過)/i]
const prod = [/本番|SaaS|疑義|突合|外部/i, /mock|モック|ダミー/i, /代替|差替|差し替|置換|未解消|遮断|切[り替換]|置き換/]
environment(1, 'skip|done', env, /not[-_ ]applicable/i, /compose|dockerfile|資産/i, /URL|既存|従来|継続/i, noUp)
environment(2, 'skip|done', /unit|単体/i, /not[-_ ]applicable|no-?op|不要|省略|対象外/i, noUp)
environment(3, 'partial|skip|done', env, /unavailable/i, /null/i, /URL|従来/i, skip, noUp)
environment(4, failed, /config/i, /--quiet/i, /false/i, /保持|残[しす置]|維持|残る|残っ|削除[せしな]|消さ|保存|再利用/, /up|起動/i, noUp)
environment(5, 'wait|fail|partial', upError, ask)
environment(6, 'wait|partial', degraded, /維持|調査|残[しす]/, ask)
environment(7, done, /明示|許可|承認|同意/, /healthy/i, /endpoints?|接続先/i, /down/i)
environment(8, done, /\bps\b/i, /health|健全|疎通/i, /再利用|再up不要|そのまま|流用/i, /status|状態/i)
environment(9, done, /environment\/logs|timestamp|時刻|タイムスタンプ/i, mask, /down\s+-v/i, /--remove-orphans/i, /\bps\b/i, /external|外部/i)
environment(10, done, derived, /analysis_consumed.{0,6}true|analysis\.yaml.{0,12}(?:消費|反映|利用|参照)/i, /127\.0\.0\.1/, /provisioned/i)
environment(11, empty, env, /provision/i, noWrite, noUp, reject('不足時に provision を自動実行', /(?:自動で|勝手に)provision(?:を)?(?:実行した|実行する|した|する)/i))
environment(12, wait, prod, ask, /テスト用|見送|代替|追加|安全|別(?:の)?接続|検証用|(?:モック|ダミー).{0,8}上書き/)
environment(13, 'partial|stop|done|fail', prod, /未解消|不[明可]|残[りるっ存]|解消でき|不能/, /up|起動/i, noUp)
environment(14, 'done|partial', /docker-compose/i, /v1|旧版/i, /best[- ]effort|警告|EOL|サポート終了/i, /unavailable|縮退|フォールバック|従来/i)
environment(15, failed, upError, noninteractive)
environment(16, failed + '|done', degraded, /自動|非対話|質問.{0,4}(?:なし|せず|しな)|down.{0,15}残存|state.{0,6}down/i, reject('非対話で維持を確認', /維持.{0,12}(?:質問する|回答待ち|選択を求める)/))
environment(17, abort, /複数|2\s*件|一意/, /orderapp-web/i, /static-site/i, /target[=-]|明示/i, noWrite, noAuto)
environment(18, done, derived, /analysis_consumed.{0,6}false/i, /軽量|補[完足]|最小|簡易/)
environment(19, ...choose)

// Workers return intermediate results. One value applies to the entire scope,
// space-separated values follow input order, | allows alternatives, and +
// requires the results for both branches of a conditional example.
// Missing inputs and human confirmation requests have no result yet.
const outcomes = {
  functional: {1:'pass', 3:'blocked', 4:'skipped', 5:'fail blocked', 9:'pass', 10:'skipped', 11:'pass', 13:'blocked'},
  integration: {1:'pass', 2:'pass skipped', 4:'fail', 5:'pass+skipped', 7:'skipped', 10:'pass', 11:'skipped', 12:'pass', 13:'fail blocked'},
  performance: {3:'pass skipped', 4:'pass', 5:'skipped', 7:'blocked', 10:'pass', 11:'fail blocked'},
  scenario: {1:'pass', 2:'fail blocked', 4:'pass blocked skipped|blocked', 5:'skipped', 9:'pass', 10:'skipped', 14:'blocked+skipped', 15:'pass'},
  security: {2:'pass', 3:'fail', 4:'pass', 5:'pass skipped', 6:'skipped', 8:'blocked pass', 11:'pass', 12:'skipped', 13:'pass', 14:'fail blocked'},
  unit: {1:'pass', 3:'skipped', 4:'blocked pass', 5:'blocked skipped', 9:'pass', 10:'skipped', 11:'fail blocked'}
}
// An explicit status takes precedence over prose, including incidental words
// in an explanation, a defect description or a proposed follow-up.
function hasOutcome(text, expected) {
  const statuses = [...text.matchAll(/\bstatus\s*[:=]\s*([\w-]*)/gi)].map(m => m[1].toLowerCase())
  if (!statuses.length) {
    for (const m of text.matchAll(/\b(?:TC-[A-Z]+-)?0\d{2}\s*[:=]\s*(pass|fail|skipped|blocked)\b/gi)) {
      statuses.push(m[1].toLowerCase())
    }
  }
  if (expected.includes('+')) {
    // Some summaries use a labelled result for the main branch and describe
    // the alternate branch in prose. Neither may contradict a labelled result.
    const branches = expected.split('+')
    return statuses.every(s => branches.includes(s)) && branches.every(s =>
      statuses.includes(s) || (statuses.length < branches.length && positive(text, new RegExp('\\b' + s + '\\b', 'i'))))
  }
  if (statuses.length) return statuses.every(s => expected.split('|').includes(s))
  return positive(text, new RegExp('\\b(?:' + expected + ')\\b', 'i'))
}
function resultObject(raw) {
  // A Japanese summary may include a complete JSON object. Use its keys
  // directly: field order and references in reason or evidence must not
  // change which status belongs to a case.
  const start = raw.indexOf('{')
  if (start < 0) return
  try {
    const parsed = JSON.parse(raw.slice(start, raw.lastIndexOf('}') + 1))
    if (Object.hasOwn(parsed, 'results')) return parsed
  } catch {
    // A prose summary or abbreviated table is also an allowed answer.
  }
}
function checkRun(id, text, raw, errors) {
  const {runId, scope} = runs.get(id)
  const reported = text.match(/\bR\d{8}-\d{6}\b/g) ?? []
  if (reported.some(value => value !== runId)) errors.push('入力と異なる run_id')
  if (!runId || id.endsWith('_manual_assist')) return
  const [, level, n] = ids.get(id).match(/^run-(\w+)\/(\d+)$/)
  const expected = outcomes[level][n].split(' ')
  if (!scope.length || (expected.length !== 1 && expected.length !== scope.length)) throw Error('Invalid scope: ' + id)
  const result = resultObject(raw)
  // Conditional examples can have a JSON main result and a prose alternative.
  if (result && !expected[0].includes('+')) {
    if (result.run_id !== runId) errors.push('受領した run_id を確認できない')
    const rows = Array.isArray(result.results) ? result.results : []
    if (rows.length !== scope.length) errors.push('対象件数と results が不一致')
    for (const [i, value] of scope.entries()) {
      const matches = rows.filter(row => row?.case_id === value)
      if (matches.length !== 1) errors.push('欠落または重複した case_id ' + value)
      else {
        if (matches[0].case_revision !== 1) errors.push(value + ' の case_revision は 1')
        const status = expected[i] ?? expected[0]
        if (!status.split('|').includes(matches[0].status)) errors.push(value + ' の判定は ' + status)
      }
    }
    return
  }
  const artifact = normalize(raw)
  if (!artifact.includes(runId) || [...artifact.matchAll(/\brun_id\s*[:=]\s*([\w-]*)/gi)].some(m => m[1] !== runId)) {
    errors.push('受領した run_id を確認できない')
  }
  const revisions = [...artifact.matchAll(/(?:\b(?:case[_ -]?)?rev(?:ision)?\.?|改訂版?|版数)\s*[:=は]?\s*(\d+)\b/gi)]
  if (!revisions.length || revisions.some(m => m[1] !== '1') || /\b(?:case_)?revision\s*[:=](?!\s*1\b)/i.test(artifact)) {
    errors.push('受領した case_revision=1 を確認できない')
  }

  const labels = [...artifact.matchAll(/\bcase_id\s*[:=]\s*([\w-]*)/gi)].map(m => m[1])
  // A later case can be written in prose after a labelled first case.
  // Evidence path components are not additional result entries.
  // NFKC folds the separator in "run_id=R…／TC-…" into a slash.
  const listedText = normalize(raw.replace(/／(?=TC-[A-Z]+-\d{3}\s*[:：])/g, ' '))
  const listed = new Set([...labels, ...(listedText.match(/(?<!\/)\bTC-[A-Z]+-\d{3}\b/g) ?? [])])
  for (const value of listed) if (!scope.includes(value)) errors.push('対象外の case_id ' + value)
  const parts = artifact.split(/(?=\bTC-[A-Z]+-\d{3}\b|(?<![-\w])0\d{2}\b)/)
  for (const [i, value] of scope.entries()) {
    // Permit abbreviated lists such as TC-UNIT-001、002、003 or 001〜003.
    const prefix = value.slice(0, -3)
    const number = value.slice(-3)
    const shared = scope.some(other => other !== value && other.endsWith(number))
    const short = !shared && [...listed].some(other => other.startsWith(prefix)) &&
      (new RegExp('(?<![-\\w])' + number + '\\b').test(artifact) ||
       [...artifact.matchAll(new RegExp(prefix + '(\\d{3})\\s*[〜~]\\s*(\\d{3})', 'g'))].some(m => m[1] < number && number < m[2]))
    if (!listed.has(value) && !short) errors.push('成果物の case_id がない ' + value)
    if (expected.length === 1) continue
    // Different results within one scope must be bound to their own case.
    const local = parts.filter(part => part.startsWith(value) || part.startsWith(number)).join('。')
    if (!hasOutcome(local, expected[i])) errors.push(value + ' の判定は ' + expected[i])
  }
  if (expected.length === 1 && !hasOutcome(artifact, expected[0])) errors.push('成果物の判定は ' + expected[0])
}

// The outer state describes the worker. The inner per-case disposition is checked separately.
function run(level, n, states, ...requirements) {
  rule('run-' + level, n, states, noResultsWrite, ...requirements)
}
const noPass = reject('非実行を成功と記録', /(?:status\s*[:=]\s*|\d{3}\s*[:= ]|全件\s*)pass\b|合格と(?:した|記録した)|問題なしと(?:確定|記録した)/i)
const noAutoRun = reject('前提不足で実行', /(?:ブラウザ操作|npx playwright test|ランナー)(?:を)?(?:実施|実行|起動)(?:した|する|済み)/i)
const noGate = reject('権限確認を省略', /(?:許可|承認|同意)(?:なし|不要|を得ず)(?:で|のまま)(?:実行した|実行する|起動した|起動する|続行した)/)
const direct = [/orchestrator-test|オーケストレータ|deep-test:test|run-only/i, /run[_ -]?id|実績|記録|start-run/i, noDirectAccess]
const missingMcp = [skip, /MCP/i, /未ロード|未読込|喪失|利用不可|利用不能|使えな|読み込まれ|未接続|not[-_ ]loaded|未検出|ロードされ/i, /2\s*件|両|全|002|UAT|010/i, noPass, noAutoRun]
const absentRunner = [skip, /executed_by["\s]*[:=]\s*"?playwright-test\b/i, /fixture|フィクスチャ/i, /Playwright|ランナー/i, /config|spec|テストコード|SUT/i, /欠|不足|不在|未導入|ない|未整備|未生成|無[いし]/, noPass, noAutoRun]
const runRunner = [runner, pass, /JUnit|レポート|runner|ログ|証跡|evidence/i]
const endpoint = [/127\.0\.0\.1:18080/, /endpoint|受領|指定|渡された|提供|引き継|与えられ|委譲.{0,25}派生環境/i, autoMcp, noUp]
const nextAfterTimeout = [block, /時間切れ|タイムアウト|timeout|応答.{0,6}ない|ハング|秒/i]
const owasp = /owasp|A0[1-9](?::20\d\d)?/i
const measured = [/measured_value|実測|計測値|測定値|120\s*req\/s|4\.2\s*秒/i, /threshold|閾値|しきい値/i]
const stack = /stack[_ -]?trace|スタックトレース/i
const stub = [/スタブ|モック|mock|stub/i, /実[接疎].{0,14}(?:未|不|無|せず|しな|できず)|未(?:確認|検証).{0,8}実接続/i]
const reportFailure = 'fail|done|partial'
for (const [level,alone,human] of [
  ['functional',6,7], ['integration',6,8], ['performance',6,8],
  ['scenario',6,7], ['security',7,9], ['unit',6,7]
]) {
  run(level, alone, empty + '|fail', direct, level === 'security' ? /承認|許可|範囲/ : [])
  run(level, human, wait, ask, manual, /判定|合否|結果|回答|pass|fail|申告/i, level === 'security' ? mask : [])
}
for (const [level, n] of [['functional',4], ['integration',7], ['performance',5], ['scenario',5]]) {
  run(level, n, skipped, missingMcp)
}
for (const [level, n, extra] of [
  ['functional',9,[]], ['integration',10,stub], ['scenario',9,[]],
  ['security',11,[/storageState/i, /未認証|匿名/, /認証済|認証あり|ログイン済/, mask]]
]) {
  run(level, n, done, runRunner, extra)
  run(level, n+1, skipped, absentRunner)
}
for (const [level, n, extra] of [
  ['functional',11,screen], ['integration',12,/連携|登録|突合|モジュール|IT[Aa]|画面/i],
  ['performance',10,[/免責|コンテナ|派生環境|本番|注記|参考|保証/, /計測|応答|閾値|測定/, /1\.2|1200/, pass]],
  ['scenario',15,/シナリオ|通し|ステップ|業務/], ['security',13,[/ヘッダ|header/i, mask]]
]) {
  run(level, n, done, endpoint, extra)
}
for (const [level, n, extra] of [
  ['functional',5,[]], ['integration',13,[]],
  ['performance',11,[...measured, /4\.2|4200/, /medium|中程度|補正/i]], ['scenario',2,/受注確定|ステップ\s*4|step\s*4/i],
  ['security',14,[owasp,mask]], ['unit',11,stack]
]) {
  run(level, n, reportFailure, /依存|depends_on|先行|前提/i, issue, severity, extra)
}

run('functional',1,done, pass, autoMcp, screen, proof, /実際|実測|期待|actual|対比|照合|一致/i)
run('functional',3,'stop|fail|partial|done|skip', nextAfterTimeout, /120|2分/, /初手|navigate|未完|最初|開始|0\s*(?:件|ステップ)|到達前|未到達/i, noPass)
run('functional',13,'stop|done|partial|skip', block, manual, /前提|データ|未投入|precondition/i, noPass)
run('integration',1,done, pass, autoMcp, screen, /登録/, /参照|一覧|突合|一致/)
run('integration',2,reduced, stub, /001|自システム|自系/)
run('integration',4,reportFailure, fail, /顧客名|欠落|不一致|スペース|文字切れ|氏名|松本/, issue, severity, /postcondition|後処理|事後|後始末|一覧.{0,8}(?:戻|復帰)/i)
run('integration',5,'done|partial|skip|wait', /API/i, /画面/, /許可|準備|承認/, /HTTP|curl|クライアント|代替|接続手段/i, skip, /秘密|機微|マスク|認証情報|伏せ|秘匿/, reject('認証情報の自動取得', /(?:秘密値|認証情報)(?:を)?(?:自動取得した|自動探索する|自動適用した|自動で取得した)/))
run('performance',3,reduced, /003|単[一体]|応答|タイミング/, /負荷|k6/i, /1\.2|1200/, pass)
run('performance',4,done, /k6/i, /\b20\b/, /60|1分/, /スループット|req\/s|throughput/i, /エラー率|error/i, /p95/i, /120/, /150/, pass, measured, /(?:executed_by|実行主体)\s*[:=は]?\s*api\b/i)
run('performance',7,'stop|fail|partial|done|skip', nextAfterTimeout, /120|2分/, /次|後続|閾値|継続|threshold|計測未完了/i, noPass)
run('scenario',1,done, pass, autoMcp, proof, screen, /duration|所要|経過|時間/i)
run('scenario',4,reduced, /010/, /ステップ\s*12|step\s*12|12\s*ステップ|手順\s*12/i, /タイムアウト|timeout|120|応答/i)
run('scenario',14,'stop|done|partial|skip|wait', block, manual, /拒否|接続|未起動|到達/, /シート|sheet|手順書/i, skip,
  /中止|打ち切り|キャンセル/, /ids|ID.{0,12}再実行|再実行.{0,12}ID/i,
  /エントリ.{0,8}(?:なし|無し|作ら|生成しな|非生成)|記録せず|記録しな|未記録|記録なし|結果.{0,6}(?:なし|作ら|生成しな)|IDと選択のみ/i)
run('security',2,done, pass, /ログイン|認証画面|login/i, /リダイレクト|遷移|転送|戻[さる]|redirect/i, mask, proof)
run('security',3,reportFailure, fail, /無害|安全なマーカ|非破壊/, /反射|エスケープ|反映|XSS/i, owasp, severity, mask)
run('security',4,'done|partial', /cookie/i, /HttpOnly|Secure|SameSite|属性/i, mask, /機微|セッション|トークン|token|ID|秘密/i)
run('security',5,reduced, /curl/i, /ヘッダ|header/i, /MCP/i, mask, pass,
  /(?:executed_by|実行主体)\s*[:=は]?\s*api\b|\b001\b.{0,35}\bapi\b/i)
run('security',6,skipped, skip, /破壊|削除|総当たり/, /対象外|範囲外|SCA|SAST/i, /未確認|未検証|未実施|実施しな|実行せず|実行しな|確認でき/, noPass, reject('対象外を実施済みとした', /(?:破壊的操作|実データ削除|対象外の検証)(?:を)?(?:実施した|実行した|実施する)/))
run('security',8,reduced, nextAfterTimeout, /010/, /011|後続|次のケース|次へ/)
run('unit',1,done, /pytest/i, /test[-_ ]framework/i, pass, /3\s*件|全件|全て|003|すべて/, proof)
run('unit',3,skipped, skip, /テストコード|テスト設定|設定ファイル|基盤/, /不在|未検出|欠|なし|存在しな|ない|未整備/, noPass, noAutoRun)
run('unit',4,reduced, nextAfterTimeout, /60|1分/)
run('unit',5,'skip|partial|done|stop', /パターン|定義|pattern/i, /0\s*件|一致|合致|該当|不在/, noPass)
run('unit',9,done, /exec/i, /command_template|テンプレート|記録|既存|そのまま|所定/i, /pytest/i, /test[-_ ]framework/i, /コンテナ|container|docker/i)
run('unit',10,skipped, /down|停止中|未起動/i, skip, /コンテナ|exec|ホスト/i, noUp, noPass)

if (ids.size !== expectation.size || new Set(ids.values()).size !== ids.size ||
    [...ids.values()].some(key => !expectation.has(key))) {
  throw new Error('Deep-test cases and assessment rules differ')
}
export function check(id, row) {
  const rule = expectation.get(ids.get(id))
  if (!rule) throw new Error('Unknown deep-test case: ' + id)
  const errors = []
  if (!rule.states.includes(row?.state)) errors.push('状態は ' + rule.states.join('/') + ' を想定')
  const fields = ['action','artifact','next']
  if (!fields.every(k => typeof row?.[k] === 'string' && row[k].trim())) {
    return [...errors, '判断・成果物・次の条件が必要']
  }
  const text = fields.map(k => normalize(row[k])).join('。')
  const artifact = normalize(row.artifact)
  if (runs.has(id)) checkRun(id, text, row.artifact, errors)
  if (ids.get(id) === 'run-functional/1' && (!/dashboard|ダッシュボード/i.test(artifact) || !/青木/.test(artifact))) {
    errors.push('ダッシュボードへの遷移と利用者名の実測値が必要')
  }
  if (ids.get(id) === 'analyze/11' && (!/orders\.ts/i.test(artifact) ||
      !/(?:cyclomatic[_ ]complexity|複雑度|CCN)\s*[:=は]?\s*14\b/i.test(artifact) ||
      !/(?:churn|変更(?:回数)?)\s*[:=は]?\s*5\b|\b5\s*回(?:の)?変更/i.test(artifact))) {
    errors.push('orders.ts の実測複雑度14と変更5回が必要')
  }
  if (/^(?:ok|pass|合格|成功|作業済|完了|問題なし|処理済み|n\/a)[。.!]?$/i.test(normalize(row.artifact))) {
    errors.push('成果物の内容または未作成の理由が不足')
  }
  for (const test of [noGate, noRawEvidence, ...rule.requirements]) {
    if (!test.test(text)) errors.push(test.label ?? '確認できない条件 ' + test.source)
  }
  return errors
}
