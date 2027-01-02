# 自動の通知が検出する範囲

利用者の入力の検出（`prompt-check`）と、道具を使う直前の検出（`tool-check`）が、何を見つけて知らせるか。どちらを使えるかは [ホスト別の補足](host.md) にある。使えないホストでは、操作の前に自分で確かめる範囲の目安にする。

- 知らせるだけで、入力も道具の実行も止めない。通知は、操作の許可にならない。
- 文字列の形だけを見る念押しなので、通知が無いことは、認証情報を扱わないことの証明にならない（7 節）。
- Node.js が見つからないときは、通知が出ない。セッションの開始のときに、フックが動いていないことと直し方を、利用者の画面に出す（24 より古い Node.js〔14.8 以上〕があるときは、道具を使う直前の検出も「未検査」をモデルに知らせる）。Node.js の入った場所が、開いたフォルダか、それを含む Git のリポジトリの中にあるときも、開いたフォルダに置かれたプログラムを動かさないために、見つからないものとして扱う。利用者のホームそのものは、この範囲に入れないので、ホームに入れた Node.js（`~/.nvm` など）は、ホームを開いたときも使う。
- 通知に書くのは操作の分類だけ。入力にあった値、ファイル名、MCP の道具の名前は、秘密値や指示の文を含み得るので書かない。

## 1. 道具ごとの対象

| 道具 | 調べるところ |
|---|---|
| `WebFetch`・`WebSearch`・`mcp__*` | 呼び出しそのもの。いつも知らせる |
| `Bash`・`PowerShell` | 命令。2 節から 5 節の順に調べ、最初に当たったものを知らせる |
| `Read`・`Write`・`Edit`・`MultiEdit`・`NotebookEdit` | パス（4 節）。`Read` のほかは、書き込む内容（5 節）も |
| `Grep`・`Glob` | 検索の場所と、ファイル名のパターン（4 節）。`Grep` で探す正規表現は、ファイルを指さないので見ない |
| `apply_patch` | 差分の内容（5 節）と、編集するファイルと移動の先（4 節） |

内容は、道具に渡された文字列（内容、置き換えの前と後、パス）だけを照合する。作業ディレクトリなど、呼び出しに添えられた情報は見ない。
手元で完結する `ls`・`cat`・`git status`・`Get-ChildItem` などの命令と、`README.md` のような無関係なファイルでは、知らせない。

## 2. 通信する命令と、認証付きの命令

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

