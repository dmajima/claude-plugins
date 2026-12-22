# 自著判定（Author Identity Resolution）

`pr-review` スキルが PR スレッド/コメントの **起票者（自著）** を判定するための共通ロジック。GitHub / クラウド Azure DevOps / オンプレ TFS で **形式が異なる** ため、本ファイルに集約する。

> **重要**: 自動 resolve / 自動 reply の対象を「自分が起票したスレッド」に限定するための判定基盤。**`displayName` での比較は禁止**（表示名は変更可能・一意性なし）。常に `uniqueName` / `login` / `id` 等の **一意識別子** を使う。

---

## 1. 共通方針（必須）

すべてのホストで以下を遵守する:

| 原則 | 内容 |
|------|------|
| **使用フィールド** | `uniqueName`（Azure DevOps）、`login`（GitHub）、または `id`（GUID） |
| **使用禁止** | `displayName`（表示名は変更可能・一意性なし） |
| **大文字小文字** | `tolower` 正規化して比較（`tr '[:upper:]' '[:lower:]'`） |
| **空文字ガード（必須）** | 認証ユーザー名 or スレッド作者の値が空文字の場合は **判定スキップ → 未解決として保守的に残す**。両方空で `[ "" = "" ]` が真になる誤一致を防ぐ |
| **失敗時の挙動** | 判定不能なら自動操作（resolve / fixed / status 変更）を一切行わない |

---

## 2. オンプレ TFS Server / NTLM 認証（`uniqueName` の 3 形式に対応）

NTLM 認証では `comments[0].author.uniqueName` の形式が複数あり得るため、3 形式すべてに対応する:

| 形式 | 例 | username 抽出 |
|------|------|-------------|
| `DOMAIN\username` | `CONTOSO\jdoe` | `${val##*\\}` |
| `username@domain.com`（UPN 形式） | `jdoe@contoso.example.com` | `${val%%@*}` |
| `username` 単体 | `jdoe` | そのまま |

[自著判定](../../../references/scripts/comments/check-author.mjs) の入力は connector が照合した `current_user` と先頭コメントの `author` を含む一時 JSON。両方とも `uniqueName` を使い、同一の認証ドメインに属することを事前確認する。片側だけドメインが省略された場合は、この確認を終えたときだけ `same_domain: true` を加える。ドメイン不明や異なる場合はユーザー名だけで判定しない。戻り値 0 は一致、1 は不一致、2 は入力不備。0 以外はすべて未解決のままとする。認証値を含めず、確認後は一時ファイルを破棄する。

```bash
node "$PACKAGE_DIR/references/scripts/comments/check-author.mjs" ntlm < "$IDENTITY_FILE"
```

> NTLM の `displayName` は人間が変更可能。常に `uniqueName` を使い、空文字ガードを通す。

---

## 3. クラウド Azure DevOps / MS アカウント（UPN 形式）

クラウドでは `comments[0].author.uniqueName` は **UPN 形式（`user@example.com`）固定**。`az account show --query user.name -o tsv` の値と **大文字小文字を無視して** 比較する。

上記と同じ入力形式で、両者の完全な `uniqueName` を比較する。

```bash
node "$PACKAGE_DIR/references/scripts/comments/check-author.mjs" azure < "$IDENTITY_FILE"
```

---

## 4. GitHub（`login` フィールド）

GitHub では `comments[0].author.login`（GraphQL）または `user.login`（REST）を使う。`connector:github` に同じ接続の認証済み利用者の `login` を確認し、その値と比較する。取得不能・接続の取り違えがあれば自著判定を保留し、状態を変更しない。GitHub の login は大文字小文字を保持するが、ユニーク性は **大文字小文字無視で保証** されるため `tolower` 正規化を行う。

上記と同じ入力形式で、両者の `login` を比較する。

```bash
node "$PACKAGE_DIR/references/scripts/comments/check-author.mjs" github < "$IDENTITY_FILE"
```

---

## 5. 共通の禁止事項

- `displayName` での比較（表示名変更可能・一意性なし・なりすまし可能）
- 空文字ガードなしの一致判定（両方空で `[ "" = "" ]` が真になる誤一致）
- 大文字小文字を無視せずに比較（`Jdoe` と `jdoe` を別人扱いする誤判定）
- NTLM の 3 形式（`DOMAIN\user` / `user@domain` / `user`）のうち 1 形式しか考慮しない実装

---

## 6. 関連リファレンス

- `pr-review/references/comment-status.md` — 自著限定の安全方針（セクション 0.2）
- `pr-review/references/azure-devops-tfs-ntlm.md` — NTLM の認証セットアップ + reply API
- `pr-review/references/azure-devops-cloud.md` — クラウド ADO の認証セットアップ + API
- `pr-review/references/github.md` — GitHub PR 操作の詳細
