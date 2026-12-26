// 3 つのフックの、理由コード・知らせる語句・結果の形。結果の形は、extension-toolkit の hook-result.schema.json に従う。
// 語句は全て固定の文にする。入力にあった値・パス・名前は、秘密値や指示の文を含み得るので、入れない。

// 見つけたもの（または、判定できないこと）と、その語句。
export const findings = {
  // 秘密値の形（secrets.mjs）
  TOKEN_SHAPE: '認証情報パターンを検出',
  BEARER_TOKEN: 'Bearer トークンを検出',
  BASIC_HEADER: 'Basic 認証ヘッダらしい文字列を検出',
  PRIVATE_KEY: 'PEM 形式の秘密鍵を検出',
  // 認証情報のファイル（files.mjs）
  ENVIRONMENT_FILE: '環境変数定義ファイルを操作',
  CREDENTIAL_FILE: '認証情報を含む可能性が高いファイルを操作',
  KEY_FILE: '秘密鍵 / 証明書らしい拡張子のファイルを操作',
  GITHUB_CLI_FILE: 'GitHub CLI の認証ファイルを操作',
  AWS_FILE: 'AWS 認証情報ファイル (~/.aws/...) を操作',
  DOCKER_FILE: 'Docker 認証ファイル (~/.docker/config.json) を操作',
  KUBERNETES_FILE: 'Kubernetes 認証ファイル (~/.kube/config) を操作',
  SSH_FILE: 'SSH 鍵格納ディレクトリ (~/.ssh/) のファイルを操作',
  GPG_FILE: 'GPG 設定ディレクトリ (~/.gnupg/) のファイルを操作',
  PROCESS_ENVIRONMENT: 'プロセスの環境変数 (/proc/.../environ) を操作',
  PATTERN_LIKELY: '認証情報系ファイルに一致しうるパターンを指定',
  PATH_TOO_LONG: '長さが 4 KB を超え、認証情報系ファイルかを判定できないパスを操作',
  MANY_FILES: '認証情報系ファイルらしい名前を多数含むコマンドを実行',
  MANY_BRACES: '波括弧の候補が多く、認証情報系ファイルかを判定できないパターンを指定',
  MANY_PATTERNS: '候補が多く、認証情報系ファイルかを判定できないパターンを指定',
  // 命令と道具（tool-check.mjs）
  NETWORK_CLIENT: '外部通信 / 認証付きクライアント / IaC / シークレット管理 CLI を実行',
  NETWORK_CMDLET: '外部通信コマンド（Invoke-WebRequest 等）を実行',
  ENVIRONMENT_SET: '認証情報らしい環境変数を設定',
  COMMAND_TOO_LONG: '長さが 256 KB を超え、全体を照合できないコマンドを実行',
  PATCH_TOO_LONG: '編集対象が大きく全体を確認できない',
  INPUT_TOO_LONG: '4 MB を超え、全体を照合できない',
  WEB_ACCESS: '外部 URL アクセスツールの呼び出し',
  MCP_CALL: 'MCP サーバ呼び出し'
}
// 知らせないときの理由。[状態, 意味]。
export const others = {
  NOT_FOUND: ['skipped', '知らせるものが無い'],
  NOT_TARGET: ['skipped', '調べる道具でない'],
  TEMPLATE_MISSING: ['skipped', '案内する規則のひな形が、同梱されていない'],
  INPUT_INVALID: ['error', '入力の形が正しくない'],
  CHECK_FAILED: ['error', '判定の途中で失敗した']
}

// 調べる入力の上限（JSON にした長さ）。超えたら中身を照合せず、照合できないことを知らせる。
export const inputLimit = 4 * 1024 * 1024

export const answer = (feature, status, code = null, more = {}) => ({ formatVersion: 1, feature, status, reasons: code ? [{ code, count: 1 }] : [], count: code ? 1 : 0, skills: [], detail: [], ...more })
// 知らせないときの結果。状態は、上の表で決まる。
export const without = (feature, code) => answer(feature, others[code][0], code)

export const label = feature => `[credentials-manager:${feature}]`
// 「Bash で」などの前置きと語句をつなぐ。英字で始まる語句の前には、空白を入れる。
export const joined = (subject, text) => `${subject}${subject && /^[A-Za-z]/.test(text) ? ' ' : ''}${text}`
