# 共通の整理手順

対象ルートに `.agent/project.md` がある場合は関連規約を先に確認する。利用者が明示したルートを優先する。未指定なら対象プロジェクトの作業ディレクトリで起動し、Git が返す worktree ルートを使用する。Git の外では、指定が無ければ、今のフォルダを `--root` に渡す（リンクを通らない実際の絶対パスにする）。今のフォルダがホームそのものなら、渡さずに、対象を尋ねる。作業 ID は使わないので、コミットの無いリポジトリでも、ブランチの上にいない状態でも、手順は変わらない。配布元やインストール先を作業ルートにしない。

## 実行例

`SCRIPT` はこの文書から相対の [cleanup-preview.mjs](../scripts/cleanup/cleanup-preview.mjs) を解決した絶対パス。Node.js 24 以上を使う。使えなければ、整理の候補も閾値も確かめられない。フォルダの名前や日付から候補を推測せず、行えないことと要るものを伝えて終わる。

```sh
node "$SCRIPT" --root "$ROOT" --days 30 --keep-recent 0 --dry-run
```

常に読み取り専用。日数の既定値は 30、追加の保持件数は 0。いずれも 0 以上 8 桁以内の整数を指定する。`--yes`、`--apply`、`--scope` は受け付けない。

## 判定

- `.agent/.local/work/` の直下で、有効な日付、01〜99 の番号、英数字や日本語で始まるトピックを持つ `yyyyMMdd_nn_topic` 形式だけを扱う。作業領域がないときは空の結果を返し、作成しない。ルートや作業領域のリンク・ジャンクションはエラーで停止する。
- タスク直下にリンク、ロック（`progress.md.lock` など。所有者の記録の有無は問わない）、競合下書きがある場合は保護する。子ディレクトリ内を再帰走査しない。`progress.md` が欠落、読み取り不能、不正 UTF-8、ハードリンク、1 MiB 超の場合も保護する。
- `progress.md` 内でコードフェンスの外にある最後の状態行が `- 状態　完了` の場合だけ候補にできる。`進行中`、`保留`、`引き継ぎ待ち`、旧形式や状態不明のタスクは残す。状態の書き方と読み方は、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) が書く `progress.md` と同じ。
- `progress.md` の更新時刻が指定日数より古い場合だけを検討し、最低でも直近 5 分以内は保護する。`--keep-recent N` は該当候補の新しい順に N 件を追加保護する。

## 出力

JSON の `candidates` に候補名、`protected` に名前と理由を返す。`dryRun` は常に true。`active` は進行中、`paused` は保留、`handoff` は引き継ぎ待ち、`unknown-status` は状態不明、`recent` は更新日時による保護、`keep-recent` は追加の保持枠。`lock-or-draft` はロックや競合原稿、`missing-progress` は進捗なし、`unsafe-path`、`unsafe-progress`、`unreadable` はパスや進捗を安全に確認できない場合を表す。

## 整理の閾値と cleanup-config

`cleanup-workspace` に続けて `cleanup-config` が明示されたときに使う。設定を使う依頼がなければ上記の既定値で判定し、設定を読まない。

- 案件に `.agent/.local/` が無ければ（Git の外では、ふつう無い）、整理の対象も、保存した閾値も無い。フォルダを作らず、そのことと既定の閾値を伝えて終わる。あれば、[cleanup-config.mjs](../scripts/cleanup/cleanup-config.mjs) に `--root "<案件ルート>" --show` を渡す。設定先は同じフォルダの `cleanup-config.json`。表示に確認は要らない。明示的に「保存した閾値で確認」と言われた場合は表示された `days`、`keep-recent`、`active-session-minutes` を上記のプレビューに同名の引数で渡す。保護時間の下限は 5 分。
- 変更の依頼は `--show` に代えて `--set-days N`、`--set-keep-recent N`、`--set-active-session-minutes N` を指定する。初期化は `--reset` を単独で使う。現在値と次の値を提示し、利用者の明示承認後に同じ引数に `--apply <digest>` を加える。不明な対象、未確認の変更、無効な値は拒否する。
- `LOCKED` で止まったら、ほかの変更が動いていないことを利用者に確かめる。途中で終わった変更の跡なら、承認を得てから `.agent/.local/cleanup-config.json.lock`（空のフォルダ）を消して、プレビューからやり直す。
- 共通設定の対象は現在のプロジェクトだけ。旧配置（Claude Code の利用者の設定の場所の `.local/plugins/maintenance/`）にある整理設定は、読み書きせず、判定にも使わない。名指しされたら、そのことを伝え、同じ値が要るなら、上の操作で今の案件の閾値にする。

### Git の除外の設定に入っていないとき

結果の `ignored` は、`.agent/.local/` と、その中の `cleanup-config.json` の両方が、Git の除外の設定に入っているかを表す。`false` でも止めない。Git の外では `null` になる。除外の設定が無いので、尋ねずに続ける。

| 操作 | `ignored` が `false` のとき |
|---|---|
| 表示（`--show`） | 尋ねずに、そのまま続ける |
| 変更・初期化 | 変更の承認と一緒に、`.gitignore` に `/.agent/.local/` の 1 行を足すかを利用者に確かめる。`--apply` に、答えを `--gitignore add` か `--gitignore skip` で添える。断られても変更は続け、同じ会話では、もう尋ねない |

足す行は、プレビューでは `--gitignore add` を付けたときの `gitignoreAppend` に、適用の後は同じ項目に出る（既にあれば `null`）。
追跡済みのファイル、経路のリンク、入れ子の Git リポジトリがあると、終了コード 1 で止まり、標準エラー出力の先頭に理由コード（`TRACKED_FILES`・`LINKED_PATH` など）が出る。中身を読まずに、理由を利用者に伝える。コードごとの進め方は、[作業 ID と進捗の手順](../scripts/_shared/work/guide.md) の 5 節にある。閾値を読み書きできなくても、候補の確認は、日数や件数をプレビューの引数に直に渡せば続けられる。
