# Claude Code の更新結果の機密情報保護

[横断ルールの適用範囲](cross-cutting-rules.md)

## XR-3: 出力サニタイズ

### ルール

CLI 出力をユーザに表示する直前（テーブルセルに格納する直前）に、本セクションのサニタイズ規則を必ず適用する。

### 適用ポイント

- **適用必須**: F-2 / F-3 のテーブル `備考` 列 / G-2 の質問文の `<error>` 部分 / B-1 で例外行から
  MP 名を抽出する処理。
- **適用範囲**: テーブルの `備考` 列・エラー文字列・質問文の `<error>` 部分のみ。
  プラグイン名列・マーケットプレイス名列・結果列（OK / Failed / Updated 等の固定値）には
  **デフォルトマスクを適用しない**（誤検知でプラグイン名が伏せられて更新成否不明になる事故を防ぐ）。
- **対象外（明示）**: **Phase A の `claude plugin marketplace list` 出力**は本サニタイズの対象外
  （MP 名・URL 主体の構造化出力で機密性が低く、dry-run / 通常モード共通で対象外）。F-1 サマリ表は
  件数（整数）のみのため対象外。
  > **既知のリスク許容**: ユーザが `https://<TOKEN>@github.com/...` 形式の認証付き URL で
  > マーケットプレイスを登録している場合、`marketplace list` 出力に URL 埋め込みトークンが含まれる
  > 可能性がある。本プラグインはこの出力をメインコンテキストには表示しない（Phase A の内部処理のみで
  > 利用し、Phase F の結果報告には MP 名のみ抽出して使用）が、A-0-2 INFO や Phase F-2 で MP 名を
  > 表示する際に URL 部分を含めない設計が前提。実装時は `marketplace list` の URL 列を抽出処理から
  > 除外し MP 名のみを保持する。リスク評価は ADR-PU-005 Trade-offs を参照。
- **タイミング**: サニタイズ前文字列はメインコンテキストに保持しない。テーブルセル生成時に
  サニタイズ後文字列のみを保持し、生出力は破棄する。

### サニタイズ規則本体

正規表現は CLI 出力の **値部分** に対して適用する。

#### 適用順序

1. **規則ベース**（下表）を **すべて適用**して秘匿トークンを置換する。
2. **デフォルトマスク**（後述）を残余文字列に適用する。
3. **置換後文字列は再スキャン対象外**: 規則ベース・デフォルトマスクの置換結果として生成された
   マスク文言（`***GITHUB_TOKEN***` / `***POSSIBLE_SECRET***` / `<netrc-credential>` 等）は、
   後続の正規表現マッチ対象に含めない（ワンパス適用とする。実装上は置換結果を別バッファに退避する
   等で実現）。これにより、`***ANTHROPIC_API_KEY***` のような 22 字超のマスク文言が後段で別パターンに
   誤マッチする事故を構造的に排除する。

この順序により「引用符付きトークンは文脈内 = マスクしない」例外と「`Bearer xxx` は規則ベースで先処理」が
矛盾なく成立する。

