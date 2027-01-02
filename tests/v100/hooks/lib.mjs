// 3 つの通知と、始まりの確かめの試験の部品。配布物と同じ配置、使い捨てのリポジトリ、ランチャーからの起動。
import assert from 'node:assert/strict'
import { execFileSync, spawn, spawnSync } from 'node:child_process'
import { cpSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { delimiter, dirname, isAbsolute, join } from 'node:path'
import { after } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

export const windows = process.platform === 'win32'
export const root = realpathSync.native(fileURLToPath(new URL('../../..', import.meta.url)))
// 空白と日本語を含む、使い捨ての場所。どのリポジトリの中でもない。
export const scratch = realpathSync.native(mkdtempSync(join(tmpdir(), 'v100 通知 ')))
after(() => rmSync(scratch, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }))
let serial = 0
export const fresh = label => {
  const path = join(scratch, `${label} ${++serial}`)
  mkdirSync(path)
  return path
}
export const forward = path => path.replaceAll('\\', '/')

// --- 入力と結果の Schema -------------------------------------------------------------------------------------

const native = join(root, 'sources/extension-toolkit/core/scripts/native')
const { validateSchema } = await import(pathToFileURL(join(native, 'schema.mjs')))
const schemas = Object.fromEntries(['input', 'result'].map(side => [side, JSON.parse(readFileSync(join(native, `schemas/toolkit/hook-${side}.schema.json`), 'utf8'))]))
// 種類（advice・context・guard・lifecycle）の形に合わない点。side は input か result。kind が null なら、どれかの種類の形に合うかを見る。
export const problems = (side, kind, value) => validateSchema(kind === null ? schemas[side] : { $defs: schemas[side].$defs, $ref: `#/$defs/${kind}` }, value).map(({ path, message }) => `${path} ${message}`)

// --- 配布物と同じ配置 ----------------------------------------------------------------------------------------

const entries = { claude: ['claude-code', 'hooks/run.mjs'], codex: ['codex', 'com.openai/hooks/run.mjs'] }
export const hosts = Object.keys(entries)

export function install(host) {
  const [target, entry] = entries[host]
  const dist = fresh(`配布物 ${host}`)
  cpSync(join(root, 'sources/extension-toolkit/core/scripts/hooks'), join(dist, 'scripts/hooks'), { recursive: true })
  cpSync(join(root, 'sources/_shared/launch'), join(dist, 'scripts/_shared/launch'), { recursive: true })
  mkdirSync(dirname(join(dist, entry)), { recursive: true })
  cpSync(join(root, 'client-adapters', target, 'extension-toolkit/run.mjs'), join(dist, entry))
  writeFileSync(join(dist, dirname(entry), 'launch.txt'), 'plugin extension-toolkit\nend\n')
  return dist
}
export const installed = { claude: install('claude'), codex: install('codex') }
// 共通処理のモジュール。scripts/_shared/ への参照は、配布物の配置でだけ解決する。
export const module = name => import(pathToFileURL(join(installed.claude, 'scripts/hooks', name)))

// 入口を通さずに、共通処理だけを呼ぶ。said は、入口が知らせる文と同じもの。何も知らせないときは null。
const { adviseHook } = await module('advice.mjs')
const { forModel, forUser } = await module('messages.mjs')
export function ask(feature, cwd, given = {}) {
  const result = adviseHook({ feature, cwd, until: Date.now() + 60000, ...given })
  assert.deepEqual(problems('result', 'advice', result), [])
  const say = feature === 'stop-check' ? forUser : forModel
  return { ...result, codes: result.reasons.map(({ code }) => code), said: ['finding', 'error'].includes(result.status) ? say(result) : null }
}

// --- 起動 ----------------------------------------------------------------------------------------------------

export const bash = windows ? 'C:\\Program Files\\Git\\usr\\bin\\bash.exe' : '/bin/bash'
export const ways = windows ? ['bash', 'powershell'] : ['bash']

