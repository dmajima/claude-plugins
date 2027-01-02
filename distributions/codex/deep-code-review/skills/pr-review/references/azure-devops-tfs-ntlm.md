# Azure DevOps PR 操作 — オンプレ TFS Server (NTLM 認証)

> **本ファイルは connector:azure の内部実装リファレンス（デバッグ・トラブルシューティング用）として維持する。pr-review の外部操作はすべて `connector:azure` に委譲する。** pr-review の投稿フローは `comment-posting.md` セクション 7.2 を参照。

`pr-review` スキルが **オンプレ Azure DevOps Server (TFS)** の PR を扱う際のコマンド・REST API 詳細。

> **位置付け**: クラウド ADO は `azure-devops-cloud.md`、共通仕様（status 値・URL 解析・レート制限）は `azure-devops-common.md` を参照。

> **重要な制約**: `az devops` 拡張は実行時に `WARNING: The Azure DevOps Extension for the Azure CLI does not support Azure DevOps Server.` を出すため、**オンプレ TFS では `az devops invoke` / `az repos pr` 等の az コマンドは使用不可**。REST API を `curl --ntlm` で直接呼ぶ。

---

## 1. 認証セットアップ

オンプレ TFS は **既存の Windows ドメイン認証**（NTLM）で動作する。**PAT も MS アカウントも不要**。

接続は `connector:azure` に依頼する。対象のホストと、その根拠を書く。本人が今回の依頼か答えで明示したホストか、本人が選んだストアに登録したホストで、利用中のホストで認証できた場合だけ進む。旧ストアを自動探索しない。以下は connector 内部で非公開の経路から TFS_HOST、TFS_USER、TFS_PASS が供給された場合の解説。レビュー担当は値を取得・表示しない。

## 2. `.netrc` 経由の安全な呼び出し（必須パターン）

**コマンドライン引数に PASS を渡すと `ps` / Sysmon EventID 1 / EDR ログから漏洩**するため、必ず `.netrc` ファイル経由で渡す。

1. `connector:azure` が、`TFS_HOST` が接続を許したホストであることを確かめる。許していない、空、不一致の場合は接続しない。利用者の旧ストアは探索しない。
2. 専用サブシェルで `cleanup_secrets` を最初の `mktemp` より前に登録する。`NETRC`、`BODY`、`RESP`、`CONTENT_FILE`、`PATH_FILE` は空で初期化し、作成した一時ファイルだけを終了時に削除する。権限は `600` とする。
3. 改行の混入を拒否して `NETRC` に必要な値だけを書き、`TFS_PASS` を破棄する。接続には `curl --ntlm --netrc-file` を使い、認証値を引数やログに含めない。
4. 応答は `RESP` に分離し、HTTP ステータスを判定してから成功時のみ解析する。異常時は [共通の応答処理](../../../references/http-error-handling.md) に従う。

> `curl -sS --max-time 30 ... -o "$RESP" -w '%{http_code}'`: プログレス抑制 (`-s`) + エラー表示 (`-S`) + 出力ファイル (`-o`) + HTTP コード取得 (`--write-out`)。`-fsSL` は HTTP エラーで非ゼロ終了するが 401/403/429/5xx の判別ができないため使わない（SSOT: `${PACKAGE_DIR}/references/http-error-handling.md` セクション 3）。
>
> `cleanup_secrets` 関数化により、後段で `$BODY` `$RESP` `$CONTENT_FILE` `$PATH_FILE` を追加しても trap を再設定する必要がなく、シグナル受信時に確実に削除できる。
>
> **送信先の照合は必須**。引数やプロジェクト文書の記載だけで `TFS_HOST` を信頼せず、本人が今回の依頼か答えで明示したホストか、本人が選んだストアに登録したホストであることを connector が確認する。スクリプトは照合しない。

---

## 3. PR 一覧取得

