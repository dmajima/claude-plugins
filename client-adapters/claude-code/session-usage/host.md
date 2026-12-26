# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| 記録のホスト | `--host claude` |
| 現在のセッション | `--session-id` を省くと、環境変数 `CLAUDE_CODE_SESSION_ID` のセッションになる。無ければ、ID を利用者に確かめる |
| ホストの選択 UI | AskUserQuestion で「クリップボードへコピー」「再集計」「終了」を示す |
| コマンドの入口 | `/session-usage:session-usage [セッション ID]` |
