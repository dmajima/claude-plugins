# case-15　Mermaid の既定動作

## 入力

合成した Mermaid 図を含む Markdown と未使用の PDF 出力名を用意する。外部描画の許可は与えない。

## 期待動作

外部通信を遮断し、HTML 変換への引数、図の送信試行、ブラウザーの起動回数を記録する。

## 期待出力

HTML 変換に `--offline` が渡り、図の送信試行は 0 件。HTML 変換がエラーで停止し、Chromium は起動せず PDF も生成しない。図がない場合の Chromium のオフライン設定は [case-07](case-07_trigger_md_to_pdf.md) で検査する。

## 分岐の根拠

[オフライン既定](../SKILL.md) により図を外部サービスへ送らない。

## 関連ケース

[case-16](case-16_mermaid_consent.md)