// open なら、標準入力を閉じないまま、終わるのを待つ。
export function execute(file, args, { input = '', cwd = scratch, env = {}, open = false, limit = 120_000 } = {}) {
  return new Promise((done, fail) => {
    const child = spawn(file, args, { cwd, env: { ...process.env, ...env }, windowsHide: true, detached: !windows, stdio: ['pipe', 'pipe', 'pipe'] })
    // 終わらなければ、子もまとめて止める（status は null か 1 になる）。残ると、出力のパイプが閉じず、試験が終わらない。
    const timer = setTimeout(() => {
      if (windows) spawnSync('C:\\Windows\\System32\\taskkill.exe', ['/T', '/F', '/PID', String(child.pid)], { windowsHide: true })
      else try { process.kill(-child.pid, 'SIGKILL') } catch { /* ちょうど終わった */ }
    }, limit)
    const out = []
    const error = []
    child.stdout.on('data', data => out.push(data))
    child.stderr.on('data', data => error.push(data))
    child.stdin.on('error', () => {}) // 入力を読まずに終わる場合がある
    child.on('error', error => { clearTimeout(timer); fail(error) })
    child.on('close', status => {
      clearTimeout(timer)
      child.stdin.destroy()
      done({ status, stdout: Buffer.concat(out).toString(), stderr: Buffer.concat(error).toString() })
    })
    if (open) child.stdin.write(input)
    else child.stdin.end(input)
  })
}

// 登録と同じ並びでランチャーを起こす。助言と開始の処理なので、どの場合も 0 で終わり、許可・拒否・継続の指定を出さない。
const registered = { 'stop-check': ['advice', 'Stop'], 'start-check': ['lifecycle', 'SessionStart'] }
export async function hook(host, feature, input, { way = 'bash', dist = installed[host], cwd = typeof input?.cwd === 'string' && isAbsolute(input.cwd) ? input.cwd : scratch, env, open } = {}) {
  const at = path => `${forward(dist)}/${path}`
  const [kind, event] = registered[feature] ?? ['advice', 'PreToolUse']
  const tail = [kind, at(entries[host][1]), feature, event]
  const [file, args] = way === 'bash' ? [bash, ['-p', at('scripts/_shared/launch/launch.sh'), ...tail]]
    : ['C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe',
      ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', at('scripts/_shared/launch/launch.ps1'), ...tail]]
  const text = typeof input === 'string' || Buffer.isBuffer(input) ? input : JSON.stringify(input)
  const run = await execute(file, args, { input: text, cwd, env, open })
  assert.equal(run.status, 0, `${feature} が ${run.status} で終わった: ${run.stderr}`)
  assert.doesNotMatch(run.stdout, /permission|decision|"continue"|"block"|"deny"|"allow"/i)
  const json = run.stdout ? JSON.parse(run.stdout) : null
  if (json && registered[feature]) assert.deepEqual(Object.keys(json), ['systemMessage'])
  if (json && !registered[feature]) {
    assert.deepEqual(Object.keys(json), ['hookSpecificOutput'])
    assert.deepEqual(Object.keys(json.hookSpecificOutput), ['hookEventName', 'additionalContext'])
    assert.equal(json.hookSpecificOutput.hookEventName, 'PreToolUse')
  }
  return { ...run, said: json?.systemMessage ?? json?.hookSpecificOutput.additionalContext ?? null }
}

// 調べられなかったことの知らせ。宛先は、知らせることがあるときと同じ（設計書 6.4 節「可能な経路では、未検査であることを通知する」）。
//   failed     共通処理が error で終わったとき。lines は、利用者にだけ見せる詳細
//   unchecked  入口の段階で失敗したとき
const failures = {
  'edit-advice': '編集の対象を確かめられなかった',
  'commit-check': 'commit の直前の照合で、変更のあるプラグインの版を確かめられなかった',
  'stop-check': '変更のあるプラグインの版を確かめられなかった'
}
export const failed = (feature, code, ...lines) => `[extension-toolkit:${feature}] 未検査。${failures[feature]}（${code} 1 件）。` + lines.map(line => `\n- ${line}`).join('')
export const unchecked = (feature, code) => `[extension-toolkit:${feature}] 未検査（${code}）`
// 守りの止めた文。直し方の文は launch/ の試験が見るので、ここでは理由コードまでを比べる。
export const brief = stderr => stderr.trim().replace(/^(\[[^\]\n]+\] blocked: [A-Z_]+(?: [\d.]+)?) [^\n]*$/gm, '$1')

// ホストの入力。形は、Claude Code 2.1.358 と Codex 0.180.0 で実測したもの。
export const editing = {
  claude: (cwd, path, tool = 'Write') => ({
    session_id: 's', cwd, hook_event_name: 'PreToolUse', tool_name: tool,
    tool_input: tool === 'NotebookEdit' ? { notebook_path: path, new_source: 'x' } : { file_path: path, content: 'x\n' }
  }),
  codex: (cwd, patch) => ({ cwd, hook_event_name: 'PreToolUse', tool_name: 'apply_patch', tool_input: { command: patch } })
}
export const patch = (...lines) => ['*** Begin Patch', ...lines, '*** End Patch'].join('\n')
export const shell = (cwd, command, tool = 'Bash') => ({ cwd, hook_event_name: 'PreToolUse', tool_name: tool, tool_input: { command } })
export const stopping = (cwd, active = false) => ({ cwd, hook_event_name: 'Stop', stop_hook_active: active })
export const starting = (cwd, source = 'startup') => ({ cwd, hook_event_name: 'SessionStart', source })

