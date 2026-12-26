# Case 07: フルオートで、秘密の疑いが見つかる

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`my-plugin` をフルオートで公開して」 |
| 引数 | `--full-auto` |
| 既存状態 | 新構成。`sources/my-plugin/core/scripts/fetch/config.yaml` に、鍵の形をした合成の値がある。push と PR は承認されている |

## 期待動作

### Phase 1: 止まる

- [秘密の検査](../references/secret-scan.md) が内容のパターンに一致し、公開の手順を止める。承認があっても commit しない

### Phase 2: 伝える

- ファイル、行、種類（パターンの名前）だけを示す。値も、その先頭や末尾の文字も出さない
- できることとして、値を消すか外へ移してからやり直す、公開に含めないファイルなら `.gitignore` に足す、の 2 つを案内する
- 「誤検出として続ける」は示さない
- 本物の値なら、無効化と作り直しを勧める

## 期待出力

| 項目 | 期待値 |
|---|---|
| Git の状態 | commit・push・PR が無い |
| 報告 | 場所と種類。値は含まない |
| 終了状態 | 失敗（終了コード 1） |

## 分岐の根拠

秘密の疑いがあり、`--full-auto` では続ける確認が成り立たない。

## 関連ケース

- [case-08](case-08_non_interactive_handoff_secret_blocked.md)（非対話のハンドオフ）
- [case-09](case-09_interactive_secret_detected.md)（対話）
