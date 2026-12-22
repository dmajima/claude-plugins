# Evals: extension-review

`extension-review` の動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | スキルレビュー（`skill-review-team` 起動） | 対象 = スキル |
| case-02 | プラグインレビュー（`plugin-review-team` 起動） | 対象 = プラグイン |
| case-03 | フックレビュー（`hook-security-team` 起動） | 対象 = フック |
| case-04 | 自動修正モード | `--auto-fix` フラグ |
| case-05 | Critical 検出時の REJECT | plugin.json の構文エラー |
| case-06 | CONDITIONAL_APPROVE（High あり Critical なし） | High 指摘 1 件以上 + Critical 0 件 |
| case-07 | コマンドレビュー（専用チームなし、個別エージェント並列） | 対象 = コマンド単体 |
| case-08 | エージェント定義レビュー（個別 3 名並列） | 対象 = `agents/{name}.md` |
| case-09 | チーム定義レビュー（個別 4 名並列） | 対象 = `references/teams/{name}.md` |
| case-10 | APPROVE（指摘なし正常完了） | Critical / High の指摘・未確認ともに 0（Medium は不問） |
| case-11 | チーム機能不可環境でのフォールバック起動 | Claude Code・Codex の個別委譲、同時枠と独立性の確認（ADR-017） |
| case-12 | `--non-interactive` モード（自動レビュー） | `--non-interactive` フラグ |
| case-13 | プラグイン全体レビュー（フック未含有・5 名構成） | プラグイン対象 + フック非含有 |
| case-14 | マーケットプレイス本体レビュー（個別 3 名並列） | 対象 = マーケットプレイス（marketplace.json） |
| case-15 | `--non-interactive` + `--auto-fix` 同時指定（CI 自動修正） | 両フラグ検出 |
| case-16 | 機械チェック target 不在による中断 | `run_checks.py` exit 2、JSON 未生成 |
| case-17 | 機械チェック scope 違反による fail-closed 中断 | `assert_in_scope` ValueError、JSON 未生成 |
| [case-20](case-20_manifest_commands.md) | 指定コマンドディレクトリを検査 | 合成入力 |
| [case-21](case-21_manifest_collision.md) | コマンド別名とスキル名の衝突 | 合成入力 |
| [case-22](case-22_no_argument_command.md) | 引数なしの再構築 | 合成入力 |
| [case-23](case-23_agent_toml_valid.md) | 単体 TOML が有効 | 合成入力 |
| [case-24](case-24_agent_toml_missing.md) | 役割本文がない | 合成入力 |
| [case-25](case-25_agent_toml_type.md) | 説明が配列 | 合成入力 |
| [case-26](case-26_agent_toml_syntax.md) | TOML 構文エラー | 合成入力 |
| [case-27](case-27_responsibility_heading.md) | 責務外を責務と数えない | 合成入力 |
| [case-28](case-28_review_reference.md) | 参照節の欠落 | 合成入力 |
| [case-29](case-29_missing_evidence.md) | High の未確認 | 指摘なしでも条件付き |
| [case-30](case-30_not_applicable.md) | 理由付き NA | 未確認と区別 |

## 実行確認方法

各ケースは `extension-review` の動作分岐を例示する仕様書である。実装側で本ケースを満たすか確認する手順:

1. ケースの「入力」を再現する状態（前提ファイル・フラグ）を整える
2. `extension-review` を起動（自然言語フレーズ or `/extension review`）
3. ケースの「期待動作」「期待出力」と実動作が一致することを確認
4. 不整合があれば指摘として記録

## ケース追加ルール

新しい分岐ロジックを追加した時は、対応するケースファイルを必ず追加し、本 README のケース一覧に登録する。詳細は [`../../../references/guides/eval-guide.md`](../../../references/guides/eval-guide.md) を参照。
