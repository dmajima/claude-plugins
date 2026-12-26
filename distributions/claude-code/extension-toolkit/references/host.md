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

次の 3 つを、実行を止めずに知らせる。通知が無くても、手動の検査（`check.mjs`・`validate`）は同じ内容を確かめられる。

| 機能 | いつ | 宛先 |
|---|---|---|
| `edit-advice` | 拡張のファイルを編集する直前 | Claude。道具の結果と一緒に届く |
| `commit-check` | commit の直前 | Claude。道具の結果と一緒に届く |
| `stop-check` | 応答の終わり | 利用者の画面 |

`[extension-toolkit:<機能>]` で始まる知らせは、変更の種類と件数だけを伝える。パスは含まれないので、`git status` で対象を確かめてから直す。

## Claude Code だけの設定

プロジェクトか利用者の設定にフックを足す依頼では、`settings.json` の既にある項目を壊さずに足す。プラグインに同梱するフックは、アダプターに書いて生成する。
