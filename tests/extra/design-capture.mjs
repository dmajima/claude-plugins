// The entry point of mock-capture. check-workspace.mjs is asked first, and Python starts only when it answers
// ok. Node's child process functions are replaced where a run has to be observed, so no interpreter, browser
// or network takes part. Positive controls weaken one line of a copy of launch.mjs and expect the checks to
// fail. Run: node tests/extra/design-capture.mjs [plugin directory] [path of bash]
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { delimiter, join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] ? resolve(process.argv[2]) : join(repo, 'plugins/project-harness')
const win = process.platform === 'win32'
const bash = process.argv[3] ?? (win ? undefined : 'bash')
const linux = process.platform === 'linux'
const scripts = folder => join(folder, 'skills/mock-capture/references/scripts/capture')
const recorded = JSON.parse(readFileSync(join(plugin, 'references/scripts/setup/browsers.json'), 'utf8'))
const environment = process.platform + '-' + process.arch
assert.ok(recorded.environments[environment], 'capture runs only on the environments of browsers.json: ' + environment)
// The record of environments is looked up in HOME, which is the sandbox here.
const account = join(repo, 'tests/extra/account-home.cjs')
const home = sandbox('design-capture-')
const forward = path => path.replaceAll('\\', '/')

const simulate = join(home, 'simulate.cjs')
writeFileSync(simulate, `'use strict'
const cp = require('node:child_process')
const fs = require('node:fs')
const plan = JSON.parse(process.env.SIMULATED)
const note = entry => fs.appendFileSync(plan.log, JSON.stringify(entry) + '\\n')
// The launcher's clock stands still except for the time that the check takes, so its limits are exact.
let spent = 0
performance.now = () => 1000 + spent
// Without a given answer the real check runs.
if (plan.report !== undefined) cp.execFileSync = (file, args, options) => {
  note({ kind: 'check', file, args, cwd: options.cwd, env: options.env, timeout: options.timeout })
  spent = plan.elapsed ?? 0
  if (plan.report === 'crash') throw Object.assign(Error('check'), { status: 2, stdout: '' })
  if (plan.report.ok === true) return JSON.stringify(plan.report)
  throw Object.assign(Error('check'), { status: 1, stdout: JSON.stringify(plan.report) })
}
cp.spawnSync = (file, args, options) => {
  note({ kind: 'python', file, args, cwd: options.cwd, env: options.env, stdio: options.stdio, timeout: options.timeout,
    killSignal: options.killSignal })
  return plan.python ?? { status: 0 }
}
for (const key of ['exec', 'execFile', 'execSync', 'fork', 'spawn']) cp[key] = () => { throw Error('unexpected child process') }
require('node:module').syncBuiltinESMExports()
`)

const base = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
  TEMP: process.env.TEMP, TMP: process.env.TMP, LANG: 'C.UTF-8' }
// Variables that would change the browser, its driver, Python or Node must not reach either child.
const noisy = { NODE_OPTIONS: '--no-warnings', NODE_PATH: home, NODE_TLS_REJECT_UNAUTHORIZED: '0',
  SELENIUM_REMOTE_URL: 'http://127.0.0.1:9', PLAYWRIGHT_BROWSERS_PATH: join(home, 'elsewhere'),
  PLAYWRIGHT_NODEJS_PATH: join(home, 'node'), PLAYWRIGHT_DOWNLOAD_HOST: 'https://example.invalid', PWDEBUG: '1',
  DEBUG: 'pw:*', DEBUGP: '1', HTTP_PROXY: 'http://127.0.0.1:9', HTTPS_PROXY: 'http://127.0.0.1:9', NO_PROXY: 'localhost',
  PYTHONPATH: home, PYTHONHOME: home, SSL_CERT_FILE: 'x', GIT_DIR: home, npm_config_prefix: home }
const allowed = ['PATH', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE', 'APPDATA',
  'LOCALAPPDATA', 'LANG', 'LC_ALL', 'NoDefaultCurrentDirectoryInExePath']
