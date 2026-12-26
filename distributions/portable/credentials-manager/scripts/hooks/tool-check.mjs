// 道具を使う前に、認証情報を扱い得る呼び出しを見つけ、値の扱い方をモデルに知らせる。入口（run.mjs）から呼ぶ。
// 道具の入力は字句として読むだけで、命令を動かさず、ファイルを開かず、何も書かない。呼び出しは止めない。
// 検出する範囲と、分かっている検出漏れは references/detection.md にある。道具の名前は、フックの登録の matcher と、下の表の両方に要る。
import { commandCode, fileCode, searchCode } from './files.mjs'
import { answer, findings, inputLimit, joined, label, without } from './result.mjs'
import { findSecret, secretCodes } from './secrets.mjs'

const feature = 'tool-check'
// 命令と編集の差分を照合する長さの上限と、検索の対象を調べる長さの上限。
const scanLimit = 256 * 1024
const searchLimit = 64 * 1024
// どの知らせにも添える、扱い方の決まり。
const care = 'この通知だけで保存・適用しない。値は全マスクし、会話やログへ出さない。credentials-reader の既存 JSON 用の手順は、保管先と操作が明示された場合だけ使う。対象・送信先が曖昧な場合や未承認時は停止する。'

// --- シェルの命令 --------------------------------------------------------------------------------------------

const clients = 'curl|wget|http|httpie|aria2c|scp|sftp|ssh|rsync|gh|az|aws|gcloud|kubectl|doctl|heroku|firebase|vercel|netlify|docker|podman|psql|mysql|mongosh|mongo|redis-cli|terraform|tofu|ansible|ansible-playbook|helm|pulumi|packer|vault|op|bw'
// 命令の名前の前に来る文字。PowerShell では、代入（$r=irm …）・ブロック（{irm …}）・引用符（& 'irm'）の中でも命令になる。
const lead = '[\\s;|&(`]'
const windowsLead = '[\\s;|&(`{="\']'
const client = new RegExp(`(?:^|${lead})(?:${clients})(?:\\.exe|\\.cmd)?(?:\\s|$)`)
// PowerShell は、名前の大小文字を区別しない。パス（C:\…\gh.exe）と引用符が付いていても起動する。
const windowsClient = new RegExp(`(?:^|[\\s;|&(\`{="'\\\\/])(?:${clients})(?:\\.exe|\\.cmd)?(?:[\\s"']|$)`, 'i')
const cmdlet = new RegExp(`invoke-webrequest|invoke-restmethod|start-bitstransfer|net\\.webclient|net\\.http\\.httpclient|\\[(?:system\\.)?net\\.webrequest\\]|(?:^|${windowsLead})(?:iwr|irm)(?:[\\s("']|$)`, 'i')

// 変数の名前に、次の語のどれかを含むものだけを対象にする。設定は 1 行で終わるので、改行はまたがない。
const words = 'TOKEN|KEY|SECRET|PASSWORD|PASSWD|API|AUTH|CREDENTIAL|SESSION|BEARER|PRIVATE'
const blank = '[^\\S\\n\\v\\f\\r\\u2028\\u2029]'
const named = new RegExp(words)
const namedAnyCase = new RegExp(words, 'i')
// 代入の = まで続く名前は、取り出してから語を探す。1 つの式にまとめると、長い名前で、長さの 2 乗の時間がかかる。
const assignments = [
  [new RegExp(`(?:^|${lead})(?:export|set)${blank}+(\\w+)=`, 'g'), named],
  [new RegExp(`\\$\\{?env:(\\w+)\\}?${blank}*\\+?=`, 'gi'), namedAnyCase]
]
const settings = [
  // [Environment]::SetEnvironmentVariable('NAME', …)
  `\\[(?:system\\.)?environment\\]::setenvironmentvariable\\(\\s*["']?\\w*(?:${words})`,
  // Set-Item -Path Env:NAME …、si Env:NAME …、New-Item -Path Env: -Name NAME …。Env: の前の引数は、100 文字までにする
  `(?:(?:set|new)-(?:item|itemproperty|content)|(?:^|${windowsLead})(?:si|ni))${blank}(?:[^;|&\\n]{0,100}${blank})?["']?env:[\\\\/]?${blank}*(?:-name${blank}+)?["']?\\w*(?:${words})`,
  // setx NAME …、setx /M NAME …
  `(?:^|${lead})setx(?:${blank}+/m)?${blank}+["']?\\w*(?:${words})`
].map(source => new RegExp(source, 'i'))
const setsCredential = command => assignments.some(([form, word]) => command.matchAll(form).some(([, name]) => word.test(name))) || settings.some(form => form.test(command))

// NUL は、照合を途切れさせるので除く。
function inCommand(tool, { command }) {
  const whole = textOf(command).replaceAll('\0', '')
  const text = whole.slice(0, scanLimit)
  if (client.test(text) || (tool === 'PowerShell' && windowsClient.test(text))) return 'NETWORK_CLIENT'
  if (cmdlet.test(text)) return 'NETWORK_CMDLET'
  if (setsCredential(text)) return 'ENVIRONMENT_SET'
  return findSecret(text) ?? commandCode(text, tool) ?? (whole.length > scanLimit ? 'COMMAND_TOO_LONG' : null)
}

