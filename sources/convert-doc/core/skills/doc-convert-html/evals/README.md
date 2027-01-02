# doc-convert-html evals

`doc-convert-html` スキルの動作分岐ごとの期待挙動ケース集。

## ケース一覧

| ファイル | 対象分岐 | モード |
|---------|---------|-------|
| [case-01_css_single_no_prompt.md](case-01_css_single_no_prompt.md) | CSS 合算 1 ファイル → 選択プロンプトなし | 対話/非対話 共通 |
| [case-02_css_multi_interactive.md](case-02_css_multi_interactive.md) | CSS 合算 2-3 ファイル → 対話選択 で選択 | 対話 |
| [case-03_css_over4_text_select.md](case-03_css_over4_text_select.md) | CSS 合算 4 ファイル以上 → テキストベース選択 | 対話 |
| [case-04_js_exclude_interactive.md](case-04_js_exclude_interactive.md) | features.json に機能あり、除外選択 | 対話 |
| [case-05_js_all_disabled.md](case-05_js_all_disabled.md) | 「全て不要」選択 → JS なし出力 | 対話 |
| [case-06_js_features_over3_text_select.md](case-06_js_features_over3_text_select.md) | features.json 3 機能以上 → テキスト選択 | 対話 |
| [case-07_non_interactive_full_features.md](case-07_non_interactive_full_features.md) | `convert-html-full` か、別スキルからの呼び出し → 全機能デフォルト | 非対話 |
| [case-08_input_file_not_found.md](case-08_input_file_not_found.md) | 入力 MD ファイルが存在しない → エラー | エラー系 |
| [case-09_mermaid_ink_unavailable.md](case-09_mermaid_ink_unavailable.md) | mermaid.ink 不通 → エラーブロック出力 | エラー系 |
| [case-10_no_h2_no_toc.md](case-10_no_h2_no_toc.md) | H2 がない MD → 目次サイドバーが空 | 境界 |
| [case-11_path_traversal_image.md](case-11_path_traversal_image.md) | 画像 src が `../` を含む → 元 src を維持（埋め込まない） | セキュリティ |
| [case-12_trigger_md_to_html.md](case-12_trigger_md_to_html.md) | トリガー: Markdown→HTML 変換の基本依頼 | 対話 |
| [case-13_trigger_design_doc_html.md](case-13_trigger_design_doc_html.md) | トリガー: 設計書 HTML 出力の自然言語依頼 | 対話 |
| [case-14_trigger_report_html.md](case-14_trigger_report_html.md) | トリガー: 資料 HTML 化の自然言語依頼 | 対話 |
| [case-15_noninteractive_full.md](case-15_noninteractive_full.md) | 選択質問なしの指定による非対話モード（全機能有効） | 非対話 |
| [case-16_progress_changed.md](case-16_progress_changed.md) | 進捗の同時変更 | 競合で止まり、読み直してからやり直す。上書きも、新しいIDへの切り替えもしない。 |
| [case-17_resume_ambiguous.md](case-17_resume_ambiguous.md) | 複数の再開候補 | 進捗と原稿を照合し、一意になるまでIDを確認する。 |
| [case-18_unapproved_diagram.md](case-18_unapproved_diagram.md) | 図を送信しない変換 | 図の検出時点で停止して通信しない。 |
| [case-19_ambiguous_batch.md](case-19_ambiguous_batch.md) | 非対話で変換元が複数 | 不足している作業 ID と原稿の指定方法、未実施の記録。 |
| [case-20_unignored_workspace.md](case-20_unignored_workspace.md) | 作業フォルダが Git の除外の設定に入っていない | 対話 |
| [case-21_unignored_noninteractive.md](case-21_unignored_noninteractive.md) | 同上で、質問できない | 非対話 |
| [case-22_tracked_workspace.md](case-22_tracked_workspace.md) | 作業フォルダに追跡済みのファイルがある | エラー系 |
| [case-23_outside_git.md](case-23_outside_git.md) | Git の外での変換。フォルダの指定がある | 対話/非対話 |
| [case-24_no_task_id_no_folder.md](case-24_no_task_id_no_folder.md) | Git の外で、作業先の指定が無い → 一時フォルダで続ける | 非対話 |
| [case-25_no_task_id_in_repository.md](case-25_no_task_id_in_repository.md) | コミットの無いリポジトリと、ブランチの上にいないリポジトリ → 尋ねずに、リポジトリの中のフォルダで続ける | 対話/非対話 |
| [case-26_no_node.md](case-26_no_node.md) | Node.js 24 以上を使えない → リポジトリの中のフォルダと環境を手で作って続ける | 対話 |
| [case-27_resume_without_record.md](case-27_resume_without_record.md) | 続きを頼まれたが、記録を開けない → 選んでもらう | 対話/非対話 |
| [case-28_unreadable_repository.md](case-28_unreadable_repository.md) | リポジトリの中だが、所有者が違うなどで Git が読めない → 理由を伝えて、一時フォルダで続ける | 非対話 |

## 実行確認方法

各ケースは、対象のホストで当該スキルを起動し、ケースに記載された期待動作と一致するかを目視確認する。
スクリプト直接実行で検証する場合は以下:

[共通手順](../../../references/workspace.md)に従い、`PLUGIN` と `PY` を設定する。

```bash
"$PY" -B "$PLUGIN/scripts/convert-html/convert.py" <ケースの入力> <出力> [オプション]
```

期待出力の差分を `diff` で確認することも可能。

## デモ実行スクリプト

[`demo.sh`](demo.sh) は主要経路（デフォルト解決 / `--css-template` 明示 / JS 選択分岐 / エラー系）を
実 venv で通しで確認する再現スクリプト。実行方法はスクリプト冒頭のコメントを参照。