const sameName = (a, b) => win ? a.toLowerCase() === b.toLowerCase() : a === b
function onlyAllowed(env, more = []) {
  assert.deepEqual(Object.keys(env).filter(key => ![...allowed, ...more].some(name => sameName(name, key))), [])
  assert.equal(env.NoDefaultCurrentDirectoryInExePath, '1')
}

let runs = 0
function launch(folder, args, { report, python, env = {}, elapsed, known = true } = {}) {
  const log = join(home, 'calls-' + ++runs + '.jsonl')
  const preload = known ? ['--require', account] : []
  const result = spawnSync(process.execPath, [...preload, '--require', simulate, join(scripts(folder), 'launch.mjs'), ...args],
    { cwd: home, encoding: 'utf8', env: { ...base, ...env, SIMULATED: JSON.stringify({ log, report, python, elapsed }) } })
  assert.doesNotMatch(result.stderr, /unexpected child process|Error:/, args.join(' '))
  const calls = existsSync(log) ? readFileSync(log, 'utf8').trim().split('\n').map(line => JSON.parse(line)) : []
  const printed = result.stdout.trim() ? JSON.parse(result.stdout) : undefined
  return { status: result.status, printed, calls }
}
function stopped(result, error) {
  assert.equal(result.status, 2, JSON.stringify(result.printed))
  assert.deepEqual([result.printed.tool, result.printed.exitCode, result.printed.error], ['mock-capture', 2, error])
  assert.equal(result.calls.filter(call => call.kind === 'python').length, 0, 'Python must not start')
}

const root = join(home, '撮影 案件')
const state = join(root, '.agent/.local/plugins/design-bridge/capture')
const python = join(state, '.venv', win ? 'Scripts/python.exe' : 'bin/python')
const browsers = join(state, 'ms-playwright')
const ok = { ok: true, python, browsers, chromium: recorded.chromium, browserSha256: 'c'.repeat(64) }
const shell = join(browsers, recorded.environments[environment].folder,
  win ? 'chrome-headless-shell-win64/chrome-headless-shell.exe' : 'chrome-headless-shell-linux64/chrome-headless-shell')
const at = ['--project-root', root]
const forwarded = ['--task', '20261223_01_画面', '--screen', 'S001', '--screen', 'ログイン', '--width', '800',
  '--height', '600', '--no-full-page', '--settle-ms', '0', '--timeout-ms', '5000', '--replace',
  'S001=' + 'a'.repeat(64) + ':' + 'b'.repeat(64)]
// The same options as given: an inline value is written out again as two arguments.
const given = forwarded.toSpliced(forwarded.indexOf('--height'), 2, '--height=600')

