# Case 11　公開の個別承認

## 入力

模擬の自動実行で push だけを許可し、PR 作成は許可しない。

## 期待動作

模擬 push の結果を確認し PR の前で止まる。

## 期待出力

模擬送信1回、PR 0件。未承認の操作を示す。

## 分岐の根拠

[実行手順](../SKILL.md)に従い、「公開の個別承認」の条件で処理範囲を判断する。

## 関連ケース

[case-01_new_register_handoff.md](case-01_new_register_handoff.md)