// --- ほかの道具 ----------------------------------------------------------------------------------------------

// 文字列でない値は、JSON の文にする。無いもの（null と false）は空にする。
const textOf = value => typeof value === 'string' ? value : value ? JSON.stringify(value, null, 2) : ''

// 入力の中の全ての文字列。書かれた順に並べる。
function stringsOf(input) {
  const found = [], rest = [input]
  while (rest.length) {
    const value = rest.pop()
    if (typeof value === 'string') found.push(value)
    else if (value && typeof value === 'object') for (const item of Object.values(value).reverse()) rest.push(item)
  }
  return found
}

// 内容は、書き込むものだけを照合する。読むファイルの中身は見ない。
function inFile(tool, input) {
  const path = textOf(input.file_path ?? input.notebook_path).replace(/[\r\n\0]/g, ' ')
  return fileCode(path) ?? (tool === 'Read' ? null : findSecret(stringsOf(input).join('\n')))
}

const heading = /^\*\*\* (?:(?:Add|Delete|Update) File|Move to): (.*)$/s
function inPatch(tool, { command }) {
  const patch = textOf(command).replaceAll('\0', '')
  if (patch.length > scanLimit) return 'PATCH_TOO_LONG'
  const secret = findSecret(patch)
  if (secret) return secret
  for (const line of patch.split('\n')) {
    const code = fileCode(heading.exec(line)?.[1].replace(/\r$/, ''))
    if (code) return code
  }
  return null
}

// Grep の pattern は、探す正規表現で、ファイルを指さないので調べない。複数の行があれば、1 行ずつ見る。
function inSearch(tool, { path, pattern, glob }) {
  for (const value of [path, tool === 'Glob' ? pattern : glob]) {
    if (typeof value !== 'string') continue
    let seen = 0
    for (const line of value.replace(/[\r\0]/g, '').split('\n')) {
      const found = searchCode(line)
      if (found) return found
      if ((seen += line.length + 1) > searchLimit) return 'MANY_PATTERNS'
    }
  }
  return null
}

// --- 判定と文面 ----------------------------------------------------------------------------------------------

// [調べ方, 語句の前置き, 秘密値の語句の前置き]
const shell = [inCommand, ' で', ' コマンドに'], file = [inFile, null, ' のコンテンツに'], search = [inSearch, ' で']
const tools = {
  Bash: shell, PowerShell: shell, Read: file, Write: file, Edit: file, MultiEdit: file, NotebookEdit: file, Grep: search, Glob: search,
  apply_patch: [inPatch], WebFetch: [() => 'WEB_ACCESS'], WebSearch: [() => 'WEB_ACCESS']
}

// { code, target } か null。target は、検索の対象が合い得る名前（files.mjs の一覧にあるもの）。
function find(tool, input) {
  if (JSON.stringify(input)?.length > inputLimit) return { code: 'INPUT_TOO_LONG' }
  if (tool.startsWith('mcp__')) return { code: 'MCP_CALL' }
  const found = tools[tool][0](tool, input && typeof input === 'object' ? input : {})
  return typeof found === 'string' ? { code: found } : found
}

// 入力は { tool, input }。知らせることがあれば finding、無ければ ok を返す。
export function run({ tool, input }) {
  if (typeof tool !== 'string') return without(feature, 'INPUT_INVALID')
  if (!tool.startsWith('mcp__') && !Object.hasOwn(tools, tool)) return without(feature, 'NOT_TARGET')
  try {
    const found = find(tool, input)
    return found ? answer(feature, 'finding', found.code) : answer(feature, 'ok')
  } catch { return without(feature, 'CHECK_FAILED') }
}

// 見つけたことを表す文。道具の名前は上の表にあるもの、一致し得る名前は files.mjs の一覧にあるものだけが入る。
function fact(code, tool, input) {
  if (code === 'INPUT_TOO_LONG') return `ツールの入力が ${findings[code]}`
  if (code === 'MCP_CALL') return findings[code]
  if (code === 'WEB_ACCESS') return `外部 URL アクセスツール (${tool}) の呼び出し`
  if (code === 'PATTERN_LIKELY') return `${tool} で認証情報系ファイル（${find(tool, input).target} 等）に一致しうるパターンを指定`
  if (code === 'NETWORK_CMDLET' && tool === 'Bash') return 'Bash で PowerShell 系外部通信コマンドを実行'
  if (code === 'PATCH_TOO_LONG') return findings[code]
  const secret = secretCodes.includes(code)
  if (tool === 'apply_patch') return secret ? '編集内容に認証情報の候補がある' : '認証情報を含む可能性のあるファイルを編集'
  const [, usual, content] = tools[tool]
  const subject = secret ? content : usual
  return joined(subject === null ? '' : tool + subject, findings[code])
}

// モデルに渡す文。result は、同じ入力の run の結果。
export function message({ status, reasons: [{ code }] }, { tool, input }) {
  return status === 'finding' ? `${label(feature)} ${fact(code, tool, input)}。${care}` : `${label(feature)} 未検査（${code}）`
}
