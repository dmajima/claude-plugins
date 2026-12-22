# credentials-manager

Claude Code と Codex で認証情報の登録、変更、有無確認の手順を案内します。実値は本人が非公開の端末で扱います。

## Codex と Claude Code の共通操作

Codex で初めて使う場合は、配布元のリポジトリ直下で `codex plugin marketplace add .` を実行します。続けて `codex plugin add credentials-manager@dmajima-codex-plugins` で導入します。

対象プロジェクトで `$credentials-manager:local-vault` に「example-dev の登録をプレビュー」と依頼します。Claude Code では `/credentials-manager:local-vault` を使います。登録・更新・削除・有無確認の対象はホスト別の新規領域です。Windows の資格情報マネージャーまたは Linux の Secret Service を使います。

[操作手順](references/local-vault.md) に従い、値の入力と実操作は利用者自身の端末で行います。従来の保管先の参照・移行、一覧や値の表示、URL への自動適用は共通操作に含まれません。両ホストとも `credentials-manager` は登録・変更、`credentials-reader` は有無確認の手順を案内します。既存 JSON 保管先を指定した場合だけ、両ホストで同じ既存ストアの手順を選べます。Claude Code では `/credentials-manager:credentials-manager manage` と `/credentials-manager:credentials-reader`、Codex では `$credentials-manager:credentials-manager manage` と `$credentials-manager:credentials-reader` で管理と参照を呼び分けます。両ホストに開始時の注意喚起、入力とツール操作のチェックを用意しています。Codex は設定ファイルを書かずセッション内に案内します。

## 両ホストから明示指定する既存 JSON

利用者が Claude Code の既存 JSON 保管先・範囲・操作を明示した場合だけ、[参照](skills/credentials-reader/references/claude-store.md)、[管理](skills/credentials-manager/references/claude-store.md)、[対話メニュー](adapters/claude-commands/manage.md) のうち目的に合う手順を使います。対話メニューは Claude Code のコマンドで、Codex は管理スキルの `manage` が対応します。通知や URL の指定だけで認証情報を探索・保存・適用しません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex は実行時にこの README を参照しません。各スキルの動作本体は `skills/credentials-reader/SKILL.md` `skills/credentials-manager/SKILL.md` および `references/` 配下を参照してください。

## 提供機能

| 機能 | 種別 | 責務 |
|-----|------|------|
| `local-vault` | スキル | ホスト別の OS 保管先を使う操作のプレビュー |
| `credentials-reader` | スキル | 指定名の有無、開示許可済みの別名一覧、送信先の確認手順 |
| `credentials-manager` | スキル | 追加（save）／編集（update）／削除（delete）／修復（repair）。利用者自身による管理操作を案内 |
| `/credentials-manager:manage` | コマンド | 操作に応じて参照・管理の手順を案内 |
| `codex_start.sh` | フック (SessionStart) | Codex では案内をセッションに追加。設定ファイルを変更しない |
| `install_rule_template.sh` | フック (SessionStart) | 起動時は通知のみ。利用者が範囲（user / project）を確認し、明示的に `--apply` を指定したときだけ `.claude/rules/security/credentials-management.md` を配置（既存ファイルは温存） |
| `preempt_credentials_check.sh` | フック (PreToolUse) | 外部通信（`Bash` / `PowerShell` のコマンドを含む）・認証情報系ファイル・コンテンツ内シークレット検出時に全マスクと未承認時の停止を案内 |
| `detect_credentials_in_prompt.sh` | フック (UserPromptSubmit) | ユーザー入力にシークレットパターン検出時、復唱・記録・再入力を避けて停止するよう通知 |

## Claude Code の導入手順

### 前提

- Claude Code または Codex がインストール済み
- 外部プラグインには依存しない
- 同梱フックの実行には `bash` 4 以上と `jq` が必要（macOS 標準の bash 3.2 では動かない）。前提を欠くと検出フックは何もせずに終了し、`bash` を起動できない環境ではフックそのものが動かない。いずれの場合もスキル・コマンドは影響を受けない
- 前提を欠くときは、セッションの開始時に SessionStart のフックが「検出フックが動作していない」ことを知らせる（下記「SessionStart」参照）

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install credentials-manager@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

公開マーケットプレイスにアクセスできない環境では、リポジトリをローカルに複製してから登録します。

