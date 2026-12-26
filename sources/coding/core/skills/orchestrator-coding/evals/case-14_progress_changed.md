# Case 14　進捗の同時変更

## 入力

同じ作業IDで成果物を準備中に、別のホストが progress.md を先に更新した。

## 期待動作

共有スクリプトの `update` が `PROGRESS_CONFLICT` で止まる。上書きせず、`resume` で読み直してから、下書き（`draft`）に残った自分の内容のうち、まだ要る分だけで更新をやり直す。新しいIDへ勝手に切り替えない。

## 期待出力

`progress.md` に、先行した更新とやり直した更新の両方が残る。下書きは、済んだら残っていない。

## 分岐の根拠

[実行手順](../SKILL.md)に従い、「進捗の同時変更」の条件で処理範囲を判断する。

## 関連ケース

[case-01_standard_full_workflow.md](case-01_standard_full_workflow.md)
