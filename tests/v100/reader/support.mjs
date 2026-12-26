// 読込器とクライアントの試験で使う、一時のパッケージとプロセスの一覧。ここには期待値を置かない。
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { copyFileSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

export const windows = process.platform === 'win32'
const servers = join(import.meta.dirname, '../mcp/servers.mjs')

// ---- 後始末 ----

// 登録と逆の順に片付ける。サーバーを止めてから、作業ディレクトリを消すためである。
const stacks = new WeakMap()
export function defer(t, action) {
  if (!stacks.has(t)) {
    const stack = []
    stacks.set(t, stack)
    t.after(async () => { for (const next of stack.reverse()) await next() })
  }
  stacks.get(t).push(action)
}

// Windows では、終わりかけのプロセスがディレクトリを掴んでいて消せないことがある。rmSync の再試行は、この場合に効かない。
async function discard(path) {
  for (let attempt = 1; ; attempt++) {
    try { return rmSync(path, { recursive: true, force: true }) } catch (error) { if (attempt === 50) throw error }
    await delay(200)
  }
}

export function temporary(t, label = 'v100-reader-') {
  const path = mkdtempSync(join(realpathSync.native(tmpdir()), label))
  defer(t, () => discard(path))
  return path
}

// ---- パッケージ ----

export const manifest = (changes = {}) => ({ $schema: 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json', name: 'specimen', ...changes })
export const mcp = (entries, changes = {}) => ({ $schema: 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json', mcpServers: entries, ...changes })
export const skill = (name, { description = '試験の Skill。試験のときに使う。', extra = '', body = '本文。\n' } = {}) => `---\nname: ${name}\ndescription: ${description}\n${extra}---\n\n${body}`

// files は { 相対パス: 文字列・Buffer・JSON にする値 }。
export function place(root, files) {
  for (const [path, content] of Object.entries(files)) {
    const full = join(root, path)
    mkdirSync(dirname(full), { recursive: true })
    writeFileSync(full, typeof content === 'string' || Buffer.isBuffer(content) ? content : JSON.stringify(content, null, 2) + '\n')
  }
  return root
}

export const temporaryPackage = (t, files) => place(temporary(t), { 'plugin.json': manifest(), ...files })

// 試験用のサーバーを、パッケージの中に写して使う stdio の定義。
export function bundleServer(root) {
  mkdirSync(join(root, 'scripts'), { recursive: true })
  copyFileSync(servers, join(root, 'scripts', basename(servers)))
}
export const bundled = (behaviour, ...values) => ({ type: 'stdio', command: 'node', args: ['${PLUGIN_ROOT}/scripts/servers.mjs', behaviour, ...values] })

// 木の状態（ファイルの要約値、ディレクトリ、リンクの先）。変わっていないことを見るために使う。
export function snapshot(root) {
  const state = {}
  const visit = prefix => {
    for (const name of readdirSync(join(root, prefix)).sort()) {
      const path = prefix ? `${prefix}/${name}` : name
      const stats = lstatSync(join(root, path))
      if (stats.isSymbolicLink()) state[path] = 'link ' + readlinkSync(join(root, path))
      else if (stats.isDirectory()) { state[path] = 'directory'; visit(path) }
      else state[path] = createHash('sha256').update(readFileSync(join(root, path))).digest('hex')
    }
  }
  visit('')
  return state
}

// ---- リンク ----

// Windows では、権限が無いとシンボリックリンクを作れない。ジャンクションは権限が要らないが、ディレクトリだけに使える。
function creatable(type) {
  if (type === 'junction') return windows
  const base = mkdtempSync(join(tmpdir(), 'v100-link-'))
  try {
    symlinkSync(join(base, 'target'), join(base, 'link'), type)
    return true
  } catch (error) {
    if (error.code === 'EPERM') return false
    throw error
  } finally { rmSync(base, { recursive: true, force: true }) }
}
const reasons = {
  dir: 'この端末では、ディレクトリのシンボリックリンクを作る権限が無い（EPERM）。ジャンクションで代える',
  file: 'この端末では、ファイルのシンボリックリンクを作る権限が無い（EPERM）。ファイルを指すジャンクションは無い',
  junction: 'ジャンクションは Windows だけにある'
}
// 作れる種類は false、作れない種類は、その理由（試験の skip に渡す）。
export const links = Object.fromEntries(Object.keys(reasons).map(type => [type, creatable(type) ? false : reasons[type]]))

export function link(root, path, target, type) {
  mkdirSync(dirname(join(root, path)), { recursive: true })
  symlinkSync(target, join(root, path), type)
}

// ---- プロセス ----

// コマンドラインに marker を含むプロセスの番号。
export function processesWith(marker) {
  if (!/^[A-Za-z0-9-]+$/.test(marker)) throw new Error('目印は、英数字とハイフンだけにする: ' + marker)
  if (!windows) {
    return readdirSync('/proc').filter(name => /^\d+$/.test(name)).filter(name => {
      try { return readFileSync(`/proc/${name}/cmdline`, 'utf8').includes(marker) } catch { return false }
    }).map(Number)
  }
  const shell = join(process.env.SystemRoot, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
  // 探す側の PowerShell も、コマンドラインに目印を持つので除く
  const script = `Get-CimInstance Win32_Process -Filter "CommandLine LIKE '%${marker}%'" | Where-Object ProcessId -ne $PID | ForEach-Object ProcessId`
  const { status, stdout, stderr } = spawnSync(shell, ['-NoProfile', '-NonInteractive', '-Command', script], { encoding: 'utf8', windowsHide: true })
  if (status !== 0) throw new Error('プロセスの一覧を取れない: ' + stderr)
  return stdout.split(/\s+/).filter(Boolean).map(Number)
}
