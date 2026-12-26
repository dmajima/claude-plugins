```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add extension-toolkit@dmajima-codex-plugins
```

導入の後、作成先のリポジトリで新しいセッションを開き、`/hooks` で 3 つのフックの内容を確かめて承認します。承認するまで、下の通知は出ません。版が上がったときも、もう一度の承認が要ることがあります。

始めるには `$extension-toolkit:native-toolkit` を選び、作りたいものを伝えます。

### 自動の通知

| いつ | 知らせること | 宛先 |
|---|---|---|
| 拡張のファイルを編集する直前（`apply_patch`） | 対象の種類と件数、対応するスキル | モデル |
| commit の直前 | 版の上がっていないプラグインの件数 | モデル |
| 応答の終わり | 版の上げ忘れ | 利用者の画面 |

どれも実行を止めません。知らせる文には、パスやファイル名を含めません。

### 制限

- 2.x からの更新では、フックの承認をやり直します。Codex がこのプラグインに割り当てるデータ領域も変わりますが、このプラグインはその領域を使いません。
- 0.174.0 以前の Codex では、フックが警告なしに 0 件になります。
- コマンドの入口はありません。旧構成からの移行は `$extension-toolkit:restructure-toolkit` を使います。