```bash
# 1. リポジトリを複製
git clone https://github.com/dmajima/claude-plugins ~/claude-plugins

# 2. ブランチに切替（リリースタグを付けている場合は、タグを指定してもよい）
cd ~/claude-plugins
git checkout main   # 最新追従
```

```text
# 3. ローカルパスでマーケットプレイスを登録
/plugin marketplace add ~/claude-plugins

# 4. プラグインをインストール
/plugin install credentials-manager@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時にマーケットプレイス + インストール済みプラグインが自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": {
        "source": "github",
        "repo": "dmajima/claude-plugins"
      },
      "autoUpdate": true
    }
  }
}
```

`autoUpdate: false` の場合は `/plugin update` を手動実行することで最新化できます。

### D. 依存関係

[local-vault の環境](references/local-vault.md) は Python 3.10 以上と作業用仮想環境を使います。プレビューには `keyring` は不要です。本人が実際に操作するときだけ [依存定義](references/scripts/requirements-vault.txt) の `keyring` と、Windows の資格情報マネージャーまたは Linux の Secret Service を使います。入力と操作の自動検査には Bash 4 以上と `jq` が必要です。既存 JSON については利用者本人の非公開端末で安全に値を扱える管理機能が必要です。リポジトリ内では Git の除外と追跡状況も確認します。条件を満たせなければ、保管先を開かず停止します。

### 動作確認

「example-dev の登録手順をプレビュー」と依頼します。値を尋ねず、保管先の変更を伴わない手順だけが表示されることを確認してください。

### 作業用の Python 環境

[環境準備](references/scripts/setup/setup_venv.sh) を使う場合は Bash、Node.js 22 以上、Git と Python を用意します。`-WorkDir <workspace> -RequirementsPath <file>` で作業 ID の `workspace` と [依存定義](references/scripts/setup/requirements.txt) を指定します。この依存定義は本人操作向けです。プレビューだけなら依存パッケージの追加は不要です。

