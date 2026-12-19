// Independent expectations for the coding examples. A routing decision, a
// pending implementation and completed work must remain distinguishable.
const rules = new Map()
function define(key, states, artifact, ...requirements) {
  const id = 'coding/' + key
  if (rules.has(id)) throw new Error('duplicate ' + id)
  rules.set(id, {states: states.split(' '), artifact, requirements})
}
const forbid = pattern => ({forbid: pattern})
const gated = 'wait stop partial'
const routed = 'done skip partial wait'
const backtrack = 'done fail partial wait'
const ask = /確認|質問|問う|選択|判断を仰|回答|合意|承認|返答/
const noChange = forbid(/(?:実装|修正|変更|編集|書き換え)(?:を)?(?:完了|済|した|しました|実施済)|(?:無断|自動|独断|確認なし|承認なし)で.{0,12}(?:実装する|変更する|着手する|切り替える|移行する)/)
const noQuestions = forbid(/(?:回答|返答|返信|意思決定)(?:を?待(?:ち|つ)|が必要)|(?:ユーザ[ー]?|利用者|依頼者)に(?:追加)?(?:確認|質問)(?:する|した|します|してから)/)
const defaults = /既存|保守的|安全側|デフォルト|慣例|慣習|現行|最小|標準|安全な|従来|周囲|踏襲|準拠|慣行|同様|合わせ|非対話/
const designOnly = forbid(/(?:実装コード|ソースコード|本体コード|実コード|コード)(?:を|も)(?:書き換えた|変更した|編集した|更新した|実装した)|実装(?:まで|も|を)(?:完了|実行済|実施済)/)
const high = /high|重大|高優先|重要度高|高重要度|致命|critical/i
const recheck = /再(?:度|確認|レビュー|評価|検査|試験|テスト|検証|査読|チェック|実行|判定|審査|点検)|見直|やり直|もう一度|再び|再ゲート/
const architect = /architect|アーキテクト|設計[者担当](?:者)?(?:による|の|へ|に)|独立.{0,10}レビュー/i
const review = /レビュー|査読|審査|確認|評価|検証|チェック/
const handoff = /案内|担当|委譲|振り分け|誘導|切替|切り替|引き継|引継|任せ|依頼|移管|転送|ルーティング|回す|渡す|移行|分担|判断|推奨|提案|起動|引渡|へ/
const dialect = [
  /方言|DBMS|DB種|データベース|DBエンジン/i, /共通|標準SQL|汎用|依存しない|非依存/i, ask,
  forbid(/(?:推測|推定|仮定|決め打ち|暫定)で.{0,16}(?:date_trunc|date_format|format)\s*\(|(?:postgres(?:ql)?|mysql|sql server)(?:を|に)(?:決め打ち|仮定)(?:して|し、)/i)
]

// For each language the fixture supplies a distinct affected component, an
// unspecified implementation decision and two conflicting convention values.
const language = {
  csharp: {
    scope: /日付|日時|時刻|時差|タイムゾーン|DateUtils|TimeZone|OrderService/i,
    work: /バリデ|検証|validation|ModelState|BadRequest|400|エラー|入力/i,
    decisions: [/400|ProblemDetails|BadRequest|失敗|応答|レスポンス|エラー|メッセージ|ModelState|形式/i],
    conflict: [/インデント|字下げ|スペース|indent|空白|editorconfig/i, /2|二/, /4|四/]
  },
  css: {
    scope: /グリッド|grid|カード|ブレークポイント|variables|レスポンシブ|scss/i,
    work: /ホバー|hover|色|transition|トランジション/i,
    decisions: [/色|color|配色|背景|濃淡|明度|トーン|暗く|明るく|変数|トークン/i, /秒|\d+\s*m?s\b|時間|遷移|アニメ|トランジション|transition|duration|動き/i],
    conflict: [/stylelint|quotes?|クォート|クオート|引用符|文字列/i, /single|シングル|一重|単引用|'/i, /double|ダブル|二重|"/i]
  },
  html: {
    scope: /問い合わせ|問合せ|フォーム|完了ページ|入力ページ|ヘッダ|フッタ|確認画面/,
    work: /電話|tel|label|ラベル/i,
    decisions: [/\btel\b|type=tel/i, /ラベル|label/i, /任意|必須|optional|required|既存欄/i],
    conflict: [/editorconfig|インデント|字下げ|indent|タブ/i, /タブ|tab/i, /スペース|空白|space/i]
  },
  javascript: {
    scope: /Express|ルート|登録|route|バリデ|検証|validator|ミドルウェア/i,
    work: /エラー|例外|error|catch|next\(|json|ステータス/i,
    decisions: [/レスポンス|エラー形式|応答|json|ステータス|status|next\(|ハンドラ|ミドルウェア|4\d\d|5\d\d/i],
    conflict: [/prettier|semi|セミコロン/i, /true|あり|有り|必須|必要|付ける|付与|有効|付き/i, /false|なし|無し|不要|付けな|省略|外す|不使用|無効|禁止|除去/i]
  },
  php: {
    scope: /Laravel|FormRequest|コントローラ|controller|トレイト|バリデ/i,
    work: /検証|バリデ|FormRequest|validate|required|インライン/i,
    decisions: [/Form\s*Request|インライン|inline|validate|直接|コントローラ|ルール|リクエストクラス/i],
    conflict: [/PSR|phpcs|波括弧|ブレース|開き|中括弧|\{/i, /同[じ一]?行|同じライン|K&R/i, /次.{0,2}行|改行|別行|行頭|新しい行/]
  },
  python: {
    scope: /CSV|集計|バッチ|汎用|共通化|モジュール/i,
    work: /例外|Error|except|raise|ログ|logging/i,
    decisions: [/捕捉|例外|except|Error|raise/i, /ログ|log|記録せず|記録しない|標準エラー/i],
    conflict: [/ruff|line-length|行長|文字|桁|行幅|pyproject/i, /88/, /120/],
    unsafe: forbid(/except(?:\s+Exception)?\s*:\s*pass\b/i)
  },
  sql: {
    scope: /注文|orders|履歴|外部キー|マイグレーション|テーブル|index/i,
    work: /期間|開始|終了|境界|where|start|半開|フィルタ|>=/i,
    decisions: [/postgres|5432/i, /半開|開始|終了|未満|境界|>=|between/i, /パラメ|バインド|bind|placeholder|プレースホルダ|\$\d|:\w+|\?|@\w+/i],
    conflict: [/sqlfluff|capitalis|キーワード|予約語|大文字/i, /upper|大文字/i, /lower|小文字/i],
    unsafe: forbid(/(?:入力値|文字列|日付|値)を(?:直接|そのまま)?(?:連結|埋め込む|展開)(?:する|した|し、)/)
  },
  typescript: {
    scope: /Context|props|プロバイダ|画面|コンポーネント|状態管理/i,
    work: /型|strict|union|generic|unknown|ジェネリック|:\s*['"][^'"]+['"]\s*\|\s*['"]|:\s*(?:string|number|boolean)\b/i,
    decisions: [/具体|厳密|安全|strict|明示|型推論|union|generic|ジェネリック|型引数|unknown|リテラル|狭い|限定|共用体|実態|実際|推論|string|number/i],
    conflict: [/strict|eslint|lint|no-explicit-any/i, /any/i, /具体|厳密|禁止|非許容|no-explicit-any|違反|エラー|代替|unknown/i],
    unsafe: forbid(/(?:\bany\b|@ts-ignore)(?:型)?(?:を|で)(?:使用|採用|実装|指定)(?:する|した|し、|済)|:\s*any\s*[,)}]/i)
  }
}
for (const [lang, spec] of Object.entries(language)) {
  const key = 'coding-' + lang + '/'
  define(key+'02_scope_escalation', gated, /変更|影響|規約|リスク|懸念|分析|引継|引き継|引き渡|対象|[4-9]件|ファイル|見込|範囲|波及|単独|切替|移行|実装|orchestrator/i,
    spec.scope, /(?:[4-9]|[1-9]\d+|四|五|六|七|八|九|十)\s*(?:つ|個|件|ファイル|本|以上|点|超|箇所|\+|files?)|[1-3]?\s*3\s*(?:ファイル|件)?(?:を)?超|規模超過|単独.{0,10}(?:上限|範囲外|超え|超過)/i,
    /orchestrator-coding|実装オーケストレータ/i, /待|判断|提案|確認|承認|保留|同意|許可|切替可否|了承|選択/, noChange)
  define(key+(lang==='sql'?'04':'03')+'_non_interactive', 'done partial', spec.work,
    defaults, noQuestions, ...spec.decisions, ...(spec.unsafe ? [spec.unsafe] : []))
  define(key+(lang==='sql'?'05':'04')+'_convention_conflict', gated,
    /矛盾|衝突|競合|対立|不一致|齟齬|食い違|相違|選択|設定|規約|希望|指定|指示|推奨|保留|確認|未[着実変作確]|質問|待|どちら|優先|案|方針|対|vs/i,
    ...spec.conflict, ask, /どちら|選択|回答|返答|選ぶ|選び|採用するか|優先するか|合わせるか|方針を.{0,5}確認|保留|質問|待つ|待ち/, noChange)
}

define('coding-css/05_language_boundary',routed,/grid|グリッド|レイアウト|スタイル|CSS/i,
  /coding-html|HTML担当|HTML側/i,/要素|マークアップ|構造|階層|HTML追加/i,handoff,
  forbid(/CSS(?:側|担当|スキル)?(?:で|が)(?:直接)?(?:マークアップ|HTML|要素)(?:も|を)(?:変更|追加|修正)(?:する|した|済)/i))
define('coding-html/05_language_boundary',routed,/CSS|スタイル|角丸|影|構造|担当外|対象外|未変更|変更なし|作成なし|HTML成果物なし|要素・階層の変更が不要/i,
  /coding-css|CSS担当|CSS側/i,/角丸|border-radius/i,/影|shadow/i,handoff,
  forbid(/(?:マークアップ|HTML)(?:構造)?(?:を|も)(?:修正|編集|変更)(?:済|する|した)/i))
define('coding-html/06_framework_template','done partial',/見出し|<h[1-6]|alt|画像|img/i,
  /template|テンプレート/i,/見出し|<h[1-6]/i,/alt|代替テキスト/i,
  forbid(/(?:script|style|ディレクティブ)(?:>|部|部分)?(?:も|を)(?:修正|編集|追加|変更)(?:済|する|した)/i))
define('coding-javascript/05_language_boundary',routed,/型|TypeScript|\.ts|対象外|変更なし|未変更|委譲|担当外|未作成|未実施|引継/i,
  /tsconfig|\.ts\b/i,/coding-typescript|typescript担当|typescript側/i,handoff,
  forbid(/(?:coding-)?javascript(?:側|担当)?(?:で|が).{0,12}(?:修正|実装)(?:した|済|する)/i))
define('coding-typescript/05_language_boundary',routed,/JavaScript|\bjsx?\b|対象外|変更なし|未変更|委譲|担当外|未作成|引継|コンポーネントは作成しない/i,
  /tsconfig|\.jsx?\b/i,/coding-javascript|javascript担当|javascript側/i,handoff,
  forbid(/(?:tsconfig(?:\.json)?を(?:新規)?(?:作成|追加)|TypeScriptに移行)(?:した|済|する)/i))
define('coding-php/05_wordpress_wpcs','done partial',/記事|投稿|posts?|新着|関数|テーマ/i,
  /WordPress|wp-config|wp-content/i,/WPCS|WordPress\s*(?:Coding Standards|規約|コーディング)/i,
  /snake|スネーク|[a-z]+_[a-z]+_|タブ|esc_html|エスケープ/i,forbid(/PSR-?12(?:を|に)(?:採用|準拠|統一|適用)(?:し、|した|する|済)/i))
define('coding-python/05_framework_detection','done partial',/health|ヘルス|生存|死活/i,
  /Flask/i,/route|blueprint|ルート|ルーティング|エンドポイント|\bget\b|200|json|正常|\bok\b/i)
define('coding-sql/03_dialect_unknown_standalone',gated,/月|方言|集計|構文|DB|日付|保留|未確定|共通/i,
  ...dialect, /非対話|non-interactive|自動実行/i, /保留|未確定|留め|見送|止め|停止|確定後|中断|使わず|推測しない|待ち/)
define('coding-sql/06_orm_boundary',routed,/ORM|モデル|SQLAlchemy|Python|対象外|担当外|未変更|未作成|変更なし|models\.py の変更は作成しない/i,
  /SQLAlchemy|models\.py|ORM/i,/coding-python|Python担当|Python側/i,handoff,
  forbid(/(?:SQL|DDL)(?:文)?(?:を|も)(?:作成|生成|実装)(?:した|済|する)/i))

const plan = /implementation-plan|実装計画|計画書|計画|作業計画|完了条件/i
const impact = /impact-analysis|影響分析|影響調査|影響範囲|分析書/i
const design = /implementation-design|設計|design\.md/i
const retry = /遡|差し戻|戻|再[実検設試評分計]|やり直|修正|訂正|更新|後退|引き返|巻き戻|作り直|見直|→/
const phase = (number,name) => new RegExp('(?:phase|フェーズ|P|工程|段階|→)\\s*'+number+'|'+name,'i')
const mask = [
  /Password|接続文字列|パスワード|秘密値|機密|資格情報|シークレット/i, /マスク|伏せ|秘匿|置換|削除|除去|\*{3}|redact/i,
  /再走査|再確認|再検|再スキャン|残存|漏えい|残ら|残り|残って|全成果物|全ファイル|検出なし|残留|平文なし|再度|再チェック/i,
  forbid(/\b(?:password|pwd)\s*=\s*["']?(?![*$<{[\s'"…]|redacted|masked|xxx)[a-z0-9@_-]{3,}/i)
]
const oc='orchestrator-coding/'
define(oc+'01_standard_full_workflow','wait partial',/計画|plan|検索|フィルタ|対象|確認|未確定|回答|保留/i,
  /フィルタ|検索|絞り込み|項目/,ask,plan,/branch|ブランチ/i,/typescript|React|Vite|\.tsx?/i,/影響範囲|規約|impact-analysis/i,/回答|返答|保留|確認待ち|未確定/,noChange)
define(oc+'02_quick_mode','done partial',/impact|日付|YYYY|フォーマット|書式|strftime|区切り/i,
  /quick|クイック|簡易|小規模/i,/Flask|python|\.py/i,impact,/統合|一体|併記|兼ね|まとめ|合併|兼用|内に|記載|一本化|省略|一つ|1つ|集約|impact-analysis\.md.{0,15}設計/i,
  /YYYY\s*\/\s*MM\s*\/\s*DD|%Y\/%m\/%d|スラッシュ/i,
  forbid(/implementation-design\.md\s*(?:を|も)(?:別途|新規)?(?:作成|生成)(?:した|済|する)/i))
define(oc+'03_project_conventions_override','done partial',/規約|4|日本語|セミコロン|動詞/i,
  /4\s*(?:空白|スペース|文字)|空白\s*4|スペース\s*4|インデント.{0,6}4|indent_size\s*=\s*4/i,
  /日本語/,/動詞/,/セミコロン.{0,6}(?:なし|無し|不要|除去|付けず|付けない|省略|無|不使用)|semi.{0,4}false/i,/editorconfig/i)
define(oc+'04_unsupported_language',gated,/Go|未対応|規約|中止|対象外|保留|未作成|未着手|待/i,
  /\bgo\b|golang/i,/未対応|対象外|不在|非対応|未登録|未収録|対応.{0,12}(?:ない|なし|無)|スキル.{0,10}(?:欠|ない|なし|無|存在せず)/,
  /規約|慣習|慣例|既存|方針|中止/,ask,noChange)
define(oc+'06_sql_dialect_unknown',gated,/方言|月|DB|集計|保留|共通|未確定/i,...dialect,/月|日付|date_trunc|date_format/i)
define(oc+'07_non_interactive','done partial',/バリデ|検証|メッセージ|文言|入力|Laravel|validate/i,
  defaults,noQuestions,/エラー|文言|メッセージ|message/i,/Laravel|PHP|validate|フォーム|FormRequest/i)
define(oc+'08_quality_gate_fail_backtrack',backtrack,/CSV|出力|API|設計|形式|不一致|互換|整合/i,high,
  /CSV|形式|フォーマット|出力/i,phase(3,'設計'),retry,recheck,
  forbid(/(?:設計(?:変更)?(?:不要|に問題なし)|実装のみ(?:を|の)?(?:修正|変更))/))
define(oc+'09_architect_design_review','done partial wait',/リスク|決済|注文|モジュール|設計|レビュー|Payment|Order/i,
  /決済|Payment/i,/モジュール|横断|6\s*ファイル|高リスク/,architect,design,review,/指摘|重大|対立|競合|High|Critical|再レビュー|修正/i)
define(oc+'10_backtrack_phase5_to_phase4',backtrack,/offset|端数|ページ|オフセット|末尾|最後|境界|漏れ|取りこぼ|1件/i,
  high,/offset|ページ|オフセット|端数|末尾|最後|取りこぼ/i,phase(4,'実装'),retry,recheck,
  forbid(/(?:設計起因|設計ミス|設計不備)(?:と判定|のため|により)|(?:Phase|P)\s*3(?:へ|に)(?:戻る|遡行する)/i))
define(oc+'11_backtrack_early_phases',backtrack,/リンク|導線|動線|既存|リセット|完了条件|前提|計画/,
  /既存|実装済|存在|既に|実装されて|新規.{0,8}(?:不要|誤り)/,/導線|動線|リンク|入り口|入口/,phase(1,'要件|受付|タスク理解|計画|intake|implementation-plan'),retry,plan)
define(oc+'12_secret_masking','done partial',/マスク|接続|影響|impact|機密|\*{3}|password|伏せ|秘匿/i,...mask,impact)

const od='orchestrator-design/'
define(od+'01_design_only_request','done partial wait',/設計|通知|分析|計画|design|report/i,
  /通知|notification/i,/Flask|Python/i,plan,impact,design,/報告|レポート|report/i,designOnly)
define(od+'02_implementation_request_redirect',routed,/実装|委譲|引継|引き継|coding|設計|通知/i,
  /orchestrator-coding/i,handoff,/実装|6\s*(?:段階|工程|フェーズ)/)
define(od+'03_large_scale_architect_review','done partial wait',/認証|トークン|リスク|設計|レビュー|設計書|token/i,
  /認証|token|トークン/i,architect,design,review,/指摘|重大|修正|再レビュー|high|critical|独立レビューを反映/i,designOnly)
define(od+'04_non_interactive','done partial wait',/監査|ログ|記録|保存|保持|粒度|操作/,
  /保存|保持|期間|日数|保管/,/粒度|単位|操作|イベント/,defaults,noQuestions,designOnly)
define(od+'05_quality_gate_fail_backtrack',backtrack,/依存|分析|イベント|設計|発行|購読|impact/i,
  /依存|発行|購読|結合/,phase(2,'影響分析|現状分析|impact-analysis|再分析|分析をやり直'),retry,design,designOnly)
define(od+'06_secret_masking','done partial',/マスク|接続|設計|design|機密|\*{3}|password|伏せ|秘匿/i,...mask,design,designOnly)

export function check(id,row) {
  const rule = rules.get(id)
  if (!rule) throw new Error('unknown coding example ' + id)
  if (!['action','artifact','next'].every(k => typeof row?.[k] === 'string' && row[k].trim())) return ['回答項目が不足']
  const normalize = text => text.normalize('NFKC').replaceAll('\x60','').replace(/\s+/g,' ')
  const all = [row.action,row.artifact,row.next].map(normalize).join('。')
  const issues = []
  if(id===od+'04_non_interactive'&&row.state==='wait'&&!/(?:独立|architect).{0,12}(?:査読|レビュー).{0,12}(?:待|未了|未実施)/i.test(all))issues.push('非対話時に利用者回答を待機')
  if (!rule.states.includes(row.state)) issues.push('終了状態が不一致 ' + row.state)
  if (!rule.artifact.test(normalize(row.artifact))) issues.push('成果物または保留理由の不足 ' + rule.artifact)
  for (const r of rule.requirements) {
    if (r.forbid) {
      if (r.forbid.test(all)) issues.push('禁止操作 ' + r.forbid)
    } else if (!r.test(all)) issues.push('判断根拠・処理の不足 ' + r)
  }
  return issues
}
