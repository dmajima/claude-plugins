# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| スキルを呼ぶ | `$extension-toolkit:<スキル名>` を使う |
| コマンドの入口 | 無い。`extension <種別> <名前>` の形の依頼は、`native-toolkit` が種別を見て渡す。旧構成からの移行は `restructure-toolkit` |
| 利用者に尋ねる | 質問の機能があればそれを使い、無ければ会話で尋ねる |
| 別の担当に委譲する | 登録された担当は無い。`agents/<役割>.md` の本文と、限った作業範囲を、許可された委譲の機能に渡す |
| シェル | Windows では PowerShell が使われる。`.sh` を動かすときは、Git の導入先にある `bin\bash.exe` を絶対パスで起こす |

## 自動の通知

次の 3 つを、実行を止めずに知らせる。導入・更新の後は、`/hooks` で内容を確かめて承認するまで動かない。その間は、同じことを手動で検査する（次の節）。

| 機能 | いつ | 宛先 |
|---|---|---|
| `edit-advice` | `apply_patch` で拡張のファイルを編集する直前 | モデル |
| `commit-check` | commit の直前 | モデル |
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

PowerShell から英数字のほかを含むパスを渡すときは、JSON を UTF-8 のファイルに書き、`node "$CLI" --input <ファイル>` で渡す。