| パターン | 置換後 | 備考 |
|---------|-------|------|
| `(?i)(token\|password\|secret\|authorization\|bearer\|x-api-key)[:=\s]+[^\s,;)\]\}"'<>]{1,256}` | `<key>=***REDACTED***` | 汎用 key=value（空白区切りの `Bearer xxx` も捕捉）。値部分は **構造境界文字を明示的に除外** + 長さ上限 256 字。**「構造境界文字」の定義**: `\s`（空白文字全般・改行含む）/ `,` / `;` / `)` / `]` / `}` / `"` / `'` / `<` / `>` の文字クラス。`\S+` 過貪欲による JSON 風出力での後続フィールド食い込み・改行混在ケースの誤マスクを回避 |
| `(?i)[a-z][a-z0-9+.-]*://([^/\s?#]+)@` | `<scheme>://***@` | URL 埋め込み認証（`http(s)/git/ssh/ftp` 等の任意スキーム、大小文字スキームを問わず `user:pass@` / PAT 単独 `token@` / URL エンコード `%40` を含む形式を全て捕捉）。**ユーザ部の許可文字を URL authority に許される文字に厳密化**（`/`/`?`/`#`/空白を含めない）し、`git+https://example.com/some/path?ref=main@deadbeef` 等の path/query 内 `@` 誤マッチを排除 |
| `([a-zA-Z_][\w-]*)@([\w.-]+):` | `***@<host>:` | scp-like SSH URL（`git@github.com:user/repo.git` 形式の内部ホスト名・ユーザ名を伏字） |
| `ghp_[A-Za-z0-9]{36,}` / `github_pat_[A-Za-z0-9_]{82,}` / `gho_[A-Za-z0-9]{36,}` / `ghs_[A-Za-z0-9]{36,}` / `ghu_[A-Za-z0-9]{36,}` | `***GITHUB_TOKEN***` | GitHub PAT |
| `glpat-[A-Za-z0-9_-]{20,}` | `***GITLAB_TOKEN***` | GitLab PAT |
| `AKIA[0-9A-Z]{16}` / `ASIA[0-9A-Z]{16}` | `***AWS_KEY_ID***` | AWS アクセスキー |
| `xox[baprs]-[A-Za-z0-9-]{10,}` | `***SLACK_TOKEN***` | Slack トークン |
| `eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}` | `***JWT***` | JWT（実用 JWT のヘッダ・ペイロード・署名最小長を踏まえ各セグメント 16 字以上に制限し誤検知抑制） |
| `AIza[0-9A-Za-z_-]{35}` | `***GOOGLE_API_KEY***` | Google API Key |
| `sk_(live\|test)_[A-Za-z0-9]{24,}` | `***STRIPE_KEY***` | Stripe API Key |
| `DefaultEndpointsProtocol=[^;]+;AccountKey=[^;]+` | `***AZURE_STORAGE***` | Azure ストレージ接続文字列 |
| `npm_[A-Za-z0-9]{36}` | `***NPM_TOKEN***` | NPM Token |
| `sk-ant-api[0-9]{2,3}-[A-Za-z0-9_-]{32,}` | `***ANTHROPIC_API_KEY***` | Anthropic API Key（API バージョン番号 2〜3 桁対応で将来拡張に追従） |
| `sk-[A-Za-z0-9]{48}` | `***OPENAI_API_KEY***` | OpenAI API Key |
| `hf_[A-Za-z0-9]{34}` | `***HUGGINGFACE_TOKEN***` | HuggingFace Token |
| `https://[a-f0-9]{32}@[\w.-]*sentry\.io[^\s]*` | `***SENTRY_DSN***` | Sentry DSN |
| `pypi-AgEIcH[A-Za-z0-9_-]{70,}` | `***PYPI_TOKEN***` | PyPI Token |
| `https://discord(?:app)?\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+` | `***DISCORD_WEBHOOK***` | Discord Webhook（Bot 投稿経路）|
| `[0-9]{8,}:AA[A-Za-z0-9_-]{33}` | `***TELEGRAM_BOT_TOKEN***` | Telegram Bot Token |
| `(?<![A-Za-z0-9])(SK\|AC)[a-f0-9]{32}(?![A-Za-z0-9])` | `***TWILIO_KEY***` | Twilio Account SID（`AC` + 32 hex）/ Auth Token（`SK` + 32 hex）。前後単語境界で誤検知抑制 |
| `machine\s+\S+\s+login\s+\S+\s+password\s+\S+` | `<netrc-credential>` | .netrc 形式 |
| `/[\w./-]+\.pem`、`id_rsa`、`id_ed25519` | `<ssh-key-path>` | SSH 鍵パス |
| `C:\\Users\\[^\\]+` / `/Users/[^/]+` / `/home/[^/]+` / `/var/lib/[^/]+` / `/data/users/[^/]+` / `/opt/[^/]+/users/[^/]+` | `<user-home>` | ローカルパス内のユーザ名（標準ユーザディレクトリ + エンタープライズ環境の非標準パスにも対応）。`/opt/[^/]+/users/[^/]+` は `/opt/{vendor}/users/{user}` 形式（vendor 階層必須）専用で、`/opt/users/{user}` 形式は対象外（必要な場合は別途追加）。前方境界を明示しない（`/foo/data/users/...` 等の任意親パス配下も対象とする意図） |

#### デフォルトマスク（テーブル備考列のみに適用）

