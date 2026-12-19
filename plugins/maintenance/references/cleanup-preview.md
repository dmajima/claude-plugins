# 共通の整理手順

対象ルートに `.agent/project.md` がある場合は関連規約を先に確認する。利用者が明示したルートを優先する。未指定なら対象プロジェクトの作業ディレクトリで起動し、Git が返す worktree ルートを使用する。Git 外では `--root` が必要。配布元やインストール先を作業ルートにしない。

## 実行例

`SCRIPT` はこの文書から相対の [cleanup-preview.mjs](scripts/cleanup/cleanup-preview.mjs) を解決した絶対パス。Node.js 22 以上を使う。

```sh
node "$SCRIPT" --root "$ROOT" --days 30 --keep-recent 0 --dry-run
```

常に読み取り専用。日数の既定値は 30、追加の保持件数は 0。いずれも 0 以上 8 桁以内の整数を指定する。`--yes`、`--apply`、`--scope` は受け付けない。

## 判定

- `.agent/.local/work/` の直下で、有効な日付、01〜99 の番号、英数字や日本語で始まるトピックを持つ `yyyyMMdd_nn_topic` 形式だけを扱う。作業領域がないときは空の結果を返し、作成しない。ルートや作業領域のリンク・ジャンクションはエラーで停止する。
- タスク直下にリンク、ロック、競合下書きがある場合は保護する。子ディレクトリ内を再帰走査しない。`progress.md` が欠落、読み取り不能、不正 UTF-8、ハードリンク、1 MiB 超の場合も保護する。
- `progress.md` 内でコードフェンスの外にある最後の状態行が `- 状態　完了` の場合だけ候補にできる。`進行中`、`保留`、`引き継ぎ待ち`、旧形式や状態不明のタスクは残す。
- `progress.md` の更新時刻が指定日数より古い場合だけを検討し、最低でも直近 5 分以内は保護する。`--keep-recent N` は該当候補の新しい順に N 件を追加保護する。

## 出力

JSON の `candidates` に候補名、`protected` に名前と理由を返す。`dryRun` は常に true。`active` は進行中、`paused` は保留、`handoff` は引き継ぎ待ち、`unknown-status` は状態不明、`recent` は更新日時による保護、`keep-recent` は追加の保持枠。`lock-or-draft` はロックや競合原稿、`missing-progress` は進捗なし、`unsafe-path`、`unsafe-progress`、`unreadable` はパスや進捗を安全に確認できない場合を表す。

## 整理の閾値と cleanup-config

Claude Code は `/maintenance:cleanup-config`、両ホストとも `cleanup-workspace` の後に `cleanup-config` を渡せる。設定を使う依頼がなければ上記の既定値で判定し、設定を読まない。

- 案件内で Git 管理から除外され未追跡の `.agent/.local/` があるとき、[cleanup-config.mjs](scripts/cleanup/cleanup-config.mjs) に `--root "<案件ルート>" --show` を渡す。設定先は同じフォルダの `cleanup-config.json`。明示的に「保存した閾値で確認」と言われた場合は表示された `days`、`keep-recent`、`active-session-minutes` を上記のプレビューに同名の引数で渡す。保護時間の下限は 5 分。
- 変更の依頼は `--show` に代えて `--set-days N`、`--set-keep-recent N`、`--set-active-session-minutes N` を指定する。初期化は `--reset` を単独で使う。現在値と次の値を提示し、利用者の明示承認後に同じ引数に `--apply <digest>` を加える。不明な対象、未確認の変更、無効な値は拒否する。
- 共通設定の対象は現在のプロジェクトだけ。旧設定を名指しした依頼だけは両ホストで [旧配置の設定手順](hosts/claude-code.md) を参照する。旧操作と共通作業領域の操作を混ぜない。
