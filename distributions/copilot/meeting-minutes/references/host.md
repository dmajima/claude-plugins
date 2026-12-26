# ホスト別の補足（GitHub Copilot CLI）

共通の手順のうち、GitHub Copilot CLI で読み替えることだけを書く。

| 共通の手順の言い方 | GitHub Copilot CLI での行い方 |
|---|---|
| スキルの呼び方 | `/<スキル名>` を使う。`/skills list` で、読み込まれたスキルを確かめる。外部取得を頼む相手は、`connector` の `/ailead` |
| 通し手順の入口 | コマンドの入口は無い。`/minutes-composer minutes-md`（Word は `minutes-docx`）に、入力と作業 ID を続ける |
| 利用者への質問 | 会話で尋ねる |
| 作成者から独立した担当 | 許可された委譲の機能で、作成の会話を引き継がない新しい担当を起こし、`minutes-reviewer` の手順に従わせる。使えなければ、独立査読は未実施とする |
| シェルの選び方 | `.sh` は Bash で動かす。Windows では、Git の導入先にある `bin\bash.exe` を絶対パスで起こす |
