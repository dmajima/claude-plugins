# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| スキルを呼ぶ | Skill ツールで `extension-toolkit:<スキル名>` を起動する。利用者は `/extension-toolkit:<スキル名>` と入力できる |
| コマンドの入口 | `/extension-toolkit:extension <種別> <名前>` は作成と検査、`/extension-toolkit:restructure` は旧構成からの移行 |
| 利用者に尋ねる | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる |
| 別の担当に委譲する | Agent ツールで、登録済みの `extension-toolkit:<役割名>` を起動する。レビューでは、実装の会話を引き継がない新しいインスタンスを使う |
| シェル | Windows では Git Bash で動かす。Git Bash の無い Windows は対象外 |

## 自動の通知

次の 3 つを、実行を止めずに知らせる。届かないときも、同じことを手動で検査できる（次の節）。

| 機能 | いつ | 宛先 |
|---|---|---|
| `edit-advice` | 拡張のファイルを編集する直前 | Claude。道具の結果と一緒に届く |
| `commit-check` | commit の直前 | Claude。道具の結果と一緒に届く |
| `stop-check` | 応答の終わり | 利用者の画面 |

`[extension-toolkit:<機能>]` で始まる知らせは、変更の種類と件数だけを伝える。パスは含まれないので、`git status` で対象を確かめてから直す。

Node.js 24 以上が無いなど、通知を動かせないときは、セッションの始まりに 1 回だけ、`[extension-toolkit:start-check]` で始まる文で、そのことと直し方が利用者の画面に出る。

## 手動の検査

通知と同じ検査を、JSON を渡して動かす。`CLI` は [cli.mjs](../scripts/hooks/cli.mjs) の絶対パスで、対象のリポジトリの中で動かす。

```sh
echo '{"formatVersion":1,"feature":"stop-check"}' | node "$CLI"
echo '{"formatVersion":1,"feature":"edit-advice","paths":["sources/example/core/plugin.json"]}' | node "$CLI"
```

| `feature` | 確かめること |
|---|---|
| `edit-advice` | `paths`（ルートからの相対）に対応するスキルと、生成物や凍結中の旧構成に当たらないか |
| `commit-check` | commit する内容で、変更のあるプラグインの版が公開中の版より上か（旧構成は、HEAD から上がっているか）。見るのは索引で、`"compare":"all"` なら追跡しているファイルの作業中の内容 |
| `stop-check` | 公開の枝から分かれた後の commit と、作業中の変更について、同じこと |

終了コードは、0 が問題なし、1 が知らせることあり、2 が調べられなかったか失敗。2 は、確かめたことにならない。
配布物の形と、版を上げる要否の最終の判定は、これとは別の検査（`validate`・`check.mjs`）で行う（[native.md](native.md) の 3 節と 8 節）。

## Claude Code だけの設定

プロジェクトか利用者の設定にフックを足す依頼では、`settings.json` の既にある項目を壊さずに足す。プラグインに同梱するフックは、アダプターに書いて生成する。