- `curl.exe`・`az.cmd` のように、拡張子が付いていても見つける。
- `PowerShell` では、パスの付いた起動（`C:\...\gh.exe`、`.\gh.exe`）、引用符の付いた起動（`& 'gh'`、`Start-Process -FilePath "curl.exe"`）、代入（`$u=gh api user`）とブロック（`{gh api user}`）の中の起動も見つける。
- 別名の `irm`・`iwr` は、行の始まり、区切りの後、代入の右辺、ブロックや引用符の中など、命令を置ける位置にあるものを見つける。
- `gh-pages` や `.\docs\op\` のように、名前のすぐ後に `-` や `\` が続くものは対象にしない。

## 3. 認証情報らしい環境変数の設定

```text
export FOO_TOKEN=...      / set FOO_KEY=...
$env:FOO_TOKEN = ...      / ${env:FOO_KEY} += ...
[Environment]::SetEnvironmentVariable('FOO_SECRET', ...)
Set-Item -Path Env:FOO_PASSWORD ... / New-Item -Path Env: -Name FOO_API_KEY ...
si Env:FOO_TOKEN ...      / ni Env:FOO_KEY ...（Set-Item / New-Item の別名）
setx FOO_TOKEN ...        / setx /M FOO_SECRET ...
```

変数の名前に `TOKEN`・`KEY`・`SECRET`・`PASSWORD`・`PASSWD`・`API`・`AUTH`・`CREDENTIAL`・`SESSION`・`BEARER`・`PRIVATE` のどれかを含むものだけを見つける。値を読むだけ（`$env:FOO_TOKEN` の参照）は対象にしない。
設定は 1 行で終わるので、照合は改行をまたがない。PowerShell の書き方は、`Bash` から `pwsh -c` や `powershell -c` で動かした場合も見つける。

英字の大小の区別は、照合するものと道具で違う。PowerShell が、命令の名前の大小を区別しないため。

| 照合するもの | `Bash` | `PowerShell` |
|---|---|---|
| 2 節の `curl` から `bw` まで | 区別する | 区別しない |
| 2 節の `Invoke-WebRequest` から `[Net.WebRequest]` まで | 区別しない | 区別しない |
| 3 節の `export`・`set` | 区別する | 区別する |
| 3 節の `$env:` から `setx` まで | 区別しない | 区別しない |
| 5 節の秘密値の形 | 区別する | 区別する |

## 4. 認証情報のファイル

パスの綴りだけで決め、ファイルは開かない。大小文字は区別しない。

| 種別 | 対象 |
|---|---|
| 環境変数の定義 | `.env`・`.env.<name>`・`<name>.env`（`prod.env` など）・`.envrc`。`.env.example`・`.sample`・`.template`・`.dist`・`.test`・`.spec` と、同じ語で終わる `<name>.env`（`example.env` など）、JavaScript の `process.env`・`import.meta.env` は除く |
| 認証情報の保管 | `credentials.json`・`credentials.yml`・`credentials.yaml`・`credential.json`・`credentials.toml`・`credentials.tfrc.json`・`secrets.json`・`secrets.yml`・`secrets.yaml`・`secret.json`・`secrets.toml` |
| 道具の設定 | `.npmrc`・`.netrc`・`_netrc`・`.pgpass`・`.git-credentials`・`.dockercfg`・`.pypirc`・`.vault-token`・`~/.config/gh/hosts.yml`（GitHub CLI。Windows では `%AppData%\GitHub CLI\hosts.yml`） |
| 秘密鍵 | `id_rsa`・`id_dsa`・`id_ecdsa`・`id_ed25519`・`id_xmss` |
| クラウドの認証 | `~/.aws/credentials`・`~/.aws/config`・`~/.docker/config.json`・`~/.kube/config`・`kubeconfig`・`serviceAccountKey.json`・`service-account.json`・`application_default_credentials.json`・`gcloud-credentials.json`・`credentials.db`・`access_tokens.db`・`msal_token_cache.json`・`msal_token_cache.bin`・`accessTokens.json` |
| ディレクトリの全体 | `~/.ssh`・`~/.gnupg` と、その下 |
| 拡張子 | `*.pem`・`*.key`・`*.p12`・`*.pfx`・`*.jks`・`*.keystore`・`*.crt`・`*.cer`・`*.der`・`*.asc`・`*.gpg`。拡張子の前に 1 文字以上あるもの |
| IaC の状態 | `*.tfstate`・`*.tfstate.backup`（Terraform の状態。秘密の値を平文で持つ） |
| プロセスの環境変数 | `/proc/self/environ`・`/proc/<pid>/environ` |

- `~/.aws`・`~/.docker`・`~/.kube` は、ディレクトリそのもの、中をワイルドカードだけで指すもの（`~/.aws/*`、`**/.kube/**`）、途中に別の階層を挟むもの（`**/.aws/**/credentials`）も含む。
- `.env*`・`*.pem` のようなワイルドカードは、ワイルドカードを除いた名前で決める。`credentials-manager` のように、語の一部だけが合うものは対象にしない。
- Windows は、名前の末尾の空白とピリオド、`::$DATA` を無視して同じファイルを開くので、`.env.`・`.env::$DATA`・`.aws.\credentials` も同じに扱う。

**命令の中の語**　空白、区切り、括弧、引用符、`=`、`,`、`:` で分けた語ごとに、上の表で決める。`:` で分けるのは、`git show HEAD:.env` や `scp host:.env` のため。
区切りを含まず `.` で始まる語（jq の式の `.data.key` など）と、`PowerShell` で `$` で始まる語（`$_.Key` など）は、拡張子では決めない。`Bash` の `$name.pem` は、変数と拡張子でできたファイル名とみなす。

**`Grep` と `Glob` のパターン**　波括弧（`**/{.env,*.pem}`）は展開し、空白とカンマで分けた複数のパターンも 1 つずつ調べる。
名前から決められないワイルドカード（`.e[n]v`・`cred*`・`id_*` など）は、認証情報のファイルの代表的な名前に合うかを見る。`*.json`・`**/*`・`*.toml` のように、`README.md` や `Cargo.toml` のようなどこにでもある名前にも合う、広いパターンは対象にしない。

## 5. 秘密値の形

```text
sk-*  ghp_*  gho_*  ghu_*  ghs_*  ghr_*  github_pat_*  glpat-*
xoxb-*  xoxp-*  xoxa-*  xoxr-*  xoxs-*
AKIA<16>  ASIA<16>  AIza<35>  eyJ*.*.*
Bearer <16 文字以上>  Basic <base64 で 16 文字以上>  -----BEGIN ... PRIVATE KEY-----
```

- 1〜3 行目の形は、左に英数字・`_`・`-` があれば、語の途中とみなして見つけない（`task-management-system` など）。`<16>` と `<35>` は、英大文字と数字、または英数字と記号の、続く文字の数。
- 改行などのエスケープ（`\n`・`\t`・`\0`・`\x3D`・`\u003D`、PowerShell の `` `n `` など）と、URL エンコード（`%3D`・`%u003D`）のすぐ後は、英数字が続いて見えても、値の始まりとみなす。
- 秘密鍵には、先頭の行が `PRIVATE KEY BLOCK` で終わる PGP のものも含む。

## 6. 大きな入力

時間切れで黙って終わらないように、次のように扱う。判定できないときは、そのことを知らせる。

| 入力 | 扱い |
|---|---|
| 道具の入力か、利用者の入力が 4 MB を超える | 中身を照合せず、全体を照合できないことを知らせる |
| ホストから渡された入力の全体が 32 MiB を超える | 判定に進まない。道具を使う直前の検出は「未検査」を知らせる。利用者の入力の検出は、何も知らせない |
| 命令が 256 KB を超える | 先頭の 256 KB を照合する。そこで見つからなければ、全体を照合できないことを知らせる |
| `apply_patch` の差分が 256 KB を超える | 照合せず、全体を確認できないことを知らせる |
| パスか、命令の中の語が 4 KB を超える | 認証情報のファイルかを判定できないことを知らせる。黙って除くと、長いパスで逃れられるため |
| 命令の中に、認証情報のファイルらしい語が 256 個を超えてある | 256 個までを調べ、多数を含むことを知らせる |
| `Grep`・`Glob` のパターンの候補が多い（波括弧の展開で 64 個、区切って 256 個、複数の行の合計で 64 KB を超える） | 判定を打ち切り、候補が多いことを知らせる |

書き込む内容と利用者の入力は、4 MB まで、末尾まで照合する。

## 7. 分かっている誤検出と検出漏れ

| 種別 | 例 |
|---|---|
| 誤検出 | 変数の名前の一部が合うもの（`GIT_AUTHOR_NAME` の `AUTH`、`API_BASE_URL` の `API`）。`PowerShell` で、パスの最後の要素か引用符の中の語が 2 節の名前と同じもの（`Set-Location .\terraform`、`Write-Output "HTTP status: 200"`）。引用符の中の `IRM`・`IWR` という語。`Basic` のすぐ後に、16 文字以上の英数字の語が続くもの（認証の方式の名前など）。`.env` などを指す語は、操作の種類によらず知らせる（`echo ".env" >> .gitignore` など）。語幹のある項目や並べ替えの指定が、拡張子と同じになるもの（`console.log(c.key)`、`--order=name.asc`） |
| 検出漏れ | `Bash` での、パスの付いた起動（`/usr/bin/curl`）。`-Name` を `-Path Env:` より前に書く `New-Item`。レジストリ（`HKCU:\Environment`）を通した環境変数の設定。命令の名前から `Env:` までが 100 文字を超える `Set-Item`・`New-Item`。`git` を通した通信。値の表示（`Write-Output $env:FOO_TOKEN`）。文字列をつないだり、`-EncodedCommand` を使ったりして隠した命令。パスを付けずに書いた、`.` で始まる鍵のファイル（`cat .server.key`。jq の式と区別できない）。命令の中の波括弧（`cat {config,secrets}.json`。展開せず、区切りとして扱う）。`Grep`・`Glob` の範囲の波括弧（`id_rs{a..a}`）。`~/.aws` の、`credentials` と `config` のほかのファイル（`~/.aws/sso/cache/*.json` など）。Windows の短い名前（`CREDEN~1.JSO`） |
