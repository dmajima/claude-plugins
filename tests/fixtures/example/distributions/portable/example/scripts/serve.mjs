// local-inspector: 同梱の MCP サーバー。標準入出力で、MCP 2026-07-28 版だけに応じる。
// 頼るのは、読込側が渡す PLUGIN_ROOT・PLUGIN_DATA と、mcp.json の env で決めた INSPECTOR_DATA だけ。
// 標準出力には MCP のメッセージだけを出す。理由や記録は標準エラー出力に出す。標準入力が閉じたら終わる。
import { mkdirSync, readFileSync, realpathSync, renameSync, writeFileSync } from 'node:fs'
import { isAbsolute, join, relative } from 'node:path'

const name = 'local-inspector'
const protocol = '2026-07-28'
const minimumNode = 24
const messageLimit = 1024 * 1024
const metaKey = field => 'io.modelcontextprotocol/' + field
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const log = text => { process.stderr.write(`${name}: ${text}\n`) }

const tool = {
  name: 'inspect_tree',
  title: '作業ツリーの検査',
  description: '作業ツリーの plugin.json の有無と版の書式、skills/ の直下の SKILL.md の有無を調べ、問題の件数と理由コードを返す。作業ツリーには書き込まない。',
  inputSchema: {
    type: 'object',
    properties: { worktree: { type: 'string', description: '調べる作業ツリーの絶対パス' } },
    required: ['worktree'],
    additionalProperties: false
  },
  outputSchema: {
    type: 'object',
    properties: {
      status: { enum: ['ok', 'finding', 'error'] },
      count: { type: 'integer', minimum: 0 },
      reasons: { type: 'array', items: { type: 'object', properties: { code: { type: 'string' }, count: { type: 'integer', minimum: 1 } }, required: ['code', 'count'], additionalProperties: false } }
    },
    required: ['status', 'count', 'reasons'],
    additionalProperties: false
  },
  annotations: { readOnlyHint: true, openWorldHint: false }
}

// Claude Code 版の配布物には、ルートの plugin.json が無い。
function packageVersion() {
  for (const file of ['plugin.json', '.claude-plugin/plugin.json']) {
    try {
      const { version } = JSON.parse(readFileSync(join(process.env.PLUGIN_ROOT, file), 'utf8'))
      if (typeof version === 'string') return version
    } catch { /* 次の候補を見る */ }
  }
  return 'unknown'
}

// 最後の結果の要約を、データ領域に残す。書くのは件数だけで、調べた場所は書かない。
// 保存できなくても、ツールの結果は変えない。
function save(summary) {
  const { INSPECTOR_DATA: directory, PLUGIN_DATA: data } = process.env
  try {
    if (!directory || !data || !isAbsolute(directory)) throw new Error('INSPECTOR_DATA か PLUGIN_DATA が無い')
    const confine = (base, path) => {
      const inner = relative(base, path)
      if (/^\.\.(?:[\\/]|$)/.test(inner) || isAbsolute(inner)) throw new Error('INSPECTOR_DATA がデータ領域の外を指す')
    }
    confine(data, directory)
    mkdirSync(directory, { recursive: true })
    confine(realpathSync(data), realpathSync(directory)) // 途中のリンクで外へ出ていないか
    const temporary = join(directory, `last.${process.pid}.tmp`)
    writeFileSync(temporary, JSON.stringify({ formatVersion: 1, ...summary }) + '\n')
    renameSync(temporary, join(directory, 'last.json'))
  } catch (error) { log('結果の要約を保存できない: ' + (error.code || error.message)) }
}

