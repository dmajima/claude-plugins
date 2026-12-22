# シークレットスキャン仕様

公開対象プラグインにシークレット（API キー・トークン・秘密鍵・`.env` 等）が混入していないかを `git add` 前に検査する仕組み。`marketplace-publish` の「2. プラグイン実体検証」フェーズで **必須** の検査として実行する。

## 設計方針

- **fail-closed**: 検出時は公開フローを中断し、ユーザの明示的な対応を待つ
- **二重検査**: ファイル名パターンと内容パターンの両方を実施
- **過検出許容**: 誤検出よりも漏れを許さない（false positive はユーザ確認で除外可能）
- **スコープ限定**: スキャン対象は承認されたコミット対象全体。カタログ・ルート README を含め、新規本体があれば対象の各ファイルも調べる。ステージ済みの内容も確認する。承認外の変更があれば処理を止める

## 1. ファイル名パターン

以下のパターンに合致するファイルを検出する。

| パターン | 例 |
|---------|-----|
| `*.env` / `.env*` | `.env`, `.env.local`, `production.env` |
| `*.pem` | `private.pem`, `cert.pem` |
| `*.key` | `id_rsa`, `aws.key`, `*.private.key` |
| `id_rsa` / `id_dsa` / `id_ecdsa` / `id_ed25519` | SSH 秘密鍵 |
| `credentials.json` / `credentials.yaml` | クラウド認証情報 |
| `secrets.json` / `secrets.yaml` / `secrets.yml` | アプリ秘匿設定 |
| `*.p12` / `*.pfx` | PKCS#12 証明書 |
| `*.kdbx` | KeePass DB |
| `.netrc` / `_netrc` | HTTP 認証情報 |
| `.htpasswd` / `*.htpasswd` | Apache 認証ファイル |
| `*.secret` / `*-secret` | 一般的なシークレット命名 |
| `.aws/credentials` / `.azure/credentials` | クラウド認証情報 |

### 除外（false positive 抑制）

- `*.example` / `*.sample` / `*.template` サフィックスは除外
- 説明資料も検査する。意図的な例示は内容を転載せず、根拠を確認して分類する。

## 2. 内容パターン

各テキストファイル（バイナリ除く）の中身を以下の正規表現で検査する。

| 種別 | 正規表現 |
|-----|---------|
| AWS アクセスキー ID | `AKIA[0-9A-Z]{16}` |
| AWS シークレットアクセスキー | `aws_secret_access_key\s*=\s*["']?[A-Za-z0-9/+=]{40}["']?` |
| GitHub Personal Access Token | `ghp_[A-Za-z0-9]{36}` |
| GitHub OAuth Token | `gho_[A-Za-z0-9]{36}` |
| GitHub User-to-server Token | `ghu_[A-Za-z0-9]{36}` |
| GitHub Server-to-server Token | `ghs_[A-Za-z0-9]{36}` |
| GitHub Refresh Token | `ghr_[A-Za-z0-9]{36}` |
| Slack Token | `xox[baprs]-[0-9A-Za-z-]{10,}` |
| Google API Key | `AIza[0-9A-Za-z\-_]{35}` |
| Stripe Secret Key | `sk_live_[0-9a-zA-Z]{24,}` |
| Stripe Restricted Key | `rk_(live\|test)_[0-9a-zA-Z]{24,}` |
| Anthropic API Key | `sk-ant-(api\d+-)?[A-Za-z0-9\-_]{20,}` |
| OpenAI API Key（legacy） | `sk-(?!proj-)(?!svcacct-)(?!ant-)[A-Za-z0-9]{48}` |
| OpenAI Project Key | `sk-proj-[A-Za-z0-9_-]{20,}` |
| OpenAI Service Account Key | `sk-svcacct-[A-Za-z0-9_-]{20,}` |
| GCP Private Key ID | `"private_key_id"\s*:\s*"[a-f0-9]{40}"` |
| 秘密鍵（PEM ヘッダー） | `-----BEGIN (RSA \|EC \|OPENSSH \|DSA \|PGP \|)PRIVATE KEY-----` |
| Generic Bearer Token | `Bearer\s+[A-Za-z0-9\-_=]{20,}` |
| Generic Password 代入（クォート任意、16+ 高エントロピー要件）| `(?i)(password\|passwd\|secret\|api[-_]?key)\s*[:=]\s*["']?[A-Za-z0-9+/=_\-\.]{16,}["']?` |
| JWT | `eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+` |
| Azure Storage Key | `DefaultEndpointsProtocol=https;AccountName=[A-Za-z0-9]+;AccountKey=[A-Za-z0-9+/=]+` |
| Azure SAS Token | `sig=[A-Za-z0-9%]{20,}(&\|$)` |

