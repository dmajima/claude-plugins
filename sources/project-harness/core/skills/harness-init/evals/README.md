# Evals: harness-init

このディレクトリは `harness-init` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 標準の初期構築（対話モード） | SKILL.md 実行フロー 1〜7 |
| case-02 | ハーネス構築済みプロジェクトでの起動（再構築 3 択・非対話時は中断） | Phase 1 既存ハーネス検査 |
| case-03 | 非対話モード | 実行モード判定 |
| case-04 | ルート CLAUDE.md 既存プロジェクト（import 行の追記） | Phase 2 既存資産調査 + structure-spec 節 4.1 |
| case-05 | Git の外のフォルダ（`git init` の確認。断られても文書を作る） | Phase 1 前提確認 |
| case-06 | 部分的に構築済みのハーネス（.sync-state.json なし） | Phase 1 部分的既存検査 |
| case-07 | コミットが 1 つもない git リポジトリ（最初のコミットを先にするかを確認し、しなくても文書を作る） | Phase 1 コミット有無検査 + Phase 5 |
| case-08 | 生成対象 10 件超過時のサブエージェント委譲 | Phase 4 委譲条件 + agents.md |
| case-09 | 調査エージェント間の矛盾を裁定 | agents.md エラー増幅への対策 |
| case-10 | .gitignore の 2 段階検査（ハーネス本体の無視を検出） | Phase 4 gitignore 検査 |
| case-11 | 未コミット変更がある状態での初期構築 | Phase 5 同期基準の説明責任 |
| case-12 | 検証コマンド実行の承認ゲート | Phase 4 検証コマンドの実行 |
| case-13 | ルート CLAUDE.md 不在時の到達性確保（最小スタブ作成） | structure-spec 節 4.1 |
| [case-14_screen_candidates.md](case-14_screen_candidates.md) | 画面と既存資料の対応候補を示し、選んだ画面だけ登録（対話） | Phase 5 画面の登録 手順 1・4 |
| [case-15_screen_draft_from_code.md](case-15_screen_draft_from_code.md) | 設計書のない画面に、コードを根拠とする草案を提案 | Phase 5 画面の登録 手順 2 |
| [case-16_screens_non_interactive.md](case-16_screens_non_interactive.md) | 非対話では候補を報告するだけ | Phase 5 画面の登録 末尾 + screen-spec 節 9 |
| [case-17_no_screens_project.md](case-17_no_screens_project.md) | 画面のない案件では何も作らない | screen-spec 節 1 |
| [case-18_register_only.md](case-18_register_only.md) | 構築済み（構成仕様 2.0）のハーネスに、既存の画面だけを登録 | Phase 1 既存ハーネス検査 + screen-spec 節 7.2・8.5 |
| [case-19_local_data_not_ignored.md](case-19_local_data_not_ignored.md) | 除外の行を足すことを断られても、骨格を作って続ける（対話） | 前提の `--gitignore skip` + project.md「除外の設定に入っていないとき」 |
| [case-20_detached_or_no_node.md](case-20_detached_or_no_node.md) | detached HEAD と、Node.js を使えない環境 | project.md「作業 ID を採れない場所での進め方」 |

## 実行確認方法

各ケースを、使うホストの起動の書き方（[ホスト別の補足](../../../references/host.md)）で実行し、期待動作と出力を確認する。入力例のコマンド名は、その書き方に置き換える。入口の検査では、`AGENTS.md` は相対リンク、`CLAUDE.md` は import を確認する。分担例は委譲が許可された場合だけ試し、単独でも同じ結果を確認する。
本スキルは対象プロジェクトの状態に依存する AI 主導スキルのため、自動実行スクリプト（demo.sh）は適用外とし、目視確認を基本とする。
生成物の機械検証は `../../../scripts/validate/validate_harness.sh` に `--host codex`、`--host claude` または `--host both` と対象ルートを指定する。

## ケース追加ルール

新しい分岐ロジックを追加した時は、対応するケースファイル（`case-{2 桁番号}_{snake_case 名}.md`）を必ず追加し、本一覧表を同期する。各ケースには「分岐の根拠」「関連ケース」セクションを含める。
