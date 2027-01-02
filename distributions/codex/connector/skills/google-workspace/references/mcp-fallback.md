# MCP 未導入時のフォールバック

現在のホストで Google Drive の認証済み連携が利用できない場合の手順。

## Step 1: 選択肢の提示

```
UserChoice({
  question: "Google Drive MCP ツールが利用できません。どちらの方法で対応しますか？",
  header: "Google 接続",
  options: [
    {
      label: "MCP を導入する（推奨）",
      description: "Google Drive MCP を導入して認証接続を確立します。導入後は全操作が利用可能になります。"
    },
    {
      label: "直接対応する",
      description: "Google Drive API を直接使用します。OAuth2 Bearer Token が必要です（続けて認証情報の確認を行います。未登録の場合は安全な登録方法をご案内します）。操作は限定的になります。"
    }
  ]
})
```

## Step 2a: MCP 導入を選択した場合

1. Google Drive MCP の導入手順を案内する:
   - 利用中のホストの連携一覧から Google Drive を選び、本人が接続先と権限を確認して認証する。必要なら同じホストを再起動する。
   - Google アカウントで認証を完了
   - 利用中のホストの連携一覧から Google Drive を選び、本人が接続先と権限を確認して認証する。必要なら同じホストを再起動する。
2. 再起動後に MCP ツールが利用可能になったことを確認
3. 元の操作を再開する

## Step 2b: 直接対応を選択した場合

1. [credentials-precheck.md](../../../references/credentials-precheck.md) セクション 1 の解決順序で Google API トークンを確かめる。値は、本人が環境変数 `GOOGLE_DRIVE_TOKEN` に設定する（設定のしかたは同セクション 4.2）
   - credentials-manager 導入時: credentials-manager スキル経由で照合（オプション。登録の有無だけ）
   - 未導入時: 本人が明示指定した `credentials.json` の `google-drive` エントリの有無を照合（entry key: `google-drive` / type: `api_key` / `auth_method: header:Authorization:Bearer` / `domains: ["googleapis.com"]`）
   - 変数が設定されていなければ、同セクション 4 に従って案内し、API を呼ばない。会話でトークンを求めない。
2. Google Drive API v3 (`https://www.googleapis.com/drive/v3/`) を curl で直接呼び出す。専用の Bash のサブシェルで、次の形にする（URL は、3 の操作に合わせて替える）。トークンは標準入力のヘッダーで渡し、引数・URL・表示に出さない

```bash
source "${PACKAGE_DIR}/scripts/http/request-files.sh"
request_status -H @- -o "$RESP" "https://www.googleapis.com/drive/v3/files?pageSize=20" \
  <<< "Authorization: Bearer ${GOOGLE_DRIVE_TOKEN:?が設定されていない}"
```

3. 利用可能な操作は以下に限定される:
   - ファイル検索: `GET files?q=...`
   - メタデータ取得: `GET files/{fileId}`
   - ファイル読取: `GET files/{fileId}?alt=media` または `GET files/{fileId}/export?mimeType=...`
4. `safe-api-access.md` の原則に従う
5. 書き込み操作（ファイル作成・コピー）はフォールバックでは対応不可。MCP 導入を推奨する