上記いずれにも合致しない長さ **40 字以上** の `[A-Za-z0-9_\-]+` 連続トークンが、
以下のいずれかの **文脈外** で出現した場合に `***POSSIBLE_SECRET***` でマスクする。

閾値を 40 字としたのは: API トークンの典型長（30〜80 字）の中央域をカバーしつつ、
コミットハッシュ短縮形 (7〜8 字) ・SemVer (`v1.0.0` 等) ・プラグイン名（XR-1 で 64 字以下に制限済み）
の誤検知を構造的に排除するため。32 字付近の旧式 OAuth トークン等は規則ベース（GitHub PAT・
GitLab PAT・Stripe Key 等の具体パターン）で先処理されるため、デフォルトマスクの守備範囲外でも
取りこぼしリスクは限定的。

#### 「文脈内」の具体ルール

以下のいずれかに該当する場合は **文脈内** とみなしマスクしない:

| 文脈 | 判定基準 |
|------|---------|
| URL 内 | トークンが `https?://...` の path / query 内に含まれる |
| ファイルパス内 | トークンが `/` または `\` を含むパス文字列の一部 |
| 引用符付きトークン | トークンが `"..."` または `'...'` で囲まれている（ただし `"Bearer xxx"` のような認証ヘッダ値はマスク対象） |
| プラグイン識別子内 | `<plugin>@<marketplace>` 形式の `@` 前後（XR-1 で各 64 字以下に制限済みのため 40 字閾値で誤検知が起きうるが、識別子全体構造で除外する） |

#### 「文脈外」の判定（マスク対象）

以下を満たす場合に **文脈外** = マスク適用:
- 直前文字が空白 / 行頭 / `:` / `=` / `,`
- 直後文字が空白 / 行末 / `,` / `)`
- 上記「文脈内」のいずれにも該当しない

#### URL 内クエリパラメータの副規則（文脈内例外の例外）

「URL 内文脈はマスクしない」例外には以下の **副規則** を適用する。URL の `?key=value` /
`&key=value` 部分のうち `key` が以下の正規表現にマッチする場合、`value` は **文脈外扱いで
マスクする**（短いトークンの URL クエリ内露出を防止）。

**重要**: 本副規則は **デフォルトマスク 40 字閾値とは独立** に適用され、`value` の長さを問わず
（1 字でも）マスク対象とする。置換後は `***POSSIBLE_SECRET***` で統一。

```text
(?i)(token|key|secret|password|api[_-]?key|auth|sig|signature|access[_-]?token|refresh[_-]?token|bearer)
```

例:
- `https://example.com/?api_key=shorttoken` → `https://example.com/?api_key=***POSSIBLE_SECRET***`
- `https://github.com/repo?token=abc123` → `https://github.com/repo?token=***POSSIBLE_SECRET***`
- `https://example.com/?id=12345`（`key` パターン非該当）→ マスクしない

#### テストケース

##### テストケース記載ルール（MANDATORY）

- **実トークンの貼り付け禁止**: 本物のシークレット（GitHub PAT・AWS キー・JWT 等の実値）を
  テストケースに直接記載してはならない。誤って実トークンを混入させた場合は速やかにローテーションする。
- **ダミーは長さプレースホルダ表記**: `ghp_<36字>@github.com/...` のように長さを記号で示す。
  ランダム生成器で「実トークン形のダミー」を作って貼り付けることも禁止（誤って実トークンと衝突する
  リスク・正規表現がマッチする可能性のため）。
- **CI 検査の推奨**: `git grep -E '(ghp_|AKIA|sk-|hf_|xox[baprs]-|pypi-|glpat-)[A-Za-z0-9_-]{16,}'`
  を CI で実行し、本プラグイン配下に実トークン形が混入していないか定期確認する。

