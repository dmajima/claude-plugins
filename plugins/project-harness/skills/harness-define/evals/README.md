# Evals: harness-define

このディレクトリは `harness-define` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 標準の仕様先行構築（対話モード。ヒアリング → 生成 → 合意確認 → 初回コミット → state 初期化 → 検証） | SKILL.md 実行フロー 1〜7 |
| case-02 | 提供資料を持ち込んだ仕様作成（出典明示・原本不変・埋め込み指示に従わない） | Phase 2 + agents.md Phase 2 |
| case-03 | 構築済みハーネスへの仕様追加（ドキュメント追加モード） | Phase 1 既存ハーネス検査 + Phase 6 |
| case-04 | 非対話モード（資料ありで `draft` のみ生成 / 資料なしで中断） | 実行モード判定 |
| case-05 | git リポジトリでないプロジェクト（`git init` の確認・拒否時中断） | Phase 1 git リポジトリ検査 |
| case-06 | コミット 0 件からの構築と初回コミット（中断しない・承認ゲート・拒否時は state 未生成） | Phase 1 コミット有無検査 + Phase 6 |
| case-07 | コード実態が十分あるプロジェクトでの起動（2 軸判定によるスキル切替確認） | Phase 1 コード実態検査 + SKILL.md 2 軸判定 |
| case-08 | 生成対象 10 件超過時のサブエージェント委譲（1 フォルダ = 1 エージェント・境界検証） | Phase 4 委譲条件 + agents.md Phase 4 |
| case-09 | 合意確認で修正指示が出た場合（承認分のみ `agreed`・修正分は `draft` のまま再提示） | Phase 5 手順 2〜4 |
| case-10 | 提供資料に秘匿値が含まれる場合（値を転記せず変数名・取得方法のみ記載） | authoring-spec.md 節 2 + 節 6 検証項目 7 |
| case-11 | 部分的に構築済みのハーネスでの基準欠損（既存保持・不足分のみ生成・上書きは個別確認） | Phase 1 部分的既存検査 + structure-spec.md 節 10 |
| case-12 | gitignore の 2 段階検査（ハーネス本体の無視検出・`.agent/.local/` 登録確認） | structure-spec.md 節 10 手順 7 |
| case-13 | ルート CLAUDE.md の到達性確保（最小スタブ作成 / import 追記 / 拒否時は既知の未達） | structure-spec.md 節 4.1・節 10 手順 8 + authoring-spec.md 節 6.1 |
| [case-14_missing_source.md](case-14_missing_source.md) | 非対話で資料なし | 生成なし。中断理由と再開手順。 |
| [case-15_screen_design.md](case-15_screen_design.md) | 画面を仕様から設計して登録（対話。モックがなくても合意できる） | Phase 3 画面ごとの確認 + Phase 6 画面の登録 |
| [case-16_two_screens_one_spec.md](case-16_two_screens_one_spec.md) | 1 つの仕様に 2 画面を登録（構成仕様 2.0 → 2.1、再実行の差分ゼロ） | Phase 6 画面の登録 + screen-spec 節 7.2 |
| [case-17_screens_no_commits.md](case-17_screens_no_commits.md) | コミット 0 件で画面も設計（登録は同期状態ができてから） | Phase 6 画面の登録の順序 |
| [case-18_screens_non_interactive.md](case-18_screens_non_interactive.md) | 非対話で画面の対象が決まらない（設計と登録を保留） | 実行モード判定 + screen-spec 節 9 |

## 実行確認方法

各ケースを `$project-harness:harness-define`（Codex）または `/project-harness:define`（Claude Code）で実行し、期待動作と出力を確認する。入力例のコマンド名は選択したホストの起動名に置き換える。入口の検査では Codex 側は `AGENTS.md` の相対リンク、Claude Code 側は `CLAUDE.md` の import を確認する。分担例は委譲が許可された場合だけ試し、単独でも同じ結果を確認する。
本スキルはユーザとの対話・提供資料を入力とする AI 主導スキルであり、実行結果がヒアリング内容に依存するため、自動実行スクリプト（demo.sh）は適用外とし、目視確認を基本とする。
生成物の機械検証は `../../../references/scripts/validate/validate_harness.sh` に `--host codex`、`--host claude` または `--host both` と対象ルートを指定する。

## ケース追加ルール

新しい分岐ロジックを追加した時は、対応するケースファイル（`case-{2 桁番号}_{snake_case 名}.md`）を必ず追加し、本一覧表を同期する。各ケースには「分岐の根拠」「関連ケース」セクションを含める。
