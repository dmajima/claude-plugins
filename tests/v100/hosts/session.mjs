// 実機に 1 つのプラグインを導入し、模擬のモデルで動かして、モデルと利用者に届いたものを集める。
import { spawn, execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { delimiter, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { listHooks, listSkills, profile, targetOf, trustHooks, windows } from './isolate.mjs'
import { mockModel } from './model.mjs'
import { traceNode } from './trace.mjs'

export const codexModel = 'gpt-5.5'
const here = dirname(fileURLToPath(import.meta.url))
const usual = '検体の手順を進めてください。'
const mock = url => ['-c', 'model_provider="mock"', '-c', `model_providers.mock={name="mock",wire_api="responses",base_url="${url}/v1",request_max_retries=0,stream_max_retries=0}`, '--disable', 'unbounded_connection_retries', '-m', codexModel, '-s', 'danger-full-access']

// folder は配布物（または旧構成の plugins/<名前>）のディレクトリ。空白と日本語を含むパスに写して、候補のカタログから導入する。
// trace なら、フックの入口を起こした記録を calls() で読めるようにする。
export async function openHost(host, folder, { name, env = {}, trust = true, trace = false, base = process.env.V100_TMP ?? tmpdir() } = {}) {
  const root = realpathSync.native(mkdtempSync(join(base, 'v100 空白-')))
  const traced = trace ? traceNode(join(root, '記録')) : null
  if (traced) env = { ...env, PATH: [traced.folder, env.PATH ?? process.env.PATH].join(delimiter) }
  const market = join(root, '候補 カタログ')
  const place = `packages/${name}`
  cpSync(folder, join(market, place), { recursive: true })
  const source = './' + place
  const catalog = host === 'claude'
    ? ['.claude-plugin/marketplace.json', { name: 'candidate', owner: { name: 'Example' }, plugins: [{ name, source, description: '候補' }] }]
    : ['.agents/plugins/marketplace.json', { name: 'candidate', plugins: [{ name, source: { source: 'local', path: source }, policy: { installation: 'AVAILABLE', authentication: 'ON_INSTALL' }, category: 'Productivity' }] }]
  mkdirSync(dirname(join(market, catalog[0])), { recursive: true })
  writeFileSync(join(market, catalog[0]), JSON.stringify(catalog[1]))
  const p = profile(root, host, env)
  const version = p.run('--version')
  p.run('plugin', 'marketplace', 'add', market)
  if (host === 'claude') p.run('plugin', 'install', `${name}@candidate`)
  else p.run('plugin', 'add', `${name}@candidate`, '--json')
  const hooks = host === 'codex' ? (trust ? await trustHooks(p) : { before: await listHooks(p) }) : null
  const close = () => { for (let i = 0; i < 5; i++) try { return rmSync(root, { recursive: true, force: true }) } catch { Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 500) } }
  return { ...p, name, version, hooks, close, calls: traced?.calls ?? (() => []), target: targetOf[host], run: (steps, options) => runSession(p, steps, options), screen: (steps, wait, options) => readScreen(p, steps, wait, options), discover: () => discover(p, name) }
}

// 1 回の対話を最後まで動かす。{ code, sent（モデルへ送った要求の全文）, shown（利用者に見せる出力）, requests, events, stderr } を返す。
async function runSession(p, steps, { tools = 'Write,Edit,Bash', args = [], timeout = 150000, prompt = usual } = {}) {
  const model = await mockModel(p.host, steps)
  const line = p.host === 'claude'
    ? ['-p', prompt, '--output-format', 'stream-json', '--verbose', '--include-hook-events', '--no-session-persistence', '--strict-mcp-config', '--tools', tools, '--allowedTools', tools, '--setting-sources', 'user', '--model', 'sonnet', ...args]
    : ['exec', '--json', '--skip-git-repo-check', ...mock(model.url), ...args, prompt]
  const child = spawn(p.exe, line, { cwd: p.cwd, env: { ...p.env, ...(p.host === 'claude' && { ANTHROPIC_BASE_URL: model.url }) }, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
  let out = '', stderr = ''
  child.stdout.setEncoding('utf8').on('data', data => { out += data })
  child.stderr.setEncoding('utf8').on('data', data => { stderr += data })
  const timer = setTimeout(() => child.kill(), timeout)
  const code = await new Promise(done => child.on('close', done))
  clearTimeout(timer)
  model.close()
  const events = out.split('\n').filter(Boolean).flatMap(text => { try { return [JSON.parse(text)] } catch { return [] } })
  // Claude Code は、利用者の画面に出す行を informational の事象として書き出す。
  const shown = events.filter(event => event.type === 'system' && event.subtype === 'informational').map(event => event.content ?? event.message ?? JSON.stringify(event))
  return { code, sent: JSON.stringify(model.requests), requests: model.requests, side: model.side, events, shown, stderr }
}

// 対話の画面を読む。wait の文字が出るか、時間切れまで待つ。linger は、出た後も読み続ける秒数（後から出るものを見るため）。Linux は tmux、Windows は ConPTY（screen.py。V100_PYTHON に pywinpty と pyte の入った python を渡す）。
async function readScreen(p, steps, wait, { seconds = 90, linger = 0, prompt = usual } = {}) {
  const model = await mockModel(p.host, steps)
  const env = { ...p.env, TERM: 'xterm-256color' }
  delete env.NO_COLOR
  let command
  if (p.host === 'claude') {
    env.ANTHROPIC_BASE_URL = model.url
    // 初回の案内と信頼の確認を、使い捨ての設定の中だけで済ませておく。
    const file = join(p.config, '.claude.json')
    const config = existsSync(file) ? JSON.parse(readFileSync(file, 'utf8')) : {}
    const trusted = { hasTrustDialogAccepted: true, hasCompletedProjectOnboarding: true }
    const keys = [p.cwd, p.cwd.replaceAll('\\', '/')]
    Object.assign(config, { hasCompletedOnboarding: true, theme: 'dark', customApiKeyResponses: { approved: ['dummy'], rejected: [] }, projects: { ...config.projects, ...Object.fromEntries(keys.map(key => [key, { ...config.projects?.[key], ...trusted }])) } })
    writeFileSync(file, JSON.stringify(config))
    command = [p.exe, '--model', 'sonnet', '--permission-mode', 'acceptEdits', prompt]
  } else command = [p.exe, ...mock(model.url), '-c', `projects={${JSON.stringify(p.cwd)}={trust_level="trusted"}}`, '-a', 'never', prompt]
  try {
    return windows ? await windowsScreen(p, command, env, wait, seconds, linger) : await tmuxScreen(p, command, env, wait, seconds, linger)
  } finally { model.close() }
}

async function tmuxScreen(p, command, env, wait, seconds, linger) {
  const quote = text => "'" + text.replaceAll("'", "'\\''") + "'"
  const line = `cd ${quote(p.cwd)} && env -i ${Object.entries(env).map(([key, value]) => `${key}=${quote(value)}`).join(' ')} ${command.map(quote).join(' ')}`
  const socket = 'v100-' + process.pid
  const tmux = (...args) => execFileSync('tmux', ['-u', '-L', socket, ...args], { encoding: 'utf8', env: { ...process.env, LANG: 'C.UTF-8' } })
  tmux('new-session', '-d', '-x', '150', '-y', '60', 'sh', '-c', line + '; sleep 30')
  let screen = ''
  try {
    for (let i = 0; i < seconds; i++) {
      await new Promise(done => setTimeout(done, 1000))
      screen = tmux('capture-pane', '-p')
      if (screen.includes(wait)) break
      // Codex の、新しいモデルの案内。今のモデルを選ぶ。混んだ端末ではキーが届かないことがあるので、画面を見ながら押す。
      if (screen.includes('Use existing model')) tmux('send-keys', screen.includes('› 2. Use existing model') ? 'Enter' : 'Down')
    }
    if (linger) {
      await new Promise(done => setTimeout(done, linger * 1000))
      screen = tmux('capture-pane', '-p')
    }
  } finally { try { tmux('kill-server') } catch { /* 先に終わっている */ } }
  return screen.split('\n').map(text => text.trimEnd()).filter(Boolean).join('\n')
}

function windowsScreen(p, command, env, wait, seconds, linger) {
  if (!process.env.V100_PYTHON) return null
  const request = join(p.root, 'screen.json')
  writeFileSync(request, JSON.stringify({ command, env, cwd: p.cwd, wait, seconds, linger }))
  return new Promise((done, fail) => {
    const child = spawn(process.env.V100_PYTHON, ['-I', join(here, 'screen.py'), request], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
    let out = '', err = ''
    child.stdout.setEncoding('utf8').on('data', data => { out += data })
    child.stderr.setEncoding('utf8').on('data', data => { err += data })
    child.on('close', code => code === 0 ? done(out) : fail(Error(err || `screen.py が ${code} で終わった`)))
  })
}

// ホストが読み込んだと答えるもの。
async function discover(p, name) {
  if (p.host === 'claude') {
    const { events } = await runSession(p, [{ text: 'done' }], { tools: 'Read,Skill' })
    const init = events.find(event => event.type === 'system' && event.subtype === 'init') ?? {}
    const own = list => (list ?? []).map(item => typeof item === 'string' ? item : item.name).filter(item => item?.startsWith(name + ':')).sort()
    return { skills: own(init.skills), commands: own(init.slash_commands), agents: own(init.agents), plugins: (init.plugins ?? []).map(item => item.name).sort(), mcpServers: (init.mcp_servers ?? []).map(item => ({ name: item.name, status: item.status })) }
  }
  const skills = await listSkills(p)
  const hooks = await listHooks(p)
  return {
    skills: skills.skills.map(skill => skill.name).filter(skill => skill.startsWith(name + ':')).sort(), errors: skills.errors,
    hooks: hooks.hooks.map(hook => ({ event: hook.eventName, matcher: hook.matcher ?? null, timeout: hook.timeoutSec, trust: hook.trustStatus })), warnings: hooks.warnings, hookErrors: hooks.errors
  }
}
