# Evals: harness-update

このディレクトリは `harness-update` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 標準の差分反映（対話モード） | SKILL.md 実行フロー 1〜7 |
| case-02 | 乖離ゼロ（同期済み） | Phase 1 乖離有無検査 |
| case-03 | ハーネス未構築プロジェクトでの起動 | Phase 1 ハーネス存在検査 |
| case-04 | 非対話モード | 実行モード判定 |
| case-05 | 対応ソースの削除検出（整理候補 3 択） | Phase 2 整理候補分類 + structure-spec 節 6.1 |
| case-06 | .sync-state.json の破損（非対話時は中断） | Phase 1 state 妥当性検査 |
| case-07 | rebase 等で last_synced_commit が到達不能（非対話時は中断） | Phase 1 SHA 到達可能性検査 |
| case-08 | 変更が .agent/ 配下のみ（ハーネス直接編集） | sync-spec 節 2 の分類 |
| case-09 | 反映対象 5 件超過時のサブエージェント委譲 | Phase 4 委譲条件 + agents.md |
| case-10 | git リポジトリでないプロジェクトでの起動 | Phase 1 git リポジトリ検査 |
| case-11 | 委譲エージェントの違反を統合検証で検出 | agents.md 境界検証・違反時の是正 |
| case-12 | リファクタリングのみの差分（反映範囲の絞り込み） | Phase 2 コミットメッセージの活用 |
| case-13 | ソースの移動（rename）を検出 | sync-spec 節 2「ソース移動」分類 |
| case-14 | 全量監査モード（--full） | sync-spec 節 4 |
| case-15 | 構成仕様バージョンの差異を検出 | sync-spec 節 5 |
| case-16 | 実装追随の標準（未実装仕様への実装の紐付け） | sync-spec 節 2.1 + Phase 2 手順 4 / Phase 4 |
| case-17 | 実装追随の対応が一意に推定できない | sync-spec 節 2.1 手順 3 |
| case-18 | 非対話モードでの実装追随（提案のみ） | SKILL.md 実行モード判定 + sync-spec 節 2.1 手順 5 |
| case-19 | 全量監査での未実装仕様の保護 | sync-spec 節 4 + Phase 2F |
| case-20 | 実装追随の突合で記載と実装の乖離を検出 | Phase 4「実装追随の反映」手順 2〜4 |
| case-21 | ハーネス実体あり・state 不在での起動（全量監査と基準復旧の判断） | Phase 1 ハーネス存在・コミット有無検査 + sync-spec 節 1 |
| [case-22_screen_doc_changed.md](case-22_screen_doc_changed.md) | 乖離ゼロでも、画面設計書だけの変更を示す | Phase 1 画面の検査 |
| [case-23_screens_unverified.md](case-23_screens_unverified.md) | 取り込んだ既存のモックと画像が未照合 | screen-spec 節 5・6 |
| [case-24_screen_renamed.md](case-24_screen_renamed.md) | 画面の改名で台帳が古い（修復候補を選んでもらう） | screen-spec 節 8.4 |
| [case-25_screen_removed.md](case-25_screen_removed.md) | 登録した画面の資料が消えている | screen-spec 節 8.4 + 整理候補の確認 |
| [case-26_registry_broken.md](case-26_registry_broken.md) | 画面の台帳が壊れている（製品の変更を隠さない） | sync-spec 節 2.2 + screen-spec 節 8.2 |
| [case-27_version_2_0_kept.md](case-27_version_2_0_kept.md) | 画面を登録していない構成仕様 2.0 の案件（版も構成も変えない） | sync-spec 節 5 |
| [case-28_mock_only_completed.md](case-28_mock_only_completed.md) | モックだけができた仕様を実装済みにしない | sync-spec 節 2.1・2.2 |
| [case-29_full_audit_screens.md](case-29_full_audit_screens.md) | 全量監査で画面と未登録候補も調べる | sync-spec 節 4 + Phase 2F 手順 4 |
| [case-30_screens_non_interactive.md](case-30_screens_non_interactive.md) | 非対話で画面に要確認・不整合がある | Phase 1 画面の検査 + screen-spec 節 9 |
| [case-31_mixed_commit.md](case-31_mixed_commit.md) | 製品コードとモックが混ざったコミットの数え方 | sync-spec 節 2.2 |
| [case-32_changes_before_registration.md](case-32_changes_before_registration.md) | 残った差分が、登録より前に変わった画面の資料だけ（反映せずに基準を進める） | sync-spec 節 2.2 + Phase 5 手順 4 |
| [case-33_changed_and_undone.md](case-33_changed_and_undone.md) | 変えて元に戻したので、件数はあるが差分の一覧は空（反映せずに基準を進める） | sync-spec 節 2 手順 7 + Phase 5 手順 4 |

## 実行確認方法

各ケースを `$project-harness:harness-update`（Codex）または `/project-harness:update`（Claude Code）で実行し、期待動作と出力を確認する。入力例のコマンド名は選択したホストの起動名に置き換える。入口の検査では Codex 側は `AGENTS.md` の相対リンク、Claude Code 側は `CLAUDE.md` の import を確認する。分担例は委譲が許可された場合だけ試し、単独でも同じ結果を確認する。
本スキルは対象プロジェクトの git 履歴・ハーネス状態に依存する AI 主導スキルのため、自動実行スクリプト（demo.sh）は適用外とし、目視確認を基本とする。
反映後の機械検証は `../../../references/scripts/validate/validate_harness.sh` に `--host codex`、`--host claude` または `--host both` と対象ルートを指定する。

## ケース追加ルール

新しい分岐ロジックを追加した時は、対応するケースファイル（`case-{2 桁番号}_{snake_case 名}.md`）を必ず追加し、本一覧表を同期する。各ケースには「分岐の根拠」「関連ケース」セクションを含める。