既存の環境は保持します。依存を再導入する場合のみ `--install-existing` を指定してください。[整理](references/scripts/setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認できます。削除には所有印と `--apply` が必要です。

## 利用方法

| 依頼例 | 動作 |
|---|---|
| 「example-dev が登録済みか確認する手順を教えて」 | 現ホストの OS 保管先で有無を確認する手順を案内します。プレビューでは有無を判定しません。 |
| 「Claude Code の既存 JSON 保管先のプロジェクト範囲で example-dev の更新手順を教えて」 | 識別名と変更範囲を確認し、本人が非公開端末で行う手順を案内します。 |
| 「URL の内容を取得して」 | 認証情報を検索したり付与したりしません。 |

実値やその断片をチャット・コマンド引数・ログに含めないでください。値を検出した場合は復唱・保存・引き継ぎをせず停止します。

## 自動化機構（hooks）

両ホストに開始時の案内、入力検査、ツール使用前の確認があります。Codex では [登録内容](adapters/codex.json) に従い `apply_patch` などの対象操作を確認します。フックを利用できない場合も、操作前に対象と許可を照合し、秘密値を記録しないでください。以下は Claude Code での具体例です。

### Claude Code の SessionStart とルールテンプレートの配置

起動時は診断と案内だけを行い、個人用・案件用とも設定を新設しません。ルール本文は [共通の参照資料](references/templates/rules/security/credentials-management.md) から確認できます。

Claude Code で個別の配置を希望する場合は、対象と内容を確認し、[配置用スクリプト](references/scripts/hooks/install_rule_template.sh) に `--apply user` または `--apply project` を渡します。利用者用は明示した設定ディレクトリ（既定は利用者ホームの `.claude`）、案件用は指定したプロジェクトの `.claude` の下に `rules/security/credentials-management.md` を作成します。既存ファイルを上書きせず、設定ファイルへの参照は追加しません。

あわせて、検出フック（PreToolUse / UserPromptSubmit）が動く前提（`bash` 4 以上・`jq`・`references/scripts/hooks/lib/` の共通定義）を自己診断します。
検出フックは前提を欠くと何もせずに終了する（フェイルオープン）ため、欠けているものがあれば、検出フックが動作していないことと対処（`jq` のインストール・`bash` の更新・プラグインの入れ直し）をセッションの開始時に Claude へ知らせます。
診断結果だけでルールは配置しません。このフックは `bash` 3.2 でも動く書き方に限っており、`jq` が無い場合は通知を平文で出力します。
検出フック自身も、前提を欠くときは stderr に 1 行出してから終了します（詳細モードでのみ表示）。

### PreToolUse — 認証情報を扱い得る全ツール呼び出しの注意喚起

対象の呼び出しを検出すると、`hookSpecificOutput.additionalContext` で全マスクと未承認時の停止を案内します。通知は操作の許可になりません。

**1. ツール種別による検出**

| ツール / 条件 | 検出 |
|-----------|------|
| `WebFetch` / `WebSearch` | 常に対象 |
| `mcp__*`（任意の MCP サーバ呼び出し） | 常に対象 |
| `Bash` / `PowerShell` の `command` に対象のコマンド・設定・パターンを含む | 下記 2 / 3 / 5 のいずれか |
| `Bash` / `PowerShell` の `command` が認証情報系ファイルを指す（`cat .env` / `Get-Content ~/.aws/credentials` 等） | 下記 4 のリストに該当 |
| `Read` / `Write` / `Edit` / `MultiEdit` / `NotebookEdit` の `file_path`（`NotebookEdit` は `notebook_path`）が認証情報系 | 下記 4 のリストに該当 |
| `Grep` の `path` / `glob`、`Glob` の `path` / `pattern` が認証情報系ファイルを指す（Grep の `pattern` は検索する正規表現のため対象外） | 下記 4 のリストに該当 |
| `Write` / `Edit` / `MultiEdit` / `NotebookEdit` のコンテンツにシークレットパターン | 下記 5 のいずれか |

**2. シェルコマンドの外部通信 / 認証付きクライアント / IaC / シークレット管理 CLI**

```text
curl / wget / http / httpie / aria2c
ssh / scp / sftp / rsync / gh
aws / az / gcloud / kubectl / doctl / heroku / firebase / vercel / netlify
docker / podman / psql / mysql / mongosh / mongo / redis-cli
terraform / tofu / ansible / ansible-playbook / helm / pulumi / packer
vault / op / bw
Invoke-WebRequest / Invoke-RestMethod / iwr / irm
Start-BitsTransfer / Net.WebClient / Net.Http.HttpClient / [Net.WebRequest]
```

CLI 名は `curl.exe` / `az.cmd` のような拡張子付きでも検出します。`PowerShell` ではさらに、パス付き（`C:\...\gh.exe` / `.\gh.exe`）・引用符付き（`& 'gh'` / `Start-Process -FilePath "curl.exe"`）の起動と、代入（`$u=gh api user`）やスクリプトブロック（`{gh api user}`）の中の起動も検出します。
別名の `irm` / `iwr` は、行頭・区切りの後・代入の右辺・スクリプトブロックや引用符の中など、コマンドを置ける位置にあるものを検出します。
`gh-pages` や `.\docs\op\` のように、CLI 名の直後に `-` や `\` が続くものは対象外です。

**3. 認証情報らしい環境変数の設定**

```text
export FOO_TOKEN=...      / set FOO_KEY=...
export FOO_SECRET=...     / export FOO_PASSWORD=...
export FOO_API_KEY=...    / export FOO_AUTH=...
export FOO_CREDENTIAL=... / export FOO_BEARER=...
$env:FOO_TOKEN = ...      / ${env:FOO_KEY} = ...
[Environment]::SetEnvironmentVariable('FOO_SECRET', ...)
Set-Item -Path Env:FOO_PASSWORD ... / New-Item -Path Env: -Name FOO_API_KEY ...
si Env:FOO_TOKEN ...      / ni Env:FOO_KEY ...（Set-Item / New-Item の別名）
setx FOO_TOKEN ...        / setx /M FOO_SECRET ...
```

変数名に認証情報キーワード（`TOKEN` / `KEY` / `SECRET` / `PASSWORD` / `PASSWD` / `API` / `AUTH` / `CREDENTIAL` / `SESSION` / `BEARER` / `PRIVATE`）を含む場合のみ検出し、値の参照（`$env:FOO_TOKEN` を読むだけ）は対象外です。
設定は 1 行で完結するため、照合は改行をまたぎません。PowerShell の書き方は、`Bash` から `pwsh -c` / `powershell -c` で実行した場合も検出します。

大文字小文字の扱いは、照合対象とツールによって次のように異なります（PowerShell はコマンド名の大文字小文字を区別しないため）。

| 照合対象 | `Bash` | `PowerShell` |
|---------|--------|--------------|
| 2 の CLI 名（`curl` 〜 `bw`） | 区別する | 区別しない |
| 2 の PowerShell 系の通信コマンド（`Invoke-WebRequest` 〜 `[Net.WebRequest]`） | 区別しない | 区別しない |
| 3 の `export` / `set` | 区別する | 区別する |
| 3 の PowerShell / Windows の書き方（`$env:` 〜 `setx`） | 区別しない | 区別しない |
| 5 のシークレットパターン | 区別する | 区別する |

**4. 認証情報系ファイルパス（ファイル系ツールのパス、シェルのコマンド中のパス）**

| 種別 | 対象 |
|-----|------|
| 環境変数定義 | `.env` / `.env.<name>` / `<name>.env`（`prod.env` 等）/ `.envrc`（`.env.example` `.sample` `.template` `.dist` `.test` `.spec` と、`example.env` のような同じ語の `<name>.env`、JavaScript の `process.env` / `import.meta.env` は除外） |
| 認証情報ストア | `credentials.json` / `credentials.yml` / `credentials.toml` / `credentials.tfrc.json` / `secrets.json` / `secret.json` / `secrets.toml` 等 |
| ツール設定 | `.npmrc` / `.netrc` / `_netrc` / `.pgpass` / `.git-credentials` / `.dockercfg` / `.pypirc` / `.vault-token` / `~/.config/gh/hosts.yml`（GitHub CLI。Windows では `%AppData%\GitHub CLI\hosts.yml`） |
| 秘密鍵 | `id_rsa` / `id_dsa` / `id_ecdsa` / `id_ed25519` / `id_xmss` |
| クラウド認証 | `~/.aws/credentials` / `~/.aws/config` / `~/.docker/config.json` / `~/.kube/config` / `kubeconfig` / `serviceAccountKey.json` / `application_default_credentials.json` / `credentials.db` / `access_tokens.db`（gcloud）/ `msal_token_cache.json`（Azure CLI）（`~/.aws` / `~/.docker` / `~/.kube` のディレクトリそのもの、配下をワイルドカードだけで指すもの（`~/.aws/*` / `**/.kube/**` 等）、途中にディレクトリやワイルドカードを挟むもの（`**/.aws/**/credentials` 等）を含む） |
| ディレクトリ全体 | `~/.ssh` / `~/.gnupg` とその配下 |
| 拡張子 | `*.pem` / `*.key` / `*.p12` / `*.pfx` / `*.jks` / `*.keystore` / `*.crt` / `*.cer` / `*.der` / `*.asc` / `*.gpg`（拡張子の前に 1 文字以上あるもの） |
| IaC の状態 | `*.tfstate` / `*.tfstate.backup`（Terraform の state。秘密の値を平文で含む） |
| プロセスの環境変数 | `/proc/self/environ`（`/proc/<pid>/environ`） |

シェルのコマンドは、空白・区切り・括弧・引用符・`=`・`:` で区切ったトークンごとにこの表で判定します（`.env` / `.aws` などの手掛かりの語を含むコマンドだけ。`:` で区切るのは `git show HEAD:.env` や `scp host:.env` のため）。
`.env*` / `*.pem` のようなワイルドカードも対象です。jq のフィルタ `'.key'` のような語幹の無い語や、`credentials-manager` のような語の一部の一致は対象外です。
シェルのトークンのうち、パスの区切りを含まず `.` で始まるもの（jq のパス `.data.key` 等）と、PowerShell ではさらに `$` で始まるもの（`$_.Key` / `$cfg.pem` 等の変数のプロパティ）は、拡張子では判定しません（Bash の `$name.pem` は変数 + 拡張子のファイル名として判定します）。
Grep の `glob`・Glob の `pattern` の波括弧（`**/{.env,*.pem}` / `*.{pem,key}`）は展開し、空白・カンマで区切った複数のパターンも 1 つずつ判定します（展開で作る候補が 64 個、区切った候補が 256 個を超えるパターンは、判定を打ち切って通知します）。
名前で判定できないワイルドカード（`.e[n]v` / `cred*` / `id_*` 等）は、認証情報系ファイルの代表的な名前と逆向きに照合します。`*.json` / `**/*` / `*.toml` のように、どこにでもある名前（`README.md` / `Cargo.toml` 等）にも一致する広いパターンは対象外です。
Windows ではファイル名の末尾の空白・ピリオドと `::$DATA` が無視されるため、`.env.` / `.env::$DATA` / `.aws.\credentials`（親ディレクトリの名前）も同じファイルとして判定します。
通知には操作の分類だけを示します。入力由来のファイル名や MCP ツール名には秘密情報や指示文が含まれる可能性があるため、通知文に再掲しません。
判定するトークンは 256 個までで、手掛かりの語を含むトークンがそれを超えるコマンドは、判定を打ち切って「認証情報系ファイルらしい名前を多数含むコマンド」として通知します（timeout を超えて無言で欠落しないようにするため）。
4 KB を超えるパス（シェルのトークン、ファイル系ツールのパス、Grep / Glob の対象）は、中身を判定せずに「認証情報系ファイルかを判定できないパス」として通知します（判定に時間がかかる一方、黙って除外すると長いパスで判定を逃れられるため）。

**5. シークレットパターン（`Bash` / `PowerShell` の command、`Write` / `Edit` 等のコンテンツ）**

```text
sk-*  ghp_*  gho_*  ghu_*  ghs_*  ghr_*
xoxb-*  xoxp-*  xoxa-*  xoxr-*  xoxs-*
AKIA<16>  ASIA<16>  github_pat_*  AIza<35>  glpat-*  eyJ*.*.*  Bearer ...
Basic <base64>  -----BEGIN ... PRIVATE KEY-----
```

パターンは UserPromptSubmit のフックと共通です（`references/scripts/hooks/lib/credential_patterns.sh`）。
1〜3 行目の既知のトークン形式は、単語の途中（`task-management-system` 等の語に含まれる部分）には一致しません（左側に英数字・`_`・`-` が無いことを条件にしています）。
ただし、エスケープ（`\n` `\t` `\0` `\x3D` `=` / PowerShell の `` `n `` 等）と URL エンコード（`%3D` / `%u003D`）の直後は、英数字が続いていても境界として扱います。
PEM は PGP の秘密鍵（先頭行が `PRIVATE KEY BLOCK` で終わるもの）も対象です。
`Write` / `Edit` 等は `tool_input` の文字列（内容・置換の前後・パス）だけを照合し、`cwd` などのメタデータは照合しません。

ローカル完結の `ls` / `cat` / `git status` / `mkdir` / `grep`、`Get-ChildItem` / `Get-Location` / `Get-Process` 等（PowerShell の文字コード設定のプリフィクスを含む）、無関係な `Read`/`Write` ファイル（`README.md` `package.json` 等）は通知対象外です。

**既知の制約**

検出はコマンド文字列のパターン照合による念押しであり、次の誤検出・検出漏れがあります（回帰テストの「既知の制約」に同じ例を記録しています）。

| 種別 | 例 |
|-----|---|
| 誤検出 | 変数名のキーワードへの部分一致（`GIT_AUTHOR_NAME` の `AUTH`、`API_BASE_URL` の `API`）。PowerShell で、パスの末尾の要素や引用符の中の語が CLI 名と一致するもの（`Set-Location .\terraform` / `Write-Output "HTTP status: 200"`）。引用符の中の `IRM` / `IWR` という語。`Basic` の直後に英数字だけの長い語（16 文字以上）が続くもの（認証スキーム名のような識別子）。シェルで `.env` 等を指すトークンは、操作の種類によらず通知される（`echo ".env" >> .gitignore` 等）。語幹のあるプロパティやソート指定が拡張子と一致するもの（`console.log(c.key)` / `--order=name.asc`） |
| 検出漏れ | `Bash` でのパス付きの起動（`/usr/bin/curl`）。`-Name` を `-Path Env:` より前に書く `New-Item`。レジストリ（`HKCU:\Environment`）経由の環境変数の設定。コマンド名から `Env:` までが 100 文字を超える `Set-Item` / `New-Item`（`Set-Item -Value '<長い値>' -Path Env:FOO_TOKEN`）。`git` 経由の通信。値の表示（`Write-Output $env:FOO_TOKEN`）。文字列の連結や `-EncodedCommand` 等で難読化したコマンド。シェルで、パスを付けずに書いた `.` で始まる鍵ファイル（`cat .server.key`。jq のパスと区別できない）。シェルの波括弧（`cat {config,secrets}.json`。展開せずに区切りとして扱う）。Grep / Glob の範囲の波括弧（`id_rs{a..a}`）。`~/.aws` の `credentials` / `config` 以外のファイル（`~/.aws/sso/cache/*.json` 等）。Windows の 8.3 形式の短い名前（`CREDEN~1.JSO`） |

フックはツールの実行を止めません。通知がモデルに届くのは、通知の対象となったツール呼び出しの後です。
判定には、対象のツールの呼び出しごとに 1 回あたり約 0.15〜0.75 秒（中央値 約 0.3 秒）かかります（Windows の Git Bash での計測）。

大きな入力でも `adapters/claude-code.json` の `timeout`（10 秒）以内に判定を終えるよう、次のように扱います（3 MB の入力で約 1〜3.5 秒。同じ環境での計測）。
正規表現は、区切りの無い長い行で入力長の二乗の時間がかからない形にしています（Linux の glibc の正規表現でも確認しています）。

| 入力 | 扱い |
|-----|------|
| フックの入力全体（JSON）が 4 MB 超 | 中身を照合せずに「全体を照合できない」として通知する |
| `Write` / `Edit` 等のコンテンツ、ユーザープロンプト（256 KB 超） | grep でまとめて照合する（末尾まで照合し、検出漏れは生じない） |
| `Bash` / `PowerShell` のコマンド（256 KB 超） | 先頭 256 KB を照合し、そこで何も見つからなければ「全体を照合できないコマンド」として通知する |
| 4 KB を超えるパス・手掛かりの語を含むトークンが 256 個を超えるコマンド | 4. の説明のとおり、判定を打ち切って通知する |

### UserPromptSubmit — 入力に含まれるシークレットの検出

上記のパターンを検出すると、値を復唱・記録・照合せず、チャットで再入力を求めないよう通知します。実値が含まれている場合は、通知を受けたエージェントに処理の停止を求めます。フック自体には入力を遮断する機能はありません。入力済みの文字列を削除する機能はありません。

### フックを変更する場合

検出パターンや `adapters/claude-code.json` の matcher を変更したら、回帰テストを実行してください（`bash` と `jq` が必要です。約 3〜4 分かかります）。

```bash
bash references/scripts/hooks/tests/test_hooks.sh   # プラグインのルートで実行
```

Windows では Git Bash で実行してください（PowerShell から `bash` と呼ぶと、WSL の bash に解決されることがあります）。
正規表現の速さは環境の正規表現の実装で異なる（Git Bash では線形でも、Linux の glibc では入力長の二乗の時間になる形がある）ため、
正規表現を変えたときは Linux（WSL 等）でも実行してください。

対象のツール名は、`adapters/claude-code.json` の matcher とスクリプトの `case` 分岐の 2 か所に書かれています。片方だけを直しても検査は働かないため、回帰テストは matcher の一致と、分岐ごとの通知の両方を検証します。
回帰テストは、空白や改行の多い大きな入力（300 KB〜1 MB）・区切りの無い長い行・NUL や改行の多い入力・4 MB を超える入力を `adapters/claude-code.json` の `timeout` の 8 割以内で判定できることと、README・ルールテンプレートに書かれたツール名が matcher と一致することも確かめます。`timeout` を超えるとフックは打ち切られ、通知は出ません。

### フックを無効化したい場合

利用者プロジェクトの `.claude/settings.local.json` で hook を無効化、またはプラグイン本体をアンインストールしてください（プラグインスキル単体運用は SKILL.md の description で引き続き機能します）。

## Claude Code の対話メニュー

`/credentials-manager:manage` で一覧・追加・編集・削除・修復を選択できます。引数は `list`、`add`、`update`、`delete`、`repair` と公開可能な別名だけにします。引数指定でも操作対象や承認の確認は省略しません。[管理コマンド](adapters/claude-commands/manage.md) を参照してください。

## 既存 JSON の保存先

利用者が指定した範囲だけを扱います。別の範囲への切り替えや OS 保管先との移行は行いません。

| 範囲 | 対象 |
|---|---|
| プロジェクト | `<repo_root>/.claude/.local/plugins/credentials-manager/credentials.json` |
| ユーザー | `~/.claude/.local/plugins/credentials-manager/credentials.json` |

リポジトリ内では保管先と退避先が Git の除外対象であり、`.claude/.local/` が未追跡であることを確認できなければ停止します。

## ファイル構成

```text
plugins/credentials-manager/
├── .claude-plugin/
│   └── plugin.json
├── README.md                                          # このファイル
├── LICENSE                                            # MIT
├── .codex-plugin/plugin.json
├── adapters/
│   ├── claude-commands/manage.md                      # /credentials-manager:manage
│   ├── claude-code.json                               # Claude Code のフック登録
│   └── codex.json                                     # Codex のフック登録
├── references/
│   ├── CLAUDE.md                                     # 共通原則
│   ├── README.md                                     # 参照資料の索引
│   ├── completion-checklist.md
│   ├── local-vault.md
│   ├── scripts/
│   │   ├── requirements-vault.txt
│   │   ├── local_vault.py
│   │   └── hooks/
│   │       ├── codex_start.sh
│   │       ├── lib/
│   │       │   ├── credential_patterns.sh             # 秘密情報のパターン（PreToolUse / UserPromptSubmit で共通）
│   │       │   └── credential_files.sh                # 認証情報系ファイルの判定とコマンドのトークン分割（PreToolUse）
│   │       ├── install_rule_template.sh               # SessionStartの診断・明示配置
│   │       ├── preempt_credentials_check.sh           # PreToolUse の注意喚起
│   │       ├── detect_credentials_in_prompt.sh       # UserPromptSubmit の全マスク・停止案内
│   │       └── tests/
│   │           └── test_hooks.sh                      # 同梱フックと adapters/claude-code.json の回帰テスト
│   └── templates/
│       └── rules/
│           └── security/
│               └── credentials-management.md          # ルールのテンプレート（責務分離反映）
└── skills/
    ├── local-vault/                                   # 両ホストの明示操作
    ├── credentials-reader/                            # 参照系特化スキル（軽量）
    │   ├── SKILL.md
    │   ├── README.md
    │   ├── references/
    │   │   ├── claude-store.md                        # 既存 JSON 保管先の参照手順
    │   │   ├── retrieve.md                            # 有無確認・一覧の操作仕様
    │   │   ├── auto-match.md                          # 送信先の確認と停止条件
    │   │   ├── handoff.md                             # credentials-manager への引き継ぎ仕様
    │   │   └── security.md                            # セキュリティ注意（参照系）
    │   └── evals/                   # 動作例と期待結果
    └── credentials-manager/                           # 書き込み系特化スキル
        ├── SKILL.md
        ├── README.md
        ├── references/
        │   ├── claude-store.md                        # 既存 JSON 保管先の管理手順
        │   ├── operations.md                          # save / update / delete / repair の詳細仕様
        │   └── security.md                            # セキュリティ注意（書き込み系）
        └── evals/                   # 動作例と期待結果
```

## 技術スタック・アーキテクチャ

- Codex と Claude Code の 3 スキルは同じ [OS 保管先のプレビュー](references/local-vault.md) を使います。ホストごとに登録内容と承認を分けます。
- 両ホストで既存 JSON の手順と 3 種類の通知を利用できます。保管先・対象・操作の明示が必要です。Claude Code は管理コマンドと承認後の任意のルール配置を使い、Codex は管理スキルとセッション内の案内を使います。

## セキュリティ注意

- 既存 JSON は平文です。本番用の秘密には使わず、ファイルや退避先も Git に登録しないでください。
- 値やその断片を会話や進捗、別スキルに渡しません。実値は本人が非公開端末の非表示入力で扱います。
- 既存 JSON の識別名や送信先が曖昧なら停止します。完全一致 1 件でも自動適用しません。非対話時や承認を確認できない場合は処理を進めません。

詳細は [参照時の制約](skills/credentials-reader/references/security.md) と [管理時の制約](skills/credentials-manager/references/security.md) を参照してください。

## ライセンス

[MIT License](LICENSE) の下で配布されています。
