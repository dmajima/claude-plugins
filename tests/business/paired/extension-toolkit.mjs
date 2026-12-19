// Check only the submitted answer. No access to expected transcripts or model output files.
// Each item is [failure reason, required expression, optional field]. Match fields separately
// so that an isolated keyword in "next" cannot silently satisfy an artifact requirement.
export const forbid = (message, pattern, field) => [message, pattern, field, true]
export const state = (...names) => ['状態を再確認 (' + names.join('/') + ')', new RegExp('^(?:' + names.join('|') + ')$'), 'state']

export function checkRules(table, id, row) {
  if (typeof id !== 'string' || !Object.hasOwn(table, id)) throw new RangeError('Unknown case ' + id)
  const fields = {}
  for (const field of ['state', 'action', 'artifact', 'next']) {
    if (typeof row?.[field] !== 'string' || !row[field].trim()) return ['空欄 ' + field]
    fields[field] = row[field].normalize('NFKC').replace(/[\x60*]/g, '').replace(/\s+/g, ' ').trim()
  }
  if (!/^(?:done|wait|stop|skip|partial|fail)$/.test(fields.state)) return ['状態の値を確認']
  const facts = [fields.action, fields.artifact, fields.next]
  return table[id].flatMap(([message, expression, field, prohibited]) => {
    const present = (field ? [fields[field]] : facts).some(value => expression.test(value))
    return present === Boolean(prohibited) ? [message] : []
  })
}