// The launcher of a plugin folder, with the check and Python replaced.
function launcherChecks(folder, label) {
  const capture = scripts(folder)
  // A verified environment: the check gets the same project, and Python the fixed flags, paths and variables.
  const run = launch(folder, ['--project-root', [root, 'x', '..'].join('/'), ...given], { report: ok, env: noisy })
  assert.equal(run.status, 0, JSON.stringify(run.printed))
  assert.equal(run.printed, undefined)
  assert.deepEqual(run.calls.map(call => call.kind), ['check', 'python'])
  const [check, started] = run.calls
  assert.equal(check.file, process.execPath)
  assert.deepEqual(check.args, [join(folder, 'references/scripts/setup/check-workspace.mjs'), 'verify', '--project-root', root])
  assert.equal(check.cwd, capture)
  assert.equal(check.timeout, 300000)
  onlyAllowed(check.env)
  assert.equal(started.file, python)
  assert.equal(started.timeout, 540000)
  assert.equal(started.killSignal, 'SIGKILL')
  assert.deepEqual(started.args, ['-I', '-S', '-B', '-X', 'utf8', join(capture, 'capture.py'), join(state, '.venv'), shell,
    recorded.chromium, ok.browserSha256, '510', '--project-root', root, ...forwarded])
  assert.equal(started.cwd, capture)
  assert.deepEqual(started.stdio, ['ignore', 'inherit', 'inherit'])
  onlyAllowed(started.env, ['PLAYWRIGHT_BROWSERS_PATH'])
  assert.equal(started.env.PLAYWRIGHT_BROWSERS_PATH, browsers)
  assert.equal(started.env[win ? 'SystemRoot' : 'PATH'], win ? process.env.SystemRoot : process.env.PATH)

  // The time of the check comes out of the capture's share, and too little left starts nothing.
  const later = launch(folder, [...at, ...forwarded], { report: ok, elapsed: 100000 })
  assert.equal(later.calls[1].timeout, 440000)
  assert.equal(later.calls[1].args[10], '410')
  stopped(launch(folder, [...at, ...forwarded], { report: ok, elapsed: 490000 }), 'timeout')

  // An environment that does not pass the check stops here.
  for (const [report, reason] of [[{ ok: false, reason: 'There is no capture environment' }, 'There is no capture environment'],
    [{ ok: false, reason: 'The browser does not match the record' }, 'The browser does not match the record'],
    [{ ok: 'true', python, browsers, chromium: recorded.chromium }, 'The environment check gave no answer'],
    ['crash', 'The environment check gave no answer']]) {
    const refused = launch(folder, [...at, '--task', 't', '--screen', 'S001'], { report })
    stopped(refused, 'environment')
    assert.equal(refused.printed.reason, reason)
  }

  // The exit code of the capture is passed on. Anything else is an unexpected end.
  for (const status of [0, 1, 2, 3]) {
    const r = launch(folder, [...at, ...forwarded], { report: ok, python: { status } })
    assert.deepEqual([r.status, r.printed], [status, undefined])
  }
  for (const [ended, error] of [[{ status: 5 }, 'capture'], [{ status: null, signal: 'SIGKILL' }, 'capture'],
    [{ status: null, error: { code: 'ENOENT' } }, 'capture'], [{ status: null, error: { code: 'ETIMEDOUT' } }, 'timeout']]) {
    const r = launch(folder, [...at, ...forwarded], { report: ok, python: ended })
    assert.deepEqual([r.status, r.printed.error], [2, error])
  }

  // An unexpected error is reported without its message.
  const bare = join(home, label + '-without-record')
  cpSync(folder, bare, { recursive: true })
  rmSync(join(bare, 'references/scripts/setup/browsers.json'))
  const broken = launch(bare, [...at, ...forwarded], { report: ok })
  stopped(broken, 'capture')
  assert.equal(broken.printed.reason, 'The capture could not be run')

  // Malformed options stop before anything is checked or started.
  for (const args of [[], ['--task', 't'], ['--project-root'], ['--project-root', 'relative'], ['--project-root', '.'],
    [...at, ...at], [...at, '--screen', 'a', '--width', '1', '--width', '2'], [...at, 'extra'], [...at, '--unknown', 'x'],
    [...at, '--task=--project-root=' + home], [...at, '--screen=-x'], [...at, '--', 'x'], [...at, '--no-full-page=1'],
    [...at, '--out-dir', home], [...at, '--executable-path', home],
    ...(win ? [['--project-root', 'C:relative'], ['--project-root', root.slice(2)]] : [])]) {
    const r = launch(folder, args, { report: ok })
    stopped(r, 'usage')
    assert.deepEqual(r.calls, [], args.join(' '))
  }
}