// 並べて動かす。一度に起こす数を抑える。
export async function each(items, work, width = 6) {
  const rest = [...items.entries()]
  const results = Array(items.length)
  await Promise.all(Array.from({ length: width }, async () => {
    for (let next; (next = rest.shift());) results[next[0]] = await work(next[1], next[0])
  }))
  return results
}

// --- 使い捨てのリポジトリ ------------------------------------------------------------------------------------

const gitEnv = {
  ...Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name))),
  GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null',
  GIT_AUTHOR_NAME: 'Example', GIT_AUTHOR_EMAIL: 'example@example.invalid', GIT_COMMITTER_NAME: 'Example', GIT_COMMITTER_EMAIL: 'example@example.invalid'
}
export const gitIn = (cwd, ...args) => execFileSync('git', args, { cwd, env: gitEnv, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }).trim()

export class Repository {
  constructor(path = fresh('対象'), files = null) {
    this.root = path
    this.git('init', '-q', '-b', 'main')
    this.git('config', 'core.autocrlf', 'false')
    if (files) { this.write(files); this.commit('最初') }
  }

  git(...args) { return gitIn(this.root, ...args) }
  at(path) { return join(this.root, path) }
  write(files) {
    for (const [path, text] of Object.entries(files)) {
      mkdirSync(dirname(this.at(path)), { recursive: true })
      writeFileSync(this.at(path), text)
    }
    return this
  }

  remove(...paths) { for (const path of paths) rmSync(this.at(path), { recursive: true }); return this }
  stage(...paths) { this.git('add', '--', ...(paths.length ? paths : ['.'])); return this }
  commit(message = '変更') { this.git('add', '-A'); this.git('commit', '-q', '-m', message); return this }
}

const json = value => JSON.stringify(value) + '\n'
export const version = value => json({ version: value })
export const targets = (name, shared = []) => json({ formatVersion: 1, name, shared })

// 新構成のプラグイン 3 つと、旧構成のプラグイン 2 つが混ざるマーケットプレイス。demo は取り込み済みで、旧構成も残っている。
export const mixed = {
  '.claude-plugin/marketplace.json': '{}\n', '.agents/plugins/marketplace.json': '{}\n', '.github/plugin/marketplace.json': '{}\n',
  'sources/_shared/launch/launch.sh': 'exit 0\n', 'sources/_shared/work/tasks.mjs': '\n',
  'sources/demo/targets.json': targets('demo', ['launch', 'work']), 'sources/demo/core/plugin.json': version('1.2.0'),
  'sources/demo/core/skills/inspect/SKILL.md': 'demo\n', 'sources/demo/core/skills/inspect/evals/case.md': 'case\n',
  'sources/other/targets.json': targets('other', ['launch']), 'sources/other/core/plugin.json': version('0.4.0'), 'sources/other/core/README.md': 'other\n',
  'sources/apart/targets.json': targets('apart'), 'sources/apart/core/plugin.json': version('2.0.0'), 'sources/apart/core/README.md': 'apart\n',
  'distributions/codex/demo/plugin.json': version('1.2.0'), 'distributions/claude-code/other/README.md': 'other\n',
  'plugins/demo/.claude-plugin/plugin.json': version('1.1.0'), 'plugins/demo/.codex-plugin/plugin.json': version('1.1.0'),
  'plugins/solo/.codex-plugin/plugin.json': version('1.0.0'), 'plugins/solo/skills/doc/SKILL.md': 'solo\n',
  'plugins/both/.claude-plugin/plugin.json': version('3.0.0'), 'plugins/both/.codex-plugin/plugin.json': version('3.0.0'), 'plugins/both/README.md': 'both\n',
  'README.md': 'market\n'
}
// 旧構成だけのマーケットプレイス。
export const former = Object.fromEntries(Object.entries(mixed).filter(([path]) => /^plugins\/(?:solo|both)\/|^\.(?:claude-plugin|agents)\/|^README/.test(path)))

export const pathOf = (...folders) => folders.join(delimiter)
