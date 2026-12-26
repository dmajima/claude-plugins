# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | Copilot CLI での行い方 |
|---|---|
| スキルを呼ぶ | `/<スキル名>` を使う。`/skills list` で、読み込まれたスキルを確かめる |
| コマンドの入口 | 無い。`extension <種別> <名前>` の形の依頼は、`native-toolkit` が種別を見て渡す。旧構成からの移行は `restructure-toolkit` |
| 利用者に尋ねる | 会話で尋ねる |
| 別の担当に委譲する | 登録された担当は無い。`agents/<役割>.md` の本文と、限った作業範囲を、許可された委譲の機能に渡す |

## 自動の通知は無い

編集のときの案内、commit の前の版の照合、応答の終わりの警告は、この配布物に含まれない。通知が届くことを実機で確かめるまで、登録を同梱しないためである。
拡張のファイルを変えたら、commit の前と作業の終わりに、手動で検査する（次の節）。

## 手動の検査

ほかの配布物の通知と同じ検査を、JSON を渡して動かす。`CLI` は [cli.mjs](../scripts/hooks/cli.mjs) の絶対パスで、対象のリポジトリの中で動かす。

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
