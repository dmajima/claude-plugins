# Case 48: 道具を使う直前の検出 — Grep / Glob で認証情報系ファイルを検索 → trigger

## 入力

| 項目 | 値 |
|-----|---|
| トリガー | 道具を使う直前（`tool-check`） |
| フックへの入力（道具の部分） 例 1 | `{"tool_name":"Grep","tool_input":{"pattern":"API_KEY","path":"/repo/.env"}}` |
| フックへの入力（道具の部分） 例 2 | `{"tool_name":"Glob","tool_input":{"pattern":"**/*.pem"}}` |
| フックへの入力（道具の部分） 例 3 | `{"tool_name":"Glob","tool_input":{"pattern":"**/{.env,*.pem}"}}` |
| 既存状態 | 任意 |

## 期待動作

### Phase 1: フックの起動とツール種別判定

- フックの登録の matcher が `Grep` / `Glob` を含むため、フックが起動する
- `tool_name` → `Grep` / `Glob` の分岐に入る

### Phase 2: 検索対象の判定

- Grep は `path` と `glob`、Glob は `path` と `pattern` を、ファイル系ツールと同じ規則で判定する（`searchCode`。波括弧を展開した候補ごとに `fileCode` で判定する）
- 例 1: `path` が `.env` → 語句は `Grep で環境変数定義ファイルを操作`
- 例 2: `pattern` の末尾が `*.pem`（ワイルドカード付きの拡張子）→ 語句は `Glob で秘密鍵 / 証明書らしい拡張子のファイルを操作`
- 例 3: 波括弧を展開した `**/.env` と `**/*.pem` のうち、先に判定した `**/.env` が該当する → 語句は `Glob で環境変数定義ファイルを操作`

### Phase 3: Claude へ通知

- `additionalContext` で全マスクと未承認時の停止を案内する。通知だけで保管先を調べたり、保存・適用を行ったりしない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| Hook stdout | `hookSpecificOutput.additionalContext` に上記の理由文を含む JSON |
| 終了コード | 0 |

## 分岐の根拠

Grep は該当したファイルの内容（`.env` の値等）を出力できるため、Read と同じく認証情報系ファイルへの操作として扱う。
Glob はファイル名の一覧だけを返すが、認証情報系ファイルを探す操作として同じ規則で通知する。
`**/.env*` / `**/credentials*.json` のようなワイルドカードは、ワイルドカードを除いた名前で判定する。
波括弧（`*.{pem,key}`）は展開しないと名前の規則に一致しないため、展開してから判定する（候補が 64 個を超えるパターンは判定を打ち切って通知する）。
`~/.aws/*` / `**/.kube/**` のように特殊ディレクトリの配下をワイルドカードだけで指すものも対象にする。
名前で判定できないワイルドカード（`.e[n]v` / `cred*` 等）は、認証情報系ファイルの代表的な名前と逆向きに照合する（`*.json` のように、どこにでもある名前にも一致する広いパターンは対象外）。
Grep の `pattern` は検索する正規表現であり、ファイルを指さないため判定しない。

## 関連ケース

- `case-21_pretooluse_read_env_trigger.md`（同じファイルを Read ツールで読むケース）
- `case-49_pretooluse_grep_glob_noop.md`（対比：no-op のケース）