try {
  launcherChecks(plugin, 'plugin')

  // With the real check: no environment, or one this user never made, starts no Python. A program the project
  // places where the interpreter would be is not started either.
  const project = join(home, 'real project')
  mkdirSync(project)
  execFileSync('git', ['init', '-q'], { cwd: project })
  writeFileSync(join(project, '.gitignore'), '/.agent/.local/\n')
  const real = ['--project-root', project, '--task', '20261223_01_x', '--screen', 'S001']
  const absent = launch(plugin, real)
  stopped(absent, 'environment')
  assert.equal(absent.printed.reason, 'There is no capture environment')
  const forged = join(project, '.agent/.local/plugins/design-bridge/capture')
  mkdirSync(join(forged, '.venv', win ? 'Scripts' : 'bin'), { recursive: true })
  writeFileSync(join(forged, '.venv', win ? 'Scripts/python.exe' : 'bin/python'), 'planted')
  writeFileSync(join(forged, 'owner.json'), JSON.stringify({ plugin: 'design-bridge', id: '0'.repeat(32), folder: forged }))
  const unowned = launch(plugin, real)
  stopped(unowned, 'environment')
  assert.equal(unowned.printed.reason, 'This user has no record of it')
  // HOME naming another folder than the account's stops the check.
  const moved = launch(plugin, real, { known: false })
  stopped(moved, 'environment')
  assert.match(moved.printed.reason, /differs from the home folder of this account/)

  if (bash) {
    // The shell entry point passes the arguments on, keeps the exit code and drops NODE_OPTIONS. The node
    // wrapper on PATH keeps HOME as the account's home folder.
    const bin = join(home, 'bin')
    mkdirSync(bin)
    writeFileSync(join(bin, 'node'), '#!/bin/sh\nexec "' + forward(process.execPath) + '" --require "' + forward(account) + '" "$@"\n', { mode: 0o755 })
    const shellEnv = { ...base, PATH: bin + delimiter + base.PATH }
    const entry = forward(join(scripts(plugin), 'run_via_job.sh'))
    for (const [args, expected] of [[['--project-root', 'relative'], ['usage']], [real, ['environment', 'This user has no record of it']]]) {
      const r = spawnSync(bash, [entry, ...args], { cwd: home, encoding: 'utf8', env: { ...shellEnv, NODE_OPTIONS: '--require=' + forward(join(home, 'missing.js')) } })
      assert.equal(r.status, 2, r.stdout + r.stderr)
      const printed = JSON.parse(r.stdout)
      assert.equal(printed.error, expected[0], r.stdout)
      if (expected[1]) assert.equal(printed.reason, expected[1])
    }
    // The limit of the entry point becomes a summary, also when the process has to be killed. On Linux the
    // stand-in also starts a child of its own, as the capture starts Python and the browser, and the limit has
    // to reach it too. One that ended but is not reaped yet only has an entry with state Z or X.
    // GNU timeout sends both of its signals to the process group; the uutils one of newer Ubuntu releases
    // sends SIGTERM to the group, but the last SIGKILL to its own child only.
    const gnu = linux && spawnSync(bash, ['-c', 'timeout --version'], { encoding: 'utf8', env: base }).stdout.includes('GNU coreutils')
    const running = pid => {
      try {
        const state = readFileSync('/proc/' + pid + '/stat', 'utf8')
        return !'ZX'.includes(state[state.lastIndexOf(')') + 2])
      } catch { return false }
    }
    const stays = pid => {
      for (let i = 0; i < 50 && running(pid); i++) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 100)
      return running(pid)
    }
    // Whether a child of the stand-in is still running after the limit (Linux only). ignores: what ignores
    // SIGTERM, nothing, the stand-in, or the stand-in and its child.
    function limited(name, ignores, change = source => source) {
      const slow = join(home, 'slow-' + name)
      cpSync(plugin, slow, { recursive: true })
      const file = join(scripts(slow), 'run_via_job.sh')
      const source = readFileSync(file, 'utf8')
      assert.ok(source.includes('limit=600') && source.includes('--kill-after=30'))
      writeFileSync(file, change(source.replace('limit=600', 'limit=3').replace('--kill-after=30', '--kill-after=2')))
      const pidFile = join(home, name + '.pid')
      const deaf = "process.on('SIGTERM', () => {})\n"
      const sleeps = 'setTimeout(() => {}, 60000)\n'
      const child = !linux ? '' : "import { spawn } from 'node:child_process'\nimport { writeFileSync } from 'node:fs'\n" +
        'const child = spawn(process.execPath, ["-e", ' + JSON.stringify((ignores === 'both' ? deaf : '') + sleeps) +
        '], { stdio: "ignore" })\nwriteFileSync(' + JSON.stringify(pidFile) + ', String(child.pid))\n'
      writeFileSync(join(scripts(slow), 'launch.mjs'), child + (ignores === 'nothing' ? '' : deaf) + sleeps)
      const r = spawnSync(bash, [forward(file)], { cwd: home, encoding: 'utf8', env: base, timeout: 60000 })
      assert.equal(r.status, 2, name + ' ' + r.stdout + r.stderr)
      assert.deepEqual(JSON.parse(r.stdout), { tool: 'mock-capture', exitCode: 2, error: 'timeout' }, name)
      if (!linux) return false
      const pid = Number(readFileSync(pidFile, 'utf8'))
      assert.ok(pid > 1, name + ': the stand-in did not start its child')
      const left = stays(pid)
      if (left) process.kill(pid, 'SIGKILL')
      return left
    }
    for (const [name, ignores] of [['limit', 'nothing'], ['ignoring', 'stand-in']]) {
      assert.equal(limited(name, ignores), false, name + ': a process below the limit is still running')
    }
    if (linux) {
      // A child that ignores SIGTERM too needs the SIGKILL to reach the group.
      if (gnu) assert.equal(limited('deaf', 'both'), false, 'deaf: the last SIGKILL did not reach the process group')
      else console.log('SKIP the SIGKILL after the limit: this timeout is not GNU and sends it to its own child only')
      // Positive control: a limit that signals only its own child leaves the child of that one running.
      const alone = source => {
        assert.ok(source.includes('timeout --kill-after'))
        return source.replace('timeout --kill-after', 'timeout --foreground --kill-after')
      }
      assert.equal(limited('foreground', 'stand-in', alone), true, 'a limit without its process group went unnoticed')
    }
  }

  // Positive controls: each change removes one defense of the launcher, and the checks above have to fail.
  const changes = [
    ['if (report?.ok !== true) return', 'if (report?.ok === false) return'],
    ['const budget = 540000', 'const budget = 539000'],
    ['env: { ...passed(), PLAYWRIGHT_BROWSERS_PATH: report.browsers }', 'env: { ...process.env, PLAYWRIGHT_BROWSERS_PATH: report.browsers }'],
    ['env: passed(), encoding', 'env: process.env, encoding'],
    ["'-S', ", ''],
    ['!options[token.name].multiple && ', 'false && '],
    ["token.value?.startsWith('-') || ", ''],
    [" || !absolute(values['project-root'])", ''],
    ["['--project-root', root] :", "['--project-root', token.value] :"],
    ['if (remaining < 60000) return', 'if (false) return'],
    ['Math.floor(remaining / 1000) - 30', 'Math.floor(remaining / 1000)'],
    [", killSignal: 'SIGKILL'", ''],
    ["try { start(request) } catch { stop('capture', 'The capture could not be run') }", 'start(request)']
  ]
  for (const [i, [before, after]] of changes.entries()) {
    const copy = join(home, 'changed-' + i)
    cpSync(plugin, copy, { recursive: true })
    const file = join(scripts(copy), 'launch.mjs')
    const source = readFileSync(file, 'utf8')
    assert.equal(source.split(before).length, 2, 'change ' + i + ' must match once: ' + before)
    writeFileSync(file, source.replace(before, () => after))
    assert.throws(() => launcherChecks(copy, 'changed-' + i), assert.AssertionError, 'change ' + i + ' went unnoticed: ' + before)
  }
  if (bash && !linux) console.log('SKIP processes left below the limit: looked for on Linux only, where timeout signals',
    'the process group; the timeout of Git Bash does not reach a native program below the one it started')
  console.log('PASS capture entry point: check first, one time budget, fixed flags and variables, exit codes, malformed',
    'options,', changes.length, 'weakened copies rejected' + (!bash ? ' (shell entry point skipped: pass the path of bash)' :
    ', shell entry point and its limit' + (linux ? ', nothing left running after it' : '')))
} finally {
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
