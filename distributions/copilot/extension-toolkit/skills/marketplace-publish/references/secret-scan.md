# 秘密の検査

公開するものに、鍵・トークン・パスワード・認証の設定が混ざっていないかを調べる。commit の前と、送る前の 2 回行う。

- **疑いがあれば止める。** 見落としより、誤って止めるほうを選ぶ。
- 名前と内容の両方を見る。
- 見つけた値を、画面・進捗・PR・台帳に写さない。書くのは、ファイル・行・種類だけにする。

## 1. 名前のパターン

| パターン | 例 |
|---------|-----|
| `*.env` / `.env*` | `.env`, `.env.local`, `production.env` |
| `*.pem` | `private.pem`, `cert.pem` |
| `*.key` | `server.key`, `aws.key` |
| `id_rsa` / `id_dsa` / `id_ecdsa` / `id_ed25519` | SSH 秘密鍵 |
| `credentials.json` / `credentials.yaml` / `credentials.yml` | クラウド認証情報 |
| `secrets.json` / `secrets.yaml` / `secrets.yml` | アプリ秘匿設定 |
| `*.p12` / `*.pfx` | PKCS#12 証明書 |
| `*.kdbx` | KeePass DB |
| `.netrc` / `_netrc` | HTTP 認証情報 |
| `.htpasswd` / `*.htpasswd` | Apache 認証ファイル |
| `*.secret` / `*-secret` | 一般的なシークレット命名 |
| `.aws/credentials` / `.azure/credentials` | クラウド認証情報 |

`*.example`・`*.sample`・`*.template` で終わる名前は、名前では疑わない。内容は調べる。

## 2. 内容のパターン

バイナリを除く全てのファイルを調べる。説明の資料、試験、評価例、雛形も対象に含める。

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

1 節とこの節の表は、[run_checks.py](../../extension-review/scripts/checks/run_checks.py) の `check_secrets` と同じ内容にする。片方だけを変えない。

## 3. 道具と、調べる範囲

3 つとも動かす。見つけるものが違うので、1 つでは足りない。

| 道具 | 調べる範囲 | 見つけるもの |
|---|---|---|
| `validate` | そのプラグインの正本・アダプター・台帳・取り込みの記録の全て | 形の決まった秘密値（`SECRET_VALUE`）、記録に入った個人の値（`PERSONAL_DATA`） |
| `check.mjs --base` | リポジトリの全体のうち、基準から変わったファイル。`distributions/` と、前からある値は見ない | 同じ |
| `run_checks.py` | `TARGET` に指定した場所の全て | 1 節の名前と、2 節の内容 |

`run_checks.py` の `TARGET` には、次の場所を指定する。

| 公開するもの | 調べるもの |
|---|---|
| 新構成のプラグイン | `sources/<名前>/`、`client-adapters/<対象>/<名前>/`、使っている `sources/_shared/<名前>/`、`distributions/<対象>/<名前>/`、台帳、対応表 |
| 旧構成のプラグイン | `plugins/<名前>/` |
| どちらも | 変えたカタログ、ルートの `README.md`、commit のメッセージ、PR の本文 |

- `PERSONAL_LIKELY`（個人の値かもしれない文字列）は報告なので、不合格にならない。`--verbose` で見て、人が確かめる。
- 道具が見るのは作業ツリーのファイルである。ステージした内容と作業ツリーが違っていれば、先にそろえる。
- 途中のコミットで足して、後で消したものも、push すれば送られる。どの道具も見つけないので、送るコミットに消したものがあれば、そのコミットの内容も調べる。
- バイナリ、リンクの先、`.agent/.local/` は、道具の範囲に入らない。公開するものに含まれていれば、別に確かめる。

## 4. 動かし方

`validate` と `check.mjs` は、[公開の条件](release-conditions.md) の 3 節で動かした結果を使う。`run_checks.py` は、[機械検査の手順](../../extension-review/references/automated-checks.md) の 3 節に従い、`TARGET` を上の場所にして動かす。結果の JSON で次を確かめる。

- 秘密の検査が、省略や失敗でなく、実際に動いている
- 「シークレット疑い」と「内容検査未完了」が 0 件である

動かせなければ「未検査」であり、合格として扱わない。環境が無ければ、作ってから公開へ進む。

## 5. 見つけたとき

公開の手順を止め、ファイル・行・種類を示す。

| 選べること | 対話 | 非対話・フルオート |
|---|---|---|
| 値を消すか、外へ移してから、やり直す | 選べる | 案内だけして、終了コード 1 で止まる |
| 公開に含めないファイルなら `.gitignore` に足してから、やり直す | 選べる | 同じ |
| 誤検出として続ける | 根拠を示し、もう一度「公開してよいか」を確かめたときだけ選べる | **選べない** |
| やめる | 選べる | 同じ |

- `SECRET_VALUE` と `PERSONAL_DATA` は検査の不合格なので、誤検出でも、直すまで進めない。「誤検出として続ける」を選べるのは、`run_checks.py` だけが見つけたものに限る。
- 説明のための例なら、先頭の数文字だけを残し、後ろを `***` にする（`ghp_***` など）。どの道具も、値とみなさない。
- 正本を直したら、配布物を作り直し、検査を最初からやり直す。
- 誤検出として続けたときは、根拠（説明のための例であるなど）と、確かめた人を進捗に残す。値は残さない。

## 6. 既に送ってしまったとき

履歴からは消えないものとして扱う。利用者に、その値の無効化と作り直しを最初に勧める。履歴の書き換えは、頼まれても、影響（ほかの人の複製、台帳のコミットの参照）を示して、別の作業として扱う。
認証情報の保管は、この手順の対象外である。`credentials-manager` のようなスキルが使えれば紹介し、無ければ、利用者に確認と再設定を頼む。
