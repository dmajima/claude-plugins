// 読み込んだサーバー定義で、サーバーにつなぐ（規範本文 7.2.1、9.1、9.2）。
import { accessSync, constants, mkdirSync, realpathSync, statSync } from 'node:fs'
import { delimiter, isAbsolute, join } from 'node:path'
import { openHttp, openLegacyHttp, openLegacyStdio, openStdio } from '../mcp/client.mjs'
import { expander, workingDirectory } from './config.mjs'
import { contain, inside, realize } from './paths.mjs'

const windows = process.platform === 'win32'

// 読込側の規則で、つなぐ前に断ったとき。通信の失敗は投げずに、クライアントの結果として返る。
export class ConnectionRefused extends Error {
  constructor(code, message) {
    super(message)
    this.name = 'ConnectionRefused'
    this.code = code
  }
}

function pick(plugin, name, type) {
  const server = plugin.mcp.servers.find(item => item.name === name)
  if (!server) throw new ConnectionRefused('server-unknown', `サーバー ${name} は、このプラグインに無い`)
  if (!server.ok) throw new ConnectionRefused(server.code, `サーバー ${name} は、読込のときに除かれている`)
  if (server.config.type !== type) throw new ConnectionRefused('server-transport-mismatch', `サーバー ${name} の方式は ${server.config.type}`)
  return server.config
}

function prepareData(root, directory) {
  if (typeof directory !== 'string' || !isAbsolute(directory)) throw new ConnectionRefused('data-directory-invalid', 'データ領域は絶対パスで渡す')
  // 更新でパッケージが置き換わっても残す領域なので、パッケージの中には作らない
  const planned = realize(directory)
  if (planned === null || inside(root, planned)) throw new ConnectionRefused('data-directory-invalid', 'データ領域は、パッケージの外に置く')
  try {
    mkdirSync(planned, { recursive: true })
    return realpathSync.native(planned)
  } catch (error) { throw new ConnectionRefused('data-directory-invalid', `データ領域を作れない: ${error.code}`) }
}

// 実行名は、読込器自身の PATH で探す。設定の env の PATH は使わない（使うかどうかは読込側が決めてよい）。
// 今のディレクトリと相対の PATH は見ない。パッケージの中のファイルを、OS の命令と取り違えないためである。
// Windows の .cmd と .bat は、シェルを通さないと動かないので、見つけても起動の失敗になる（通すかどうかは読込側が決めてよい）。
function findExecutable(name) {
  const extensions = (process.env.PATHEXT ?? '.COM;.EXE;.BAT;.CMD').split(';').filter(Boolean)
  const suffixes = !windows ? [''] : name.includes('.') ? ['', ...extensions] : extensions
  for (const directory of (process.env.PATH ?? '').split(delimiter)) {
    if (!isAbsolute(directory)) continue
    for (const suffix of suffixes) {
      const path = join(directory, name + suffix)
      try {
        if (!statSync(path).isFile()) continue
        if (!windows) accessSync(path, constants.X_OK)
        return path
      } catch { /* 次の候補を見る */ }
    }
  }
  return null
}

// 後ろの層が、同じ名前の変数を置き換える。Windows の変数名は大小文字を区別しない。
function layer(...environments) {
  const merged = new Map()
  for (const environment of environments) {
    for (const [name, value] of Object.entries(environment)) merged.set(windows ? name.toUpperCase() : name, [name, value])
  }
  return Object.fromEntries(merged.values())
}

// baseEnvironment は、サーバーに渡す基底の環境。既定は空にする。基底の変数に頼るサーバーを、見つけるためである。
// Windows では、渡さなかった変数のうち SystemRoot・PATH・TEMP・USERPROFILE などを、Node.js が自分の環境から補う。
// legacy を真にすると、2025-11-25 以前の方式でつなぐ。timeout と grace はミリ秒。
export async function connectStdio(plugin, serverName, { dataDirectory, baseEnvironment = {}, legacy = false, timeout, grace } = {}) {
  const config = pick(plugin, serverName, 'stdio')
  const { root } = plugin
  const data = prepareData(root, dataDirectory)
  const variables = { PLUGIN_ROOT: root, PLUGIN_DATA: data }
  const expand = expander(variables)

  const cwd = workingDirectory(config.cwd, root, data)
  if (cwd === null) throw new ConnectionRefused('server-cwd-outside', 'cwd が、ルートかデータ領域の外へ解決される')
  const file = config.command.startsWith('./') ? contain(root, join(root, config.command)) : findExecutable(config.command)
  if (file === null && config.command.startsWith('./')) throw new ConnectionRefused('server-command-outside-root', 'command がルートの外へ解決される')
  const configured = Object.fromEntries(Object.entries(config.env ?? {}).map(([name, value]) => [name, expand(value)]))
  const launch = { file, args: (config.args ?? []).map(expand), cwd, env: layer(baseEnvironment, configured, variables) }
  return (legacy ? openLegacyStdio : openStdio)(launch, { timeout, grace })
}

export async function connectHttp(plugin, serverName, { legacy = false, timeout } = {}) {
  const { url, headers } = pick(plugin, serverName, 'streamable-http')
  return (legacy ? openLegacyHttp : openHttp)({ url, headers }, { timeout })
}
