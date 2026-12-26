# 旧構成のプラグインのフック

`plugins/<名前>/` だけを持ち、`sources/<名前>/targets.json` が無いプラグインのフックを直す手順。
頼まれた範囲だけを直し、配置は変えない。`add-hook`・`build`・`validate` は使えない。新しい置き場へ移す依頼は `restructure-toolkit` へ渡す。

`sources/<名前>/` もあるなら、`plugins/<名前>/` は凍結中である。そちらは直さず、[プラグインのフック](plugin-hooks.md) の手順で正本を直す。

## 1. 置き場

| ファイル | 内容 |
|---|---|
| `adapters/claude-code.json` | Claude Code の登録。Claude Code 用の manifest の `hooks` に `./adapters/claude-code.json` と書く |
| `adapters/codex.json` | Codex の登録。Codex 用の manifest の `hooks` に `./adapters/codex.json` と書く |
| `references/scripts/hooks/*.sh` | 動かすスクリプト。Bash 4 以上と jq を使う |
| `hooks/hooks.json` | Claude Code だけのプラグインが使う、既定の置き場。Codex の manifest があるプラグインには置かない |

Claude Code と Codex の両方に登録があるときは、同じ判定を 1 つのスクリプトにまとめ、違うのは入出力だけにする。

## 2. 起動の行

旧構成の検査（`check.mjs`）は、次の形だけを通す。`<ルート変数>` は、[生成先ごとの表記](../../../references/notation.md) のフックの行にある、そのホストの変数。

| ホスト | 形 |
|---|---|
| Claude Code | `bash "<ルート変数>/references/scripts/hooks/<名前>.sh"`。先頭を `"$BASH"` か `"$BASH" -p` にした形も使える。どれも `"shell": "bash"` が要る |
| Codex | `bash "<ルート変数>/references/scripts/hooks/<名前>.sh"` だけ |

- 許可の確認より前に止める Claude Code の守りは、`"$BASH" -p` の形にする。PATH から `bash` を探さないので、開いたプロジェクトに置かれた偽の `bash` が動きにくい（ADR-035）。sh が bash でない Linux では起動できないので、動いていることを別に確かめる。
- `timeout` を必ず書く。イベントの名前は、[イベントとホストの違い](hook-events.md) の一覧にあるものだけを使う。
- Claude Code の登録を Codex へ、またはその逆へ、写して使わない。

## 3. 足す・直す

1. 登録とスクリプトの両方を読み、今のイベント・matcher・宛先・止めるかどうかを書き出す。
2. 同じイベントと matcher の登録があれば、置き換える・並べて足す・今あるものを直す・やめる、から選んでもらう。`--non-interactive` なら、書かずに止まる。
3. 頼まれた 1 件だけを変える。ほかの登録と、ファイルの改行・文字コードを保つ。
4. 通知を直すときは、届く経路に改める。終了コード 0 の標準エラー出力は、Claude Code では誰にも届かない。モデル宛は `additionalContext`、利用者宛は `systemMessage` にする。文面の決まりは新構成と同じ。
5. 版を上げる。旧構成は、変更をコミットするたびに上げ、2 つの manifest の版をそろえる。

止めるかどうかを変える、イベントを増やす、対象の道具を広げる変更は、動作の変更として利用者に示してから行う。

## 4. 確かめる

```sh
node "$CHECK" --root "$ROOT" --base "$BASE_SHA"
```

`CHECK` は [check.mjs](../../../scripts/native/check.mjs) の絶対パス。形の検査が通ったら、[発火と到達の確かめ方](verification.md) に従って発火させる。