| 入力（抜粋） | 期待挙動 |
|------------|---------|
| `key=abcdef0123456789...（40+字）` | マスク（key=value 文脈、規則ベースで先にマスクされる場合あり） |
| `https://example.com/abcdef0123456789...（40+字）/path` | マスクしない（URL の path/query 内） |
| `https://ghp_<36字>@github.com/user/repo`（PAT 単独形式） | マスク（規則ベース GitHub PAT で先処理、URL 埋め込み認証規則も拡張済） |
| `Bearer abcdef0123456789...（40+字）` | マスク（規則ベース汎用 key=value で先処理、`Bearer` を key とみなす） |
| `commit-hash abc1234` | マスクしない（7 字、40 字未満） |
| `error message: abcdef0123456789...（40+字）` | マスク（行末・空白文脈） |
| プラグイン名 `extension-toolkit-long-name`（30+字、テーブル名前列） | マスクしない（列単位例外） |
| 長さ 35 字（40 字未満）の任意トークン `abcdef0123456789abcdef0123456789abc` | マスクしない（40 字未満は規則ベース対象外なら素通り） |
| プラグイン識別子 `extension-toolkit-long-name@dmajima-claude-plugins-marketplace`（合計 60+ 字、備考列に出現） | マスクしない（`@` 構造が識別子内文脈外判定で除外。XR-1 で各 64 字以下に制限済みのため安全） |
| 備考列の `Twilio sid: ACabcdef...32hex` | マスク（`AC` + 32 hex の Twilio パターン、単語境界判定で誤検知抑制） |
| 短い JWT 風文字列「eyJ + `<5字>` + `.eyJ` + `<5字>` + `.<3字>`」（各セグメント 16 字未満） | マスクしない（各セグメント最小長を 16 字に設定して誤検知抑制） |
| 正常 JWT 形式「eyJ + `<20字>` + `.eyJ` + `<25字>` + `.<43字>`」（各セグメント 16 字以上） | マスク（規則ベース JWT パターンに合致） |
| 大文字スキーム `Mailto:User:Pass@example.com` | マスク（URL 埋め込み認証パターンに `(?i)` 付与済、大小文字スキーム両対応） |
| 引用符付き Bearer `"Bearer <40+字>"` | マスク（規則ベース汎用 key=value 先処理が引用符文脈内判定より優先・適用順序ルール） |
| URL クエリ短トークン `https://example.com/?api_key=shorttok` | マスク（URL 内クエリパラメータ副規則：`api_key` が key パターンに合致するため `value` を文脈外扱い） |
| URL クエリ識別子 `https://example.com/?id=12345`（key パターン非該当） | マスクしない（副規則の対象外） |
| ヘッダー文脈 `header[X-Custom-Auth]: <40+字>`（直前 `:` あり） | マスク（直前文字 `:` で文脈外条件成立、40+字でデフォルトマスク発動） |
| `header[X-Custom-Auth]: <30字>`（40 字未満） | マスクしない（規則ベース非該当 + デフォルトマスク 40 字閾値未達） |
| 置換後マスク `***ANTHROPIC_API_KEY***`（22 字）が単独で出現 | 再マスクしない（適用順序 3 = 置換後文字列は再スキャン対象外） |
| JSON 風出力 `{"authorization":"Bearer abc...","next":"..."}` | `<key>=***REDACTED***` で `Bearer abc...` のみマスク、`,"next":"..."` は影響なし（`\S+` を構造境界除外パターンに変更したため） |
| 改行混在 `Bearer\n  ghp_xxx` | マスク（`[:=\s]+` で改行を含むため正常検出） |
| path 内 `@` 含む URL `git+https://example.com/some/path?ref=main@deadbeef` | マスクしない（authority 限定で `?ref=main@deadbeef` の `@` を誤マッチしない） |

#### **重要な例外（テーブル列単位）**

テーブルの `プラグイン名` 列・`マーケットプレイス名` 列・`結果` 列には
**規則ベース・デフォルトマスクともに一切適用しない**（プラグイン名・コミットハッシュ・
バージョン識別子の誤検知防止）。具体パターンも `備考` 列のみで適用する。

### 根拠

- 多層シークレット保護: 規則ベース（具体パターン）+ デフォルトマスク（汎用）の二段構え。
- 40 字閾値: コミットハッシュ短縮形（7〜8 字）・バージョン識別子（v1.x.0 等の数字主体）を
  避けつつ、API トークンの典型長（30〜80 字）をカバーするバランス値。
- 列単位の例外: プラグイン名は最大 64 字（XR-1 で制限）のため、デフォルトマスクが
  プラグイン名を伏せるリスクを構造的に排除する。
