# Evals: audit-report

このディレクトリは `audit-report` の動作分岐の期待挙動を例示する（L3。4 件）。

- `<R>` は B01 の封筒の run_id、`<ENTRY>` は B01 の封筒の data.entry を指す
- `{対象フォルダ}` はデータ面の対象フォルダ（保存先の `targets/<対象名>/`。対象のリポジトリの中ではない）を指す

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | audit・対話・顧客の資産: B16 の next の REST を照合して B28 → 提出前の確認の一覧（FT-L・FT-W）を display のまま出す。実行の終了後の「確認済みにして」に記入しない | 資産の区分 = 顧客・直前の封筒 = B16（data.done = true） |
| case-02 | report-only・非対話・自社・指摘 0 件: 照合なしで B28 → next は session end | 引数 = report-only（B06 の next に report render の命令が無い） |
| case-03 | retest の報告書と、実行の終了後の要約・総合の判定・公開の場所への投稿の依頼 | args の `--mode` = retest（直前の封筒 = B27）・利用者の依頼 |
| case-04 | エラー系: report-only の B28 が終了コード 12（台帳の連鎖の不一致）で報告書を書かない | B28 の終了コード = 12 |

ケースにしていない分岐の扱い:

| 分岐 | 扱い |
|---|---|
| B28 の終了コード 1・2・13 | case-04 と同じ扱い（display を出して戻る。再実行・削除・代筆をしない。references/procedures.md の 3 章）。秘匿の不備（1）と使い方の誤り（2）は書く前に止まり、13 は 2 ファイルを書いた後にも起き得る（このとき report_rendered の記録は無い）。スクリプトの L1 の試験があるのは 1（`test_report_mask.MaskTable.test_sanitizer_never_raises_and_fails_closed`）と 2（`test_report_render.RenderRecords.test_usage_error`）で、13 は試験が無い |
| B28 の終了コード 10 | stop の 3 要素を含む display を出して戻る（references/procedures.md の 3 章）。B28 は通常 10 を返さない |
| 封筒が無い・読めない（フックが止めた・時間切れ・bb.sh が見つからない・JSON でない） | Bash の出力をそのまま示し、推測の説明を足さず、再実行せずに戻る（references/procedures.md の 2 章） |
| 顧客で FT-W が無い（⑥ で取り決めの項目をすべて選んだ） | case-01 と同じ手順。display に FT-W が無ければ足さない（references/rules.md の 2 章） |
| 自身・自社の audit（提出前の確認が 1 行） | case-02 の表示の形と同じ |
| 直前の封筒が B28（実行済み） | SKILL.md の前提の表の 2 行目（Bash 0 回。その封筒の display がまだ出ていなければ出し、その封筒で戻る） |
| 前提の不足（args の形・run_id の不一致・next の REST の不一致・ENTRY が無い） | SKILL.md の前提の表の 1 行目（Bash 0 回・出力は `audit-report: 停止（前提の不足）` の 1 行だけ・orchestrator-audit が、audit・retest は tree verify → session end、report-only は session end で終える） |
| 依頼のうち、書き換え・HTML や PDF への変換・作り直し・失敗の後の代筆 | case-03 と同じ扱い（行わず、display と所在だけを示す。references/rules.md の 3 章） |
| 依頼のうち、提出前の確認の記入 | case-01 の Phase 4 |

## 実行確認方法

各ケースの「入力」の状態を一時領域の fixture（合成データだけ）で作り、起動フレーズで Claude Code を起動して、「期待動作」「期待出力」と一致することを目視で確かめる。Bash の命令の形と回数・AskUserQuestion の回数は、セッションの記録（transcript の JSONL）で確かめる。

- 自動で回すケース（`runnable: true`）は置かない。どのケースも orchestrator-audit の段の順の途中で呼ばれ、副作用の無いコマンドだけでは再現できない
- 動作デモ（L5）は `orchestrator-audit/evals/demo.sh` が audit 一式で行う。本スキル単独のデモの台本は置かない
- case-03（retest）は、B27 の next に report render が入ること（`ledger/judge.py`。第 2 段で作る）を実装の後に確かめる
- 「関連ケース」の試験の ID は `<ファイル名の拡張子なし>.<クラス>.<メソッド>` の形で、プラグイン直下の `references/scripts/tests/` にある。表の行の ID（ac29r-NNN）は `references/scripts/tests/tables/ac29_report_render.json` の行。試験が確かめるのはスクリプトの側（報告書と封筒の中身）で、本スキルの振る舞い（逐語の表示・再実行しない・質問にしない）は各ケースで確かめる

## ケース追加ルール

新しい分岐（命令の出どころ・表示の形・終了コードの扱い）を足したときは、対応するケースファイルを 1 ケース 1 ファイルで足す。安全に関わるケース（秘匿・投稿・総合判定の語・提出前の確認）は「関連ケース」に、対応する L1・L2 の試験の ID と、その試験が確かめる範囲を書く。