## 3. 検出時の動作（fail-closed）

検出された場合、`marketplace-publish` は **公開フローを中断** し、以下のメッセージをユーザに提示する:

```text
シークレット混入の疑いを検出しました。公開フローを中断します。

検出ファイル:
- {ファイルパス} — {検出理由（パターン名）}
- ...

どう対応しますか？
1. 該当ファイルを削除/移動してから再実行
2. .gitignore に追加してから再実行
3. 誤検出として続行（ユーザ責任で実行、再確認を要求）
4. キャンセル
```

選択肢の提示は `質問機能`（[`../../../references/guides/user-interaction.md`](../../../references/guides/user-interaction.md)）を用いる。
「3. 誤検出として続行」は二重確認（"本当に公開してよいか？" の追加質問）を必ず行う。

### 非対話・フルオート併用時の特例（fail-closed 強化）

`--non-interactive` または `--full-auto` で対話確認が成立しない環境では、選択肢 3「誤検出として続行」を **提供しない**。検出時は常に exit 1（公開中断）とし、利用者が対話モードで再実行するか、選択肢 1（削除）/ 選択肢 2（gitignore 追加）の事前準備を行ってから再実行する必要がある。

| モード | 選択肢 1（削除） | 選択肢 2（gitignore） | 選択肢 3（続行） | 選択肢 4（キャンセル） |
|-------|-----------------|--------------------|----------------|--------------------|
| 対話モード | 提供 | 提供 | 提供（二重確認） | 提供 |
| 非対話 + フルオート | 案内のみ（再実行待ち） | 案内のみ（再実行待ち） | **不可（fail-closed）** | 案内のみ |

## 4. 実行手順

[extension-review の手順](../../extension-review/references/automated-checks.md) に従い、[同梱検査器](../../extension-review/references/scripts/checks/run_checks.py) を対象プラグインのルートで実行する。`check_secrets` がファイル名とテキストを検査する。公開物に含まれる tests、evals、templates も走査する。ファイル名の除外は内容に適用しない。

終了値、JSON と検査状態を確認し、検査失敗・読取不能・機密情報候補があれば公開を保留する。報告には検出箇所と分類のみを使い、値やその接頭辞を載せない。バイナリ、リンク先、ローカル作業領域や依存ディレクトリはテキスト検査の範囲外。配布対象に含まれていれば別途確認する。

## 5. 関連ルール

- 検出されたシークレットが既にコミット履歴にある場合、本スキルでは履歴の書き換えを行わない（`git filter-repo` 等は別途ユーザに案内）
- 認証情報そのものの管理はグローバル `credentials-manager` スキル（インストール済みの場合）に委譲。本スキルは公開対象に「混入していないか」のみを担当する。`credentials-manager` 未導入時は利用者に直接認証情報の確認・再設定を依頼する（ADR-022 自己完結性原則のグローバルスキル依存フォールバック）
- 関連: [`../../../references/checklists/validation-rules.md`](../../../references/checklists/validation-rules.md) のセクション 2.2「プラグイン実体検証」
