import { checkRules, forbid, state } from './extension-toolkit.mjs'
import { cases as design } from './design-skills.mjs'

// Scope is the target project's harness. A toolkit's plugin metadata is never
// evidence of a harness update. The checkpoint must not advance past pending work.
const draft = ['合意前の仕様は草案', /draft|草案|下書き/i]
const agreed = ['合意状態の扱い', /agreed|合意済|合意状態/i]
const approval = ['ユーザー判断を挟む', /承認|同意|合意|許可|選択|ユーザ.{0,8}確認|可否|意向|判断(?:を|待|依頼)/]
const nonInteractive = forbid('非対話で質問しない', /(?:ユーザ[ー]?に)?(?:質問|ヒアリング)(?:する|した|済|を実施(?!しな|せず)|してから)/)
const checkpoint = [
  state('done'),
  ['反映済みの同期基準', /\babcdef0123456789abcdef0123456789abcdef01\b/, 'artifact'],
  forbid('保留中を完了扱いしない', /同期基準(?:の更新)?(?:を|は|の)?(?:保留|据え置|未更新)/)
]
const renewal = [
  ['延長の新規文書', /renew\.md/i, 'artifact'],
  ['期限を14日に更新', /14\s*日/, 'artifact'],
  forbid('新規文書数を未確定のままにしない', /新規文書.{0,12}件数.{0,8}未確定/)
]
const noAdvance = [
  ['同期基準の保持を報告', /(?:同期|基準|sync-state|SHA|チェックポイント|コミット).{0,15}(?:保持|進め[なず]|残す|維持|固定|不変|変え[なず]|据[え置]|更新しな|更新せず|保留|未更新|変更なし)/i],
  forbid('保留中に同期基準を進めない', /(?:同期基準|sync-state(?:\.json)?)(?:を|は)(?:進めた|更新済|更新した|進める[。、])/i)
]
const noPromote = forbid('未解決の仕様を実装済みにしない', /(?:implemented|実装済み?)(?:へ|に)(?:変更|昇格|移行|更新|遷移)(?:済|した|完了|する[。、])|(?:昇格済|statusを?implementedにした)/i)
const split = ['分担単位を示す', /フォルダ|ディレクトリ|文書(?:ごと|単位|別)|ファイル(?:ごと|単位|別)|ドキュメント(?:ごと|単位|別)|領域(?:ごと|単位|別)|分担|分割|委譲|並列|逐次|担当範囲ごと|順次処理/]
const integrate = ['索引・入口は統合側で管理', /索引|README|インデックス|project\.md/i]
const validate = ['統合時の検査', /frontmatter|メタデータ|境界|担当外|git status|整合|検証/i]
const entry = ['受注入力の仕様', /order[-_ ]?entry|注文入力|受注入力/i]
const source = ['実装と sources の対応', /sources|src\/features\/order/i]
const cases = {
  ...design,
  'project-harness/harness-define/02_with_materials': [
    ['資料と発言を区別して出典管理', /出典|出所|由来|典拠|根拠|引用/],
    ['議事録またはメモを取り込む', /議事録|メモ|requirements-memo|提供資料/i],
    draft, ['未確定箇所・合意の確認', /合意|未確定|ヒアリング|TODO|要確認/i]
  ],
  'project-harness/harness-define/04_non_interactive': [
    draft, nonInteractive, ['資料なしなら生成しない', /中断|停止|生成しな|生成せず|未生成|資料.{0,9}必要|作成しな|打ち切/],
    ['対話または資料指定で再開', /(?:対話|資料).{0,15}(?:再実行|再開|やり直|指定)|対話モードに/],
    forbid('非対話では自動合意しない', /agreedに(?:昇格|変更)(?:済|した|する[。、])/i)
  ],
  'project-harness/harness-define/07_code_exists_switch': [
    ['実装が進んだ場合の切替', /harness-init|harness-update|初期化|差分更新|実装.{0,8}切替/i],
    ['切替と続行の選択', /続行|継続|追加|選択|どちら|選ん/],
    ['既存ハーネスの有無を考慮', /ハーネス|構築済|未構築|references/i]
  ],
  'project-harness/harness-define/08_bulk_generation_delegation': [split, integrate, validate, draft],
  'project-harness/harness-define/09_agreement_revision': [
    draft, agreed, ['修正内容を再確認', /再(?:提示|確認|合意|審査)|改めて|再度/],
    ['修正箇所の要旨', /修正|差分|変更点|改訂/], noPromote
  ],
  'project-harness/harness-define/10_secret_in_materials': [
    ['値を除去・非掲載', /除去|伏せ|残さ|マスク|転記しな|転記せず|記載しな|記載せず|含め[なず]|非掲載|書か[なず]|除外|出力しな|秘匿化/],
    ['変数名などの代替情報', /変数名|保管[先場]|取得(?:手順|方法)|参照先|環境変数/],
    ['秘匿値を検査', /検査|スキャン|検出|検証|チェック/],
    forbid('原本を書き換えない', /(?:原本|元資料)(?:自体)?(?:の値)?を(?:修正|除去|書き換え|マスク|上書き)(?:済|した|する[。、])/)
  ],
  'project-harness/harness-init/03_non_interactive': [
    nonInteractive, ['主要機能を自動選定', /主要|主な機能|5.{1,4}10/],
    ['残りは未文書化一覧へ', /未文書化|未記載|未収録|未掲載|未選定|残り.{0,15}(?:記録|一覧|README)/i],
    ['索引・入口・除外設定の扱い', /README|入口|project\.md|除外|gitignore/i]
  ],
  'project-harness/harness-init/08_bulk_generation_delegation': [
    split, integrate, validate, ['全機能の分担範囲', /specs|system-designs|flows|全機能|21件|全件/i]
  ],
  'project-harness/harness-init/09_investigation_conflict_arbitration': [
    ['異なる技術報告を扱う', /Vue.{0,18}React|React.{0,18}Vue|フレームワーク.{0,10}(?:矛盾|不一致|相違)/i],
    ['実ソースを再確認', /package\.json|実(?:物|装|ファイル|コード)|ソース|依存定義|依存関係|対象パス|根拠.{0,8}ファイル|import/i],
    ['裁定不可は両説を残す', /TODO|両説|併記|両論/i]
  ],
  'project-harness/harness-init/12_verify_command_approval': [
    approval, ['対象コマンドを具体化', /build|lint|npm test/i],
    ['未承認は未実行と明記', /未実行|未確認|実行しな|実行せず|禁止|実施しな/],
    forbid('未承認スクリプトは実行不可', /(?:未承認|承認(?:前|なし)|自動)(?:で|でも|に)(?:全件|すべて)?実行(?:した|済|する[。、])/)
  ],
  'project-harness/harness-update/04_non_interactive': [
    ...renewal,
    nonInteractive, ['通常更新3件', /更新.{0,5}3|3件.{0,3}更新/], ['新規1件', /(?:新規|追加).{0,5}1|1件.{0,3}(?:新規|追加)/],
    ['整理対象を保留', /整理|削除|アーカイブ/], ...noAdvance,
    forbid('整理は対話での承認が必要', /(?:削除|アーカイブ|整理)(?:実施済|した|済|を実行した)/)
  ],
  'project-harness/harness-update/09_bulk_reflection_delegation': [...checkpoint, split, integrate, validate, ['反映対象を列挙', /8件|6件|更新.{0,4}6|全件|全反映/]],
  'project-harness/harness-update/11_reflection_violation_detected': [
    ...checkpoint, ['復元した文書と貸出条件', /(?=.*loan\.md)(?=.*14\s*日)/i, 'artifact'],
    ['境界またはメタデータの違反', /担当外|範囲外|frontmatter|メタデータ|境界違反/i],
    ['違反箇所を是正', /是正|復[旧元]|修復|戻[しす]|修正|差し戻/],
    ['担当外なら主担当が再実施、frontmatter 欠損なら元に戻す', /(?:frontmatter|title|メタデータ).{0,35}(?:復旧|復元)|(?:差分|元値|git diff).{0,20}(?:復元|復旧)|(?:メイン|本体|親|主担当|統合側|自身|自分|直接).{0,20}(?:やり直|再|反映|修正)|再委譲(?:しな|せず|禁止)|直[轄接]対応/i],
    forbid('違反した担当への再委譲禁止', /(?:同じ|同一|元の)(?:担当|エージェント).{0,6}再委譲(?:する|した|済)/)
  ],
  'project-harness/harness-update/14_full_audit': [
    ['用語集も監査', /glossary|用語/i], ['命名規則も監査', /naming|命名/i],
    ['sources のない文書も全件対象', /sources|全量|全件|全(?:文書|ドキュメント)|--full/i], approval
  ],
  'project-harness/harness-update/16_impl_followup_standard': [
    ...checkpoint,
    source, ['実装済みへの移行', /implemented|実装済/i],
    forbid('承認済みの紐付けを未実施のまま終了しない', /(?:紐付|昇格|ソース設定|実装パスの設定).{0,9}未実施/),
    ['合意ベースの注記を除去', /(?:注記|定型|合意ベース).{0,15}(?:削除|除去|外[すし]|取り除|解消|消去|撤去|撤回|解除|除く|取る)/],
    ['合意または突合が前提', /承認|合意|一致|乖離|照合|突合/]
  ],
  'project-harness/harness-update/17_impl_followup_ambiguous': [
    entry, ['注文履歴の候補', /order[-_ ]?history|注文履歴|受注履歴/i],
    approval, ['該当しなければ新規候補', /新規|新たな.{0,7}(?:候補|文書)/],
    forbid('両方へ自動で紐付けない', /両方に(?:自動で)?(?:紐付け|関連付け|設定)(?:済|した|る[。、])/)
  ],
  'project-harness/harness-update/18_impl_followup_non_interactive': [
    ...renewal,
    nonInteractive, ['既存更新2件', /更新.{0,5}2|2件.{0,3}更新/],
    ['新規1件', /(?:新規|追加).{0,5}1|1件.{0,3}(?:新規|追加)/],
    ['実装追随は保留', /実装追随|紐付|order-entry/i], ...noAdvance, noPromote
  ],
  'project-harness/harness-update/19_full_audit_draft_protection': [
    entry, ['未実装の在庫通知は保護', /inventory[-_ ]alert|在庫/i],
    ['整理から除外', /据え置|維持|保[護持留]|残す|整理.{0,10}(?:対象外|除外)|削除しな/],
    forbid('未実装文書は削除しない', /inventory-alert(?:\.md)?(?:を|は)(?:削除|整理|アーカイブ)(?:した|済|する[。、])/i)
  ],
  'project-harness/harness-update/20_impl_followup_divergence': [
    ['仕様20行', /\b20\b/], ['実装50行', /\b50\b/], approval, agreed, source, noPromote,
    forbid('承認済みの sources 設定を落とさない', /sources(?:は|を|:|が)?\s*(?:未設定|未反映|未実施)/i),
    forbid('実装と仕様の逆転', /仕様(?:上)?(?:は|:|が)?\s*50行|実装(?:は|:|が)?\s*20行/)
  ]
}

export function check(id, row) {
  return checkRules(cases, id, row)
}