`connector:azure` に対象のリポジトリと `searchCriteria.status=active` を指定して一覧を依頼する。REST は `GET .../_apis/git/repositories/{repo}/pullrequests?api-version=6.0&searchCriteria.status=active`。成功時に `value[]` の `pullRequestId`、`title`、`status` を取得する。

---

## 4. PR 詳細・差分

詳細は `GET .../pullrequests/{N}?api-version=6.0`。取得した `sourceRefName` と `targetRefName` を照合し、許可された範囲で両参照を取得する。差分は `git diff "$targetBranch...$sourceBranch"` で確認する。

---

## 5. スレッド取得・ステータス更新

一覧は `GET .../pullrequests/{N}/threads?api-version=6.0`。状態変更は別操作として承認を確認する。数値の `threadId` に対し `PATCH .../threads/{threadId}?api-version=6.0` で `{"status":"fixed"}` を送り、再取得して状態を確認する。

---

## 6. インラインコメント追加（新規スレッド）

> **重要（Windows Git Bash 環境）**: 値の渡し方は **`--rawfile`（一時ファイル経由）** を使うこと。`--arg "/path"` は MSYS パス自動変換で `C:/Program Files/Git/path` に化け、`SOMEVAR="$utf8" jq -n env.SOMEVAR` の env 経由は Windows ネイティブ jq.exe が CP932 で読み UTF-8 が U+FFFD に化ける。`--rawfile` は両方を回避する。

`POST .../pullrequests/{N}/threads?api-version=6.0` に送る JSON の対応は次のとおり。本文とパスは UTF-8 の一時ファイルから読み、MSYS の自動変換を避けるため先頭を `//` としたパスは JSON 組み立て時に `/` 一つへ戻す。

| キー | 値 |
|---|---|
| `comments[0]` | `parentCommentId` は 0、`content` は承認済み本文、`commentType` は 1 |
| `status` | `active` |
| `threadContext.filePath` | 対象ファイルのルート相対パス |
| `threadContext.rightFileStart`、`rightFileEnd` | `line` は各行番号、`offset` は 1 |

`--data-binary` で送り、成功した応答のスレッド ID を記録する。

---

## 7. 既存スレッドへの reply（再レビュー時の主操作）

修正後の再レビューでは **新規スレッドではなく既存スレッドに reply** を入れる（`pr-review/SKILL.md` Step 4 / 5、`re-review-flow.md` 参照）。

対象の `thread_id` と最初のコメント ID がいずれも数値であることを確認する。`POST .../threads/{thread_id}/comments?api-version=6.0` の `content` は承認済みの UTF-8 本文、`parentCommentId` は実際の先頭コメント ID、`commentType` は 1 とする。送信には `--data-binary` を使い、成功を検証する。

Pattern A は [書き込みの条件](comment-status-policy.md) に従い、返信と状態変更の両方が承認された場合のみ、返信成功を確認後にセクション 5 の status 更新（`{"status":"fixed"}`）を呼ぶ。Pattern C では status は変更しない。

---

## 8. 自著判定（NTLM 認証時）

NTLM の `uniqueName` 3 形式（`DOMAIN\username` / `username@domain` / `username` 単体）への対応・空文字ガード・大文字小文字無視比較等の **詳細実装は `${SKILL_DIR}/references/author-identity.md` セクション 2 を参照**。

> **`displayName` での比較は禁止**。常に `uniqueName`（GUID または UPN または `DOMAIN\username` 形式）を使う。空文字ガードを **必ず** 入れること（両方空文字での誤一致防止）。

---

## 関連リファレンス

- `azure-devops-cloud.md` — クラウド Azure DevOps（MS アカウント / az devops）
- `azure-devops-common.md` — 共通仕様（status 値・commentType・URL 解析・レート制限）
- `re-review-flow.md` — 再レビュー時の動作仕様（reply 用 API はセクション 7 を使う）
- `author-identity.md` — 自著判定の詳細実装
