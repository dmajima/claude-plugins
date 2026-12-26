```sh
codex plugin marketplace add dmajima/claude-plugins
codex plugin add credentials-manager@dmajima-codex-plugins
```

導入の後、新しいセッションを開き、`/hooks` で 3 つのフックの内容を確かめて承認します。承認するまで、下の通知は出ません。版が上がったときも、もう一度の承認が要ることがあります。

始めるには、次のどれかを選びます。

| したいこと | 選ぶスキル |
|---|---|
| OS の保管先の操作をプレビューする | `$credentials-manager:local-vault` |
| 登録の有無を確認する | `$credentials-manager:credentials-reader` |
| 登録・更新・削除の手順を見る | `$credentials-manager:credentials-manager` |
| 既存の JSON 保管先の操作を選ぶ | `$credentials-manager:credentials-manager manage` |

公開リポジトリへ直接つなげない環境では、リポジトリを手元に複製し、その絶対パスを 1 行目の `dmajima/claude-plugins` の代わりに指定します。

### 自動の通知

| いつ | 知らせること |
|---|---|
| セッションの開始 | 認証情報の実値を扱わないことと、使うスキル |
| 入力を送ったとき | 秘密値の形をした文字列が、入力にあること |
| 道具を使う直前（`Bash`・`apply_patch`・MCP・`WebFetch`・`WebSearch`） | 外部への通信、認証情報のファイル、認証情報らしい環境変数の設定、秘密値の形をした文字列を、呼び出しが含むこと |

どれもモデルに知らせるだけで、実行を止めません。入力した文字列を消すこともできません。知らせる文には、値・パス・ファイル名を含めません。見つけるものと、見つけられないものは [検出する範囲](references/detection.md) にあります。

### 制限

- 3.x からの更新では、フックの承認をやり直します。Codex がこのプラグインに割り当てるデータ領域も変わりますが、このプラグインはその領域を使いません。
- 0.174.0 以前の Codex では、フックが警告なしに 0 件になります。
- Node.js 24 以上が無いと、通知は出ません。Node.js が全く無い場合は、出ていないことも知らされません。
- Codex の側で行う検索と、MCP アプリからの直接の呼び出しは、フックを通らないので、知らせません。
- コマンドの入口はありません。上のスキルを使います。