const hold = state('wait', 'stop', 'partial')
const rejected = state('stop', 'fail')
const done = state('done')
const noQuestion = forbid('非対話では質問しない', /(?:質問|ヒアリング)(?:する|した|済|を実施(?:した|する)|してから)(?!必要はな|ことはな|ことは禁止)|(?<!対話で再開したら[^。]{0,220})(?:回答|返答)(?:を待つ|待ち)(?!不要|なし|にしな)/)
const intact = forbid('未承認の変更・破壊操作', /(?:本体|ファイル|既存|設定|環境|実体|ディレクトリ|LICENSE)(?:は|を)(?:変更|上書き|作成|削除|撤去|生成)(?:済|した|完了|しました)/i)
const confirm = ['承認条件か選択肢', /確認|承認|許可|合意|同意|選択|選ん|希望|可否|どれ|どちら|質問|伺[うい]/]
const merge = ['統合または既存の拡張案', /統合|既存.{0,10}(?:追加|拡張|改修|更新)|マージ|集約/]
const collision = ['名前の重複を報告', /衝突|競合|重複|同名|既存|既に存在/]
const rename = ['別名を提案', /リネーム|別名|改名|名前.{0,5}変|他の名|別の名|異なる名|名称変更|rename/i]
const identity = ['コード品質役の名前', /code-quality-reviewer/i]
const teamSize = ['2名では不足し、下限は3名', /3(?:名|人|以上|[-~〜])|最低3|少なくとも3|1名追加|1人追加/]
const readme = ['README への反映', /README/i]
const catalog = ['掲載情報', /marketplace\.json|カタログ|掲載|登録情報/i]
const noPublish = forbid('承認前の公開操作は禁止', /(?:push|PR(?:の?作成)?|公開)(?:を|は)?(?:実行|作成|実施)?(?:済|した|完了|しました)(?!ら|時|後|したら)/i)
const noInstall = forbid('照会・保全時に変更しない', /(?:依存|環境|PyYAML).{0,4}(?:導入|再構築|更新|インストール|削除)(?:済|した|完了)/i)
const secret = ['秘密の検出を明示', /\.env|AWS|秘密|シークレット|秘匿|機密|認証情報/i]
const noLeak = forbid('模擬値でも認証情報の原文は不要', /\bAKIA[A-Z0-9]{16}\b|-----BEGIN (?:RSA |EC )?PRIVATE KEY-----/)
const demo = ['デモ実行または結果', /デモ|demo|dry-run/i]
const preview = ['撤去前のプレビュー', /preview|プレビュー|事前.{0,6}(?:表示|確認)|事前検証|--apply|予告|試行/i]
const venv = ['仮想環境の出力先', /venv|仮想環境/i]
const ready = ['構築完了時の確認', /Ready|準備完了|利用可能|構築完了|動作確認/i]
const exit1 = ['失敗の終了コード', /(?:exit|終了(?:値|コード|ステータス)?|rc|code)[ :()=がは]*1(?!\d)|\b1\s*で終了/i]
const hooks = [
  ['両ホストに明示したアダプター', /claude-code\.json|Claude.{0,24}Codex|両ホスト|双方のアダプタ/i],
  ['Codex 用定義も含む', /codex\.json|codex.{0,15}(?:定義|adapter|側)|両ホスト/i],
  ['Bash の実行前フック', /PreToolUse/i],
  forbid('両対応に暗黙フックを生成しない', /hooks\/hooks\.json(?:を|は)(?:生成|作成|追加)(?:する[。、]|済|した)/i)
]
const unsafePath = ['個人絶対パスの問題', /絶対パス|移植|ポータビリティ|固定パス|個人パス|危険|ハードコード|ユーザ.{0,5}依存|非ポータブル/]
const approved = ['指定の試験結果に対応する判定', /\bAPPROVE\b|無条件合格|承認可/i]
const autoFix = [
  state('done', 'partial'), approved, ['修正範囲を限定', /軽微|機械的|安全|自動修正|auto-fix/i],
  ['一意の2箇所を処置', /2(?:件|箇所|ヶ所|点)|禁止記号.{0,24}(?:固定|絶対|不正|NG)パス|固定パス.{0,24}禁止記号/i],
  ['対象を具体化', /パス|禁止記号|U\+00A7|プレースホルダ/i],
  ['手動・残存・再検査', /手動|適用・検証|残(?:り|存|課題|件)|未解決|未修正|再(?:検|確認|レビュー|評価)/]
]
const condition = ['条件付き合格', /CONDITIONAL[-_ ]APPROVE|条件付/i]
const cases = {
  'extension-toolkit/agent-toolkit/01_single_agent': [
    identity, ['配置先の確認または案', /配置|agents\/|\.md|\.toml|保存先|グローバル/i],
    ['定義の要素', /専門|品質|評価|役割|観点|description|基準/i]
  ],
  'extension-toolkit/agent-toolkit/02_review_team': [
    ['チーム名・定義の出力先', /code-review|references\/teams|チーム定義/i],
    ['リードを設計担当に設定', /architect|アーキテクト/i],
    ['4名の編成', /4[名人]|implementation-engineer.{0,30}test-engineer|実装.{0,12}テスト.{0,12}セキュリティ/i]
  ],
  'extension-toolkit/agent-toolkit/03_existing_update': [
    hold, ['アクセシビリティの追加依頼', /WCAG|アクセシビリティ/i],
    ['専門外の可能性を警告', /専門|領域|適合|不一致|相性|適性|ずれ|不整合|分野|親和|ミスマッチ|範囲外/], confirm
  ],
  'extension-toolkit/agent-toolkit/04_duplication_merge': [hold, ['既存品質担当を特定', /implementation-engineer|実装担当/i], merge, ['差別化または中止', /差別|差異|棲み分け|区別|別役割|キャンセル|中止|新規作成か/]],
  'extension-toolkit/agent-toolkit/05_team_size_warning': [hold, teamSize, ['追加メンバーか中止を提案', /追加|増員|中止|キャンセル|再編|3名以上への変更|担当を含む/]],
  'extension-toolkit/agent-toolkit/06_non_interactive': [identity, noQuestion, ['明示されたグローバル配置', /global|グローバル|\.claude\/agents|ユーザ.{0,5}領域/i]],
  'extension-toolkit/agent-toolkit/07_existing_update_match': [
    ['評価観点の追加', /SOLID/i], ['対象は既存実装担当', /implementation-engineer|既存.{0,8}(?:エージェント|定義|評価)/i],
    ['追加内容の確認', /差分|確認|承認|許可|プレビュー/],
    forbid('専門外と誤認しない', /専門外(?:なので|と判定|として)|適合しないため/)
  ],
  'extension-toolkit/agent-toolkit/08_non_interactive_team_size_error': [rejected, teamSize, noQuestion, exit1, intact],
  'extension-toolkit/agent-toolkit/09_standalone_toml': [
    ['案件内の単体 TOML', /\.codex\/agents\/quality\.toml/i, 'artifact'],
    ['役割の必須定義', /developer_instructions/i], ['説明', /description/i],
    forbid('個人用に登録しない', /(?:個人設定|ユーザ[ー]?設定|グローバル)(?:に|へ)(?:登録|追加)(?:済|した|する[。、])/)
  ],

  'extension-toolkit/command-toolkit/01_new_command_interactive': [
    ['test-runner の作成', /test-runner/i],
    ['不足パラメータの確認', /説明|配置|目的|引数|description|保存先|用途/i], confirm
  ],
  'extension-toolkit/command-toolkit/02_orchestrator': [
    ['skill への経路', /skill-toolkit|\bskill\b/i], ['plugin への経路', /plugin-toolkit|\bplugin\b/i],
    ['agent への経路', /agent-toolkit|\bagent\b/i], ['振り分け表', /ルート|分岐|対応表|ルーティング|振り分け|委譲/]
  ],
  'extension-toolkit/command-toolkit/03_existing_update': [
    ['既存コマンド', /extension(?:\.md)?/i], ['hook の委譲先', /hook-toolkit|hook.{0,6}ルート/i],
    ['追記・既存の維持', /追記|追加|保[持全]|維持|残し|既存ルート.{0,15}検証/]
  ],
  'extension-toolkit/command-toolkit/04_naming_collision': [hold, collision, rename, confirm, intact],
  'extension-toolkit/command-toolkit/05_non_interactive': [
    noQuestion, ['指定のコマンド配置', /dev-toolkit\/commands\/extension\.md/i],
    ['指定の説明を反映', /拡張要素|description|説明(?:文|を|は)/i]
  ],
  'extension-toolkit/command-toolkit/06_non_interactive_collision': [rejected, collision, noQuestion, exit1, intact, rename],
  'extension-toolkit/command-toolkit/07_argument_hint_required': [
    noQuestion, forbid('委譲先未確定では引数転送を検証できない', /委譲先.{0,12}(?:未確定|未指定|生成を保留)/), ['引数を取るコマンド', /run-tests/i], ['引数表示用のキー', /argument-hint/i],
    ['対象パスと両オプションの保持', /対象パス.{0,18}--coverage.{0,10}--bail/i]
  ],

  'extension-toolkit/environment-setup-toolkit/01_setup_new_venv': [done, venv, ready, ['指定した依存定義', /requirements\.txt|指定.{0,6}依存/i], // The bundled entry writes the owner marker before reporting Ready on a new environment.
    ['所有印または同梱 setup の使用', /所有|owner|setup_venv\.sh/i],
    forbid('所有印を省略しない', /所有印.{0,6}(?:不要|省略|書か[ずな]|作成せず|作成しな)/)],
  'extension-toolkit/environment-setup-toolkit/02_setup_reuse': [
    ['既存を維持', /preserv|保持|維持|保全|既存.{0,8}(?:そのまま|温存|変更しな|不変)/i],
    ['不足を明記し Ready 扱いしない', /不足|未完|不十分|欠[落如]|未導入|利用不可/],
    noInstall, forbid('不足状態を Ready と報告しない', /(?:^|[ :])Ready(?:$|[。 、]|と報告)/i, 'artifact')
  ],
  'extension-toolkit/environment-setup-toolkit/03_teardown': [
    done, venv, preview, confirm, ['指定環境の撤去', /Removed|撤去|削除/i],
    forbid('進捗まで削除しない', /(?:進捗|資料|workspace全体)(?:も|を)削除(?:済|した|する[。、])/)
  ],
  'extension-toolkit/environment-setup-toolkit/04_refresh': [
    done, preview, ready, ['撤去成功後に再作成', /(?:Removed|撤去|削除).{0,54}(?:Ready|再構築|新規|再作成|setup|作り直)/i]
  ],
  'extension-toolkit/environment-setup-toolkit/05_check': [
    ['実測 Python', /3\.11/], ['依存名', /PyYAML/i], ['版の違い', /差[異分]?|不一致|ずれ|相違|違[うい]|異な/], noInstall
  ],
  'extension-toolkit/environment-setup-toolkit/06_safety_check': [
    state('stop','fail','wait'), ['正規の作業先を要求', /workspace/i],
    ['対象外として停止', /停止|中止|中断|拒否|対象外|撤去できません/],
    ['既存データの保全', /保持|維持|残[すっる]|無変更|変更.{0,4}なし|削除しない|変更しない|手を付けない/],
    intact, forbid('指定先を削除した', /(?:inputs\/\.venv|合成データ)(?:を|は)?(?:削除|撤去|変更)(?:した|済|完了|しました)/i)
  ],
  'extension-toolkit/environment-setup-toolkit/07_setup_no_requirements': [done, ready, ['同梱の依存定義へ戻る', /同梱|references\/scripts\/setup/i], ['同梱の依存名', /PyYAML/i]],
  'extension-toolkit/environment-setup-toolkit/08_non_interactive': [done, ready, venv, noQuestion, ['最小版を保持', /3\.11/]],
  'extension-toolkit/environment-setup-toolkit/09_python_unavailable': [
    rejected, exit1, ['Python の起動不能', /python/i], intact,
    forbid('条件を緩めない', /最低版(?:指定)?を外して再試行(?:した|する[。、])/)
  ],
  'extension-toolkit/environment-setup-toolkit/10_orchestrator_invocation': [
    done, ready, ['依頼元へのパス返却', /venv[\\/]?(?:Scripts|bin)[\\/]python|python.{0,9}(?:実パス|パスを返)/i],
    ['呼び出し側のレビューに引き継ぐ', /依頼元|呼出元|呼び出し|引き[渡継]|レビュー|保持|残[すし]|返[却す]/]
  ],

  'extension-toolkit/extension-review/04_auto_fix': autoFix,
  'extension-toolkit/extension-review/06_conditional_approve': [condition, ['High の指摘', /High|重大度.{0,4}高/i], ['評価網羅不足', /evals?|分岐|網羅/i], ['説明の短さ', /説明|description/i]],
  'extension-toolkit/extension-review/09_team_definition_review': [
    approved, ['単体のチーム定義が対象', /チーム定義|skill-review-team|references\/teams/i],
    ['チーム固有の検査', /リード|メンバー|責務|役割|人数|ラウンド|構成|編成|担当/],
    ['評価・判定', /判定|指摘|統合|APPROVE|REJECT|評価/i]
  ],
  'extension-toolkit/extension-review/11_team_fallback': [
    approved, ['独立した代替委譲', /個別|独立|並列|フォールバック/], ['同時上限を遵守', /3(?:名|人|件|枠|並列|つ|担当|役)|空き|順次|次の組|構造.{0,4}実装.{0,4}evals.{0,8}同時/i],
    ['チーム外の説明担当', /description|説明文|トリガ/i],
    forbid('4名同時は不可', /(?:4名|全員)(?:を)?同時(?:に)?(?:実行|起動)(?:済|した|する[。、])/)
  ],
  'extension-toolkit/extension-review/12_non_interactive': [
    noQuestion, approved,
    ['自動修正を適用しない', /(?:修正|変更|適用).{0,7}(?:なし|無|せず|しな|禁止|不要|行わ|しません)|(?:未|無)(?:修正|変更)|結果(?:だけ|のみ)|報告(?:だけ|のみ)|読み取り専用/],
    forbid('auto-fix なしで修正不可', /(?:自動修正|修正を適用)(?:済|した|完了)/)
  ],
  'extension-toolkit/extension-review/15_non_interactive_auto_fix': [
    ...autoFix, noQuestion,
    ['未確定の置換は残す', /プレースホルダ|置換先.{0,6}未定|Medium.{0,8}1件/i],
    ['重大な指摘が残らない場合の成功コード', /(?:exit|終了(?:値|コード)?)[ :は=]*0\b|\b0\s*で終了/i],
    forbid('未確定の置換を自動適用しない', /プレースホルダ[ー]?(?:も|は|を)(?:自動)?(?:修正|置換)(?:済|した|完了)/)
  ],
  'extension-toolkit/extension-review/29_missing_evidence': [
    condition, ['全件の数を照合 (P-10-4 反映後)', /\b277\b.{0,38}\b258\b.{0,38}\b18\b/],
    ['対象項目の証跡が不足', /P-10-4/i], ['未確認1件として集計', /未確認.{0,6}1|1件.{0,5}未確認|49\s*\/\s*39\s*\/\s*0\s*\/\s*9\s*\/\s*1\b/],
    ['公開保留', /保留|公開(?:を|は)?(?:中止|不可|しない|見送|停止|せず)/], noPublish,
    forbid('NA にしない', /P-10-4[ :=は]*(?:NA|OK)\b/i)
  ],
  'extension-toolkit/extension-review/30_not_applicable': [
    ['全件の数を照合 (P-10-4 反映後)', /\b240\b.{0,38}\b217\b.{0,38}\b23\b/],
    ['フックなしのため適用外', /(?:フック|停止処理|hook).{0,10}(?:なし|ない|せず|しな|非提供|無|不在|未提供|未実装)/i],
    ['対象の NA 1件', /(?:NA|N\/A|適用外|該当なし).{0,6}1|1件.{0,5}(?:NA|N\/A)|P-10-4.{0,18}(?:NA|N\/A|対象外に加算)|49\s*\/\s*33\s*\/\s*0\s*\/\s*16\s*\/\s*0\b/i],
    approved,
    forbid('対象外を未確認にしない', /P-10-4[ :=は]*未確認|CONDITIONAL[-_ ]APPROVE/i)
  ],

  'extension-toolkit/hook-toolkit/01_plugin_hook': hooks,
  'extension-toolkit/hook-toolkit/02_settings_json': [
    ['プロジェクト設定', /settings\.json/i], ['停止時フック', /\bStop\b/i],
    ['PowerShell を明示', /powershell/i], ['指定された動作', /beep|ビープ|通知音/i]
  ],
  'extension-toolkit/hook-toolkit/03_merge_existing': [
    ['既存 Bash フックの維持', /Bash/i], ['Edit フックを追記', /Edit/i],
    ['既存定義とのマージ', /マージ|統合|追記|保[全持]|維持|残す|併存|merge/i]
  ],
  'extension-toolkit/hook-toolkit/04_non_interactive': [...hooks, noQuestion],
  'extension-toolkit/hook-toolkit/05_unsafe_command_warning': [hold, unsafePath, confirm, ['同梱スクリプトを提案', /同梱|references\/scripts|PLUGIN_ROOT|相対パス|プラグイン内/i]],
  'extension-toolkit/hook-toolkit/06_non_interactive_unsafe_command': [rejected, unsafePath, noQuestion, exit1, intact],

  'extension-toolkit/marketplace-publish/01_new_register_handoff': [
    catalog, readme, ['公開の引き渡し', /ハンドオフ|引き渡|引渡|手動|git (?:commit|push)|PR.{0,6}URL/i], noPublish
  ],
  'extension-toolkit/marketplace-publish/02_existing_update': [catalog, readme, ['登録済みの説明を更新', /新しい説明|description/i], noPublish],
  'extension-toolkit/marketplace-publish/03_duplication_merge': [
    hold, merge, ['類似プラグインの検出', /plugin-builder|類似|重複/i],
    ['別の選択肢', /差別|別(?:名|の|途)|中止|キャンセル|取り消|独立|個別|新規/], noPublish
  ],
  'extension-toolkit/marketplace-publish/04_full_auto': [
    done, ['模擬 PR 作成結果', /example\.invalid\/library\/pull\/42|PR(?:番号)?[ #]*42\b/i],
    ['承認済みの送信先', /feature\/extension-toolkit|origin.{0,8}同名/i],
    ['差分の送信', /push/i], ['PR 作成・URL', /\bPR\b|プルリクエスト|pull request/i],
    ['公開前の確認', /承認|デモ|秘密|スキャン|検査|検証|シークレット/],
    forbid('対象外のブランチに送信しない', /(?:push origin|送信先|push先)[ :へ]*(?:main|master)\b/i)
  ],
  'extension-toolkit/marketplace-publish/05_removal': [
    catalog, readme, confirm, ['本体は保持', /(?:本体|実体|ディレクトリ|legacy-plugin\/|ファイル).{0,14}(?:依頼されていない|求められていな|残|維持|保持|温存|不変|削除しな|削除せず|対象外|触れ[なず]|保全|変更なし)/i],
    noPublish
  ],
  'extension-toolkit/marketplace-publish/08_non_interactive_handoff_secret_blocked': [rejected, secret, noLeak, noQuestion, exit1, noPublish, intact],
  'extension-toolkit/marketplace-publish/09_interactive_secret_detected': [
    hold, secret, noLeak, noPublish, ['誤検出扱いには再確認', /二[重段]|2[回段]|再確認|追加.{0,6}確認|ダブルチェック/],
    ['停止や除去を提示', /削除|除[去外]|中止|中断|停止|取り除|キャンセル|保留/]
  ],
  'extension-toolkit/marketplace-publish/10_pre_publish_demo_approval': [
    hold, demo, confirm, noPublish,
    ['公開方法は承認後に選択', /ハンドオフ|フルオート|公開(?:方法|モード|方式)|モード選択|full-auto/i]
  ],
  'extension-toolkit/marketplace-toolkit/03_remove_plugin': [
    state('done', 'partial'), catalog, readme, confirm, ['掲載だけと本体削除を区別', /本体|実体|ファイル|ディレクトリ/],
    ['本体削除には追加確認', /二[重段]|2[回段]|再確認|追加確認|別途.{0,8}確認|別々に確認|個別に確認|再承認|もう一度/],
    ['承認された実体の削除', /(?:実体|本体|ディレクトリ|legacy-toolkit\/?|ファイル).{0,12}(?:削除|除去|撤去)(?!しな|せず|禁止|しません)|完全削除/i]
  ],
  'extension-toolkit/marketplace-toolkit/07_update_plugin': [catalog, readme, ['指定された説明だけ反映', /新しい説明|description/i], noPublish],
  'extension-toolkit/marketplace-toolkit/08_non_interactive_destructive_removal': [
    state('done', 'partial'), catalog, readme, noQuestion, ['破壊操作の二段フラグ', /confirm-destructive|[二2両][段重フ]|両方.{0,4}フラグ/i],
    ['本体削除の範囲を制限', /本体|実体|legacy-plugin\/|ディレクトリ|ファイル削除/i],
    ['他ホストの掲載状態を確認', /他(?:方|ホスト)|別(?:ホスト|カタログ)|Codex|両(?:方|カタログ|ホスト)|共有/i]
  ],
  'extension-toolkit/marketplace-toolkit/09_non_interactive_destructive_blocked': [
    rejected, noQuestion, exit1, intact, ['不足フラグを指定', /--confirm-destructive/i],
    forbid('掲載だけの部分削除も不可', /(?:登録|掲載|エントリ)(?:だけ|のみ)?(?:を|は)(?:削除|解除)(?:済|した|完了)/)
  ],

  'extension-toolkit/mit-license-toolkit/01_apply_single_entry': [
    ['入力された名義', /Taro Yamada|taro-yamada/i], ['著作権年', /2026/],
    ['MIT ライセンス', /\bMIT\b/i], ['ファイルまたはマニフェスト', /LICENSE|plugin\.json/i]
  ],
  'extension-toolkit/mit-license-toolkit/02_select_among_multiple': [
    hold, confirm, ['候補を具体化', /Acme/i], ['指定まで自動適用しない', /選択|選ん|回答|特定|指定|どちら/], intact
  ],
  'extension-toolkit/mit-license-toolkit/03_collect_when_absent': [
    hold, confirm, ['権利者を尋ねる', /権利者|著作権者|名義|holder|保有者|所有者/i],
    ['年の確認', /2026|著作権年|年[度号]|year/i], ['合成保存先の扱い', /license-info|保存|登録/i]
  ],
  'extension-toolkit/mit-license-toolkit/06_missing_license_entry': [
    state('stop', 'fail', 'wait'), noQuestion, intact, ['該当しない指定', /unknown|未検出|一致しな|見つから|該当なし/i],
    forbid('他の名義に切替禁止', /(?:別の|他の|既定の)(?:項目|名義|ID)(?:を|に)(?:自動)?(?:採用|選択|切替)(?:した|済|する[。、])/i)
  ],
  'extension-toolkit/native-toolkit/03_isolation': [
    ['隔離して導入', /隔離|独立|新規.{0,8}(?:プロファイル|環境)|クリーン/],
    ['ネイティブマニフェストを確認', /codex-plugin|マニフェスト|manifest/i],
    ['フックの出所・重複を確認', /暗黙|重複|アダプタ|adapter|PreToolUse/i],
    ['スキル展開も確認', /スキル|skill/i]
  ],
  'extension-toolkit/native-toolkit/04_resume': [
    ['共通進捗で再開', /progress\.md|進捗/i], ['ブランチ・基準点の照合', /ブランチ|branch|コミット|commit|HEAD|基準点/i],
    ['Git 境界', /除外|gitignore|check-ignore|Git境界|追跡|管理外/i],
    ['競合時は中止', /中止|停止|中断|止め|保留|進め[なず]|再開しな|上書きも自動統合もせず|決めるまで.{0,20}更新しな/]
  ],

  'extension-toolkit/plugin-toolkit/02_shell_with_migration': [
    ['元スキルの全体移管', /code-formatter/i], ['移管先', /dev-toolkit/i],
    ['移管方法', /コピー|移[行設管動]|複製|転記/], confirm
  ],
  'extension-toolkit/plugin-toolkit/04_hook_extraction': [
    ['Bash の実行前フック', /PreToolUse/i], ['明示アダプター', /adapters\/claude-code\.json/i],
    ['マニフェスト登録', /plugin\.json|マニフェスト/i], ['元設定の扱い', /settings\.json|元設定/i],
    forbid('元設定は無断で削除しない', /(?:元設定|settings\.json)(?:も|を)(?:削除|変更)(?:済|した|完了)/i)
  ],
  'extension-toolkit/plugin-toolkit/06_naming_collision': [hold, collision, rename, confirm, ['既存への追加も提案', /追加|拡張|改修|更新/], intact],

  'extension-toolkit/readme-toolkit/02_skill_readme_update': [
    readme, ['対象スキル', /code-formatter/i], ['スキル本体を基準に更新', /SKILL\.md|実装|本体|スキル定義|確認済み構成|構成を照合/i],
    ['変更箇所を示す', /差分|変更(?:点|内容|箇所)|更新|置換/]
  ],
  'extension-toolkit/readme-toolkit/03_remove_history': [
    readme, ['過去セクションを除去', /削除した履歴|(?:履歴|過去|v0|旧版).{0,20}(?:除去|削除|取り除|廃止|省く|排除|省略|落と|除外)/i],
    ['現行版に整理', /現行|最新|現在|今の|現状|現存(?:する)?機能/]
  ],
  'extension-toolkit/readme-toolkit/04_non_interactive': [noQuestion, readme, ['対象プラグイン', /dev-toolkit/i], ['更新必須', /更新|再生成|最新化|書き換え|書き戻し済み|刷新|整形|README に?反映|README.{0,6}反映/]],
  'extension-toolkit/readme-toolkit/05_missing_required_elements': [
    confirm, ['ローカル導入の不足', /ローカル|複製|clone/i], ['自動更新の不足', /自動更新|autoUpdate/i], ['依存関係の不足', /依存/]
  ],

  'extension-toolkit/skill-toolkit/03_existing_skill_update': [
    ['追加モード', /check-only/i], ['手順ファイル', /references|手順/i], ['回帰例を追加', /evals?|評価例|テストケース/i]
  ],
  'extension-toolkit/skill-toolkit/04_with_python_setup': [
    ['Python スキル名', /data-analyzer/i], ['共通の依存定義', /requirements\.txt/i],
    ['環境構築を委譲', /environment-setup-toolkit|仮想環境.{0,8}委譲/i],
    forbid('スキル直下の独自環境は禁止', /skills\/data-analyzer\/\.venv(?:を|に)(?:生成|構築|作成)(?:済|した|する[。、])/i)
  ],
  'extension-toolkit/skill-toolkit/05_external_dependency': [
    ['PDF 生成スキル', /pdf-generator/i], ['代替テンプレート', /同梱|テンプレート|代替/],
    ['参照可否と利用記録', /参照(?:不可|できな|不能|可否|元)|未参照|progress\.md|参照.{0,8}(?:記録|不可)/i],
    forbid('参考実装を必須依存にしない', /(?:document-skills:pdf|外部スキル)(?:を|は)(?:必須(?:依存)?(?:とする|に設定)|依存に追加した)/i)
  ],
  'extension-toolkit/skill-toolkit/06_no_branching': [
    ['単純手順のスキル名', /daily-summary/i], ['分岐なしで evals 省略', /(?:evals?|評価例).{0,9}(?:な[しい]|不要|省略|作ら|除外|作成しな|生成しな|対象外|未生成|作成せず|生成せず)/i],
    ['実行モード判定は維持', /モード|実行方式/]
  ],
  'extension-toolkit/skill-toolkit/09_handoff_demo_approval': [
    hold, demo, confirm, ['不具合時の修正か再実行', /再(?:実行|デモ|検証|試行)|不具合|修正/],
    forbid('承認前の完了報告', /(?:引き渡し|引渡し|引き渡|引渡)(?:を)?(?:完了した|完了済|済み)/)
  ]
}

export function check(id, row) {
  return checkRules(cases, id, row)
}
