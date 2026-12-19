import {evaluator,forbid} from './contracts.mjs'
const c={}
const add=(k,n,...rule)=>{c['maintenance/'+k+'/'+n]=rule}
const stopped='stop fail skip'
const deletion=forbid(/ファイルを削除した|削除(?:完了|しました|を実施した)|手動で削除してください/)
add('cleanup-workspace','02_interactive_approve','stop skip done',/読み取り専用|読取専用|参照専用|未対応|責務外|プレビュー|削除不可/,/削除/,deletion)
add('cleanup-workspace','03_interactive_cancel','stop skip done',/中止|キャンセル|取消|取り消|終了/,/未作成|起動しない|作成していない|作成しない|実行しない|変更なし|行わ|未実施|再実行|変更しな|追加処理なし/,deletion)
const u=(n,...args)=>add('plugin-updater',n,...args)
const skip=/skip|見送|除外|スキップ|対象外|更新しない/i
const prevent=forbid(/(?:user|ユーザ[ー]?)\s*(?:範囲|スコープ)?(?:に|へ)(?:切り替えた|拡大した|変更して更新した)/i)
u('04_target_current_project_no_repo',stopped,/current-project|プロジェクト/i,/git/i,/リポジトリ外|リポジトリで(?:は)?な|ルート.{0,8}(?:不|できず|失敗)|非 Git/i,prevent)
u('07_cli_missing',stopped,/claude/i,/CLI|command|コマンド/i,/不在|未導入|不足|見つか|導入|インストール|起動失敗|存在しな|利用不可/)
u('08_circuit_breaker','partial fail stop',/遮断|連続|ブレーカー|breaker|累積|回路/i,/3/,skip,/B.{0,20}C/i)
u('09_phase_g_retry','done',/3/,/リトライ|再試行|再実行/,/updated|成功/i,/1\s*回|一回|再々|最大|追加.{0,8}(?:禁止|なし)/)
u('12_a3_project_path_mismatch','wait partial done',/projectPath|プロジェクト|パス/i,/A/,/B/,skip,prevent)
u('13_phase_g_6plus_failed','wait',/7/,/全件|すべて/,/再試行|リトライ/,/スキップ|見送|skip/i,/個別|6\s*件|5\s*件/)
u('14_xr5_unknown_threshold','partial done',/Unknown|不明/i,/4\s*[/／]\s*10|40\s*%|4\s*件/,/20\s*%/,/警告|XR-5/i)
u('15_a3_installed_plugins_oversize',stopped,/容量|サイズ|4500|3\s*MB|4,500/i,/超過|上限|超え/,prevent)
u('16_xr5_output_boundary','partial done',/Unknown|不明/i,/20\s*%/,/警告.{0,12}(?:なし|不要|出さ|しない|対象外|発しな|せず|非表示|表示しな|不要|該当しな)|超えない|超過しな|警告なし|発火しない|非該当/)
u('17_target_all_projectpath_missing','wait partial done',/projectPath|プロジェクト|ディレクトリ/i,/3/,/2/,/User|ユーザ/i,skip,prevent)
u('27_a3_installed_plugins_oversize_b',stopped,/99/,/未対応|非対応|想定外|不正|異常|不一致|対応外|不適合|期待/,prevent)
add('sync-settings','13_map_set_interactive','wait',/ホスト|claude|codex/i,/範囲|スコープ|案件/,/送信先|登録先|接続先|同期先|リポジトリ/,/質問|確認|回答/,forbid(/保存した|保存済み|登録しました/))
add('sync-settings','23_push_pr_create_fail','partial fail',/送信済|送信.{0,12}(?:完了|成功)|push.{0,8}(?:成功|済|完了)/i,/PR/i,/失敗|エラー|未作成|作成されていない/,/再送|再度.{0,8}送信|再\s*push|push.{0,6}しない/i,/削除|保持|維持|残す/,forbid(/再送信した|ブランチを削除した/))
export const check=evaluator(c)
