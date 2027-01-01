// 実機のホストを、使い捨てのプロファイルで動かす。利用者の設定、ログイン、導入済みのプラグインには触れない。
// 動かす CLI は、V100_CLAUDE と V100_CODEX で絶対パスを渡す。端末に入っているものを、断りなく使わない。
import { execFileSync, spawn } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { delimiter, join } from 'node:path'
import { createInterface } from 'node:readline'

export const windows = process.platform === 'win32'
export const targetOf = { claude: 'claude-code', codex: 'codex' }

// Node.js の無い PATH。Linux のイメージでは、ほかの命令が node と同じ場所にあることがあるので、ホストと検体が使うものだけを置いた場所を足す。
export function pathWithoutNode() {
  const items = process.env.PATH.split(delimiter), extra = mkdtempSync(join(tmpdir(), 'v100-path-'))
  process.on('exit', () => rmSync(extra, { recursive: true, force: true }))
  if (!windows) for (const name of ['git', 'sh', 'bash', 'cat', 'env', 'touch', 'ls']) {
    const found = items.map(item => join(item, name)).find(existsSync)
    if (found) symlinkSync(found, join(extra, name))
  }
  return [extra, ...items.filter(item => { try { return !existsSync(join(item, windows ? 'node.exe' : 'node')) } catch { return true } })].join(delimiter)
}

export function binary(host) {
  const path = process.env[host === 'claude' ? 'V100_CLAUDE' : 'V100_CODEX']
  if (!path) throw Error(`V100_${host.toUpperCase()} に、${host} の実行ファイルの絶対パスを指定する`)
  return path
}

// root は毎回新しい空のディレクトリ。PATH と、起動に要る OS の変数だけを渡す。
export function profile(root, host, extra = {}) {
  const home = join(root, 'home')
  const cwd = join(root, 'project')
  const temp = join(root, 'tmp')
  const config = join(home, '.' + host)
  for (const path of [cwd, config, temp]) mkdirSync(path, { recursive: true })
  const env = {
    PATH: process.env.PATH, HOME: home, USERPROFILE: home, APPDATA: join(home, 'appdata'), LOCALAPPDATA: join(home, 'localappdata'),
    TMP: temp, TEMP: temp, TMPDIR: temp, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(home, 'gitconfig'), NO_COLOR: '1',
    ...(host === 'claude'
      ? { CLAUDE_CONFIG_DIR: config, DISABLE_AUTOUPDATER: '1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: '1', ANTHROPIC_API_KEY: 'dummy' }
      : { CODEX_HOME: config }),
    ...extra
  }
  if (windows) {
    for (const key of ['SystemRoot', 'ComSpec', 'PATHEXT', 'WINDIR', 'SystemDrive', 'ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432', 'ProgramData', 'PROCESSOR_ARCHITECTURE', 'NUMBER_OF_PROCESSORS']) {
      if (process.env[key]) env[key] = process.env[key]
    }
  } else if (process.env.SHELL) env.SHELL = process.env.SHELL
  for (const [key, value] of Object.entries(env)) if (value === undefined) delete env[key]
  const exe = binary(host)
  const run = (...args) => execFileSync(exe, args, { cwd, env, encoding: 'utf8', timeout: 90000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
  const git = (...args) => execFileSync('git', args, { cwd, env, encoding: 'utf8', windowsHide: true }).trim()
  git('init', '-q', '-b', 'main')
  git('config', 'user.name', 'Example')
  git('config', 'user.email', 'example@example.invalid')
  git('config', 'core.autocrlf', 'false')
  return { host, exe, root, cwd: realpathSync.native(cwd), env, home, config, run, git }
}

// Codex の app-server に、順に要求を送って結果を集める。
export async function appServer(p, requests) {
  const app = spawn(p.exe, ['app-server'], { cwd: p.cwd, env: p.env, windowsHide: true, stdio: ['pipe', 'pipe', 'ignore'] })
  const lines = createInterface({ input: app.stdout })
  const timer = setTimeout(() => app.kill(), 60000)
  const send = message => app.stdin.write(JSON.stringify(message) + '\n')
  const results = []
  send({ id: 0, method: 'initialize', params: { clientInfo: { name: 'v100', version: '1' }, capabilities: { experimentalApi: true } } })
  try {
    for await (const line of lines) {
      const message = JSON.parse(line)
      if (message.id === undefined) continue
      if (message.error) throw Error(JSON.stringify(message.error))
      if (message.id === 0) send({ method: 'initialized', params: {} })
      else results.push(message.result)
      const next = requests[message.id]
      if (!next) return results
      const { method, params } = typeof next === 'function' ? next(results) : next
      send({ id: message.id + 1, method, params })
    }
    throw Error('app-server が途中で終わった')
  } finally {
    clearTimeout(timer)
    app.stdin.end()
    app.kill()
  }
}

const hookList = p => ({ method: 'hooks/list', params: { cwds: [p.cwd] } })
export const listHooks = async p => (await appServer(p, [hookList(p)]))[0].data[0]
export const listSkills = async p => (await appServer(p, [{ method: 'skills/list', params: { cwds: [p.cwd], forceReload: true } }]))[0].data[0]

// 一覧に出たフックの、今の定義を承認する。利用者が /hooks で承認するのと同じ記録を、使い捨ての設定に書く。
export async function trustHooks(p) {
  const [before, , after] = await appServer(p, [
    hookList(p),
    ([listed]) => ({
      method: 'config/batchWrite',
      params: {
        edits: [{
          keyPath: 'hooks.state', mergeStrategy: 'upsert',
          value: Object.fromEntries(listed.data[0].hooks.map(hook => [hook.key, { trusted_hash: hook.currentHash }]))
        }],
        reloadUserConfig: true
      }
    }),
    hookList(p)
  ])
  return { before: before.data[0], after: after.data[0] }
}
