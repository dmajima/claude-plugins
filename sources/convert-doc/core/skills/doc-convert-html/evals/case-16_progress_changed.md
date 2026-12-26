# Case 16　進捗の同時変更

## 入力

同じ作業IDで成果物を準備中に、別のホストが progress.md を先に更新した。

## 期待動作

`update` が `PROGRESS_CONFLICT` で止まる。`resume` で読み直し、まだ要る内容だけで `update` をやり直す。上書きせず、新しいIDへ勝手に切り替えない。

## 期待出力

先行した変更が残り、自分の内容はその後ろに足される。

## 分岐の根拠

[実行手順](../SKILL.md)に従い、「進捗の同時変更」の条件で処理範囲を判断する。

## 関連ケース

[case-01_css_single_no_prompt.md](case-01_css_single_no_prompt.md)