function createHandler(inspectTree) {
  const serverInfo = { name, version: packageVersion() }
  const result = (id, fields) => ({ jsonrpc: '2.0', id, result: { resultType: 'complete', ...fields, _meta: { [metaKey('serverInfo')]: serverInfo } } })
  const failure = (id, code, message, data) => ({ jsonrpc: '2.0', id, error: { code, message, data } }) // 値の無い id と data は、JSON にすると消える
  // 古い世代のクライアントが利用者に見せられるのは、誤りの文だけになる。対応する版と、直し方を書く。
  const hint = `This server supports only MCP ${protocol}. MCP ${protocol} に対応した版のホストを使う。`

  function callTool(id, params) {
    if (params.name !== tool.name) return failure(id, -32602, `Unknown tool: ${params.name}`)
    const args = params.arguments === undefined ? {} : params.arguments
    if (!isObject(args)) return failure(id, -32602, 'Invalid params: arguments must be an object')
    const { status, count, findings, reason } = Object.keys(args).some(key => key !== 'worktree')
      ? { status: 'error', count: 0, findings: [], reason: 'ARGUMENT_UNKNOWN' }
      : inspectTree(args.worktree)
    // 返すのは件数と理由コードだけにする。ファイル名には、任意の文を書けるためである。
    const codes = reason ? [reason] : findings.map(finding => finding.code)
    const reasons = [...new Set(codes)].map(code => ({ code, count: codes.filter(other => other === code).length }))
    const summary = { status, count, reasons }
    if (status !== 'error') save(summary)
    return result(id, { content: [{ type: 'text', text: JSON.stringify(summary) }], structuredContent: summary, isError: status === 'error' })
  }

  return function handle(message) {
    if (!isObject(message) || message.jsonrpc !== '2.0') return failure(undefined, -32600, 'Invalid Request')
    const { id, method, params } = message
    if (typeof method !== 'string') return 'result' in message || 'error' in message ? null : failure(undefined, -32600, 'Invalid Request')
    if (!('id' in message)) return null // 通知には応答しない
    if (typeof id !== 'string' && !Number.isInteger(id)) return failure(undefined, -32600, 'Invalid Request: id must be a string or an integer')

    if (method === 'initialize') {
      const requested = isObject(params) && typeof params.protocolVersion === 'string' ? params.protocolVersion : undefined
      return failure(id, -32602, `Unsupported protocol version${requested === undefined ? '' : ` ${requested}`}. ${hint}`, { supported: [protocol], requested })
    }
    const meta = isObject(params) ? params._meta : undefined
    const requested = isObject(meta) ? meta[metaKey('protocolVersion')] : undefined
    if (typeof requested !== 'string') return failure(id, -32602, `Missing required _meta field: ${metaKey('protocolVersion')}. ${hint}`, { supported: [protocol] })
    if (requested !== protocol) return failure(id, -32022, `Unsupported protocol version ${requested}. ${hint}`, { supported: [protocol], requested })
    if (!isObject(meta[metaKey('clientCapabilities')])) return failure(id, -32602, `Missing required _meta field: ${metaKey('clientCapabilities')}`)

    // 一覧は動いている間に変わらず、利用者によっても変わらない
    const cache = { ttlMs: 3600000, cacheScope: 'public' }
    if (method === 'server/discover') return result(id, { supportedVersions: [protocol], capabilities: { tools: {} }, ...cache })
    if (method === 'tools/list') return params.cursor === undefined ? result(id, { tools: [tool], ...cache }) : failure(id, -32602, 'Invalid cursor')
    if (method === 'tools/call') return callTool(id, params)
    return failure(id, -32601, `Method not found: ${method}`)
  }
}

async function main() {
  const { inspectTree } = await import('./lib/checks.mjs')
  const handle = createHandler(inspectTree)
  const decoder = new TextDecoder('utf-8', { fatal: true })
  const answer = line => {
    let message
    try { message = JSON.parse(decoder.decode(line)) } catch {
      return { jsonrpc: '2.0', error: { code: -32700, message: 'Parse error' } }
    }
    return handle(message)
  }
  // 相手が先に標準出力を閉じたら、応答を届ける先が無いので終わる
  process.stdout.on('error', () => { process.exit(0) })

  let rest = Buffer.alloc(0)
  for await (const chunk of process.stdin) {
    rest = Buffer.concat([rest, chunk])
    // 区切りは LF だけ。JSON の文字列には U+2028 などがそのまま入り得るので、readline は使わない。
    for (let end = rest.indexOf(10); end >= 0; end = rest.indexOf(10)) {
      const reply = answer(rest.subarray(0, end))
      rest = rest.subarray(end + 1)
      if (reply) process.stdout.write(JSON.stringify(reply) + '\n')
    }
    if (rest.length > messageLimit) {
      log(`1 つの要求が ${messageLimit} バイトを超えたので終わる`)
      process.exitCode = 1
      return
    }
  }
}

// 部品（lib/checks.mjs）は、版を確かめてから読み込む。古い Node.js が書き方を読めずに、理由を出さずに落ちるのを防ぐ。
if (Number(process.versions.node.split('.')[0]) < minimumNode) {
  log(`Node.js ${minimumNode} 以上が必要（今の版は ${process.versions.node}）。README の動作要件を確認する。`)
  process.exitCode = 1
} else await main()
