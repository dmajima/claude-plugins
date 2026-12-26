# ホスト別の補足（Claude Code）

共通の手順のうち、Claude Code で読み替えることだけを書く。

| 共通の手順の言い方 | Claude Code での行い方 |
|---|---|
| 利用中のホスト（`--host` の値） | `claude` |
| ほかのスキルへ渡す | Skill ツールで `credentials-manager:<スキル名>` を起動し、`args` に操作名と公開できる別名だけを渡す。利用者は `/credentials-manager:<スキル名>` と入力できる |
| 対話メニュー | `/credentials-manager:manage [list\|add\|update\|delete\|repair] [公開可能な別名]` |
| 選択画面で確認する | 選択肢が 2〜4 個に決まるなら AskUserQuestion、そうでなければ会話で尋ねる。どちらでも、値は入力させない |
| シェル | Windows では Git Bash で動かす。Git Bash の無い Windows は対象外 |

## 自動の通知

次の 3 つを、実行を止めずに Claude に知らせる。見つけるものと、見つけられないものは [検出する範囲](detection.md) にある。

| 機能 | いつ | 知らせること |
|---|---|---|
| `start-notice` | セッションの開始 | 認証情報の扱い方。検出の部品が欠けていれば、そのこと |
| `prompt-check` | 利用者の入力 | 入力に、秘密値の形をした文字列があること |
| `tool-check` | 道具を使う直前。Claude が読むのは、その道具が動いた後 | 呼び出しが、認証情報を扱い得ること |

- `[credentials-manager:<機能>]` で始まる知らせは、操作の分類だけを伝える。値・パス・ファイル名は含まれない。
- `[credentials-manager:tool-check] 未検査（<理由コード>）` は、調べられなかったことを表す。見つからなかったこととは違うので、対象と許可を自分で確かめる。
- 知らせを受けても、認証情報を探さず、保存も適用もしない。

## 規則のひな形を置く

利用者が、[ひな形](templates/rules/security/)（`credentials-management.md`）の内容と置く先を確かめて頼んだときだけ行う。`SCRIPT` は [install-rule-template.mjs](../scripts/rules/install-rule-template.mjs) の絶対パス。

```sh
node "$SCRIPT" --apply user
node "$SCRIPT" --apply project --project "<プロジェクトのルート>"
```

| 置く先 | 場所 |
|---|---|
| `user` | 利用者の設定ディレクトリ（`CLAUDE_CONFIG_DIR`、無ければホームの `.claude`）の `rules/security/` |
| `project` | プロジェクトの `.claude/rules/security/`。`--project` には、既にあるフォルダを書く。相対で書くと、命令を動かした場所から決まる。省くと `CLAUDE_PROJECT_DIR` を使う |

既にあるファイルは変えない。設定ファイルへの参照も足さない。経路にリンクがあれば、置かずに止まる。
