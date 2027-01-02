# ホスト別の補足（Codex）

共通の手順のうち、Codex で読み替えることだけを書く。

| 共通の手順の言い方 | Codex での行い方 |
|---|---|
| スキルの呼び方 | `$meeting-minutes:<スキル名>` を使う。外部取得を頼む相手は `$connector:ailead` |
| 通し手順の入口 | コマンドの入口は無い。`$meeting-minutes:minutes-composer minutes-md`（Word は `minutes-docx`）に、入力と作業 ID を続ける |
| 利用者への質問 | 質問の機能があればそれを使い、無ければ会話で尋ねる |
| 作成者から独立した担当 | 許可された委譲の機能で、作成の会話を引き継がない新しい担当を起こし、`minutes-reviewer` の手順に従わせる。使えなければ、独立査読は未実施とする |
| シェルの選び方 | Windows では PowerShell が使われる。`.sh` を動かすときは、Git の導入先にある `bin\bash.exe` を絶対パスで起こす |
