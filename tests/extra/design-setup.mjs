// The capture environment of design-bridge. git runs for real. Python, venv, ensurepip, pip and the browser
// installer are replaced, and every network call throws, so no interpreter and no network take part.
import assert from 'node:assert/strict'
import { execFileSync, spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { appendFileSync, chmodSync, copyFileSync, cpSync, existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] && process.argv[2] !== '--links' ? resolve(process.argv[2]) : join(repo, 'plugins/design-bridge')
const links = process.argv.includes('--links')
const win = process.platform === 'win32'
// Also the home of the user, so the record of environments stays inside this sandbox.
const home = sandbox('design-setup-')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
  LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }
const options = { cwd: home, env, encoding: 'utf8', windowsHide: true }
const sha256 = data => createHash('sha256').update(data).digest('hex')
const write = (path, body) => {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, body)
}

// Stands in for the download, with the tools and lock folder that the installer leaves beside the headless shell.
const folder = 'chromium_headless_shell-1260'
const downloads = {
  [folder + '/INSTALLATION_COMPLETE']: '',
  [folder + '/shell-test/headless']: 'program',
  [folder + '/shell-test/locales/en-US.pak']: 'locale',
  'ffmpeg-1013/ffmpeg': 'tool',
  'winldd-1007/PrintDeps.exe': 'tool',
  '.links/0123456789': 'path'
}
const packages = {
  'playwright/__init__.py': 'playwright',
  'playwright-1.66.1.dist-info/METADATA': 'playwright',
  'greenlet/__init__.py': 'greenlet',
  'greenlet-3.5.6.dist-info/METADATA': 'greenlet'
}
const counted = Object.keys(downloads).filter(name => name.startsWith(folder + '/shell-test/'))
  .map(name => name.slice(folder.length + 1)).sort()
const tree = sha256(counted.map(name => name + '\0' + Buffer.byteLength(downloads[folder + '/' + name]) + '\0' +
  sha256(downloads[folder + '/' + name]) + '\n').join(''))
// A copy of the plugin that records the stand-in browser, optionally with more changes to its setup folder.
function copy(name, change) {
  const setupFolder = join(home, name, 'references/scripts/setup')
  cpSync(plugin, join(home, name), { recursive: true })
  writeFileSync(join(setupFolder, 'browsers.json'), JSON.stringify({ chromium: '161.0.8219.4', environments: {
    [process.platform + '-' + process.arch]: { revision: 1260, folder, files: counted.length, sha256: tree } } }))
  change?.(setupFolder)
  return join(setupFolder, 'check-workspace.mjs')
}
const script = copy('capture plugin')
const setupFolder = dirname(script)

const python = join(home, 'interpreter', win ? 'python.exe' : 'python3')
const sibling = join(home, 'interpreter', win ? 'python3.12.exe' : 'python3.12')
write(python, 'stand-in')
write(sibling, 'stand-in')
const simulate = join(home, 'simulated-tools.cjs')
writeFileSync(simulate, `'use strict'
const cp = require('node:child_process')
const fs = require('node:fs')
const { dirname, join } = require('node:path')
// Any connection fails, even if the caller catches the exception.
const block = (target, keys, label) => {
  for (const key of keys) target[key] = function () {
    fs.writeSync(2, 'network blocked: ' + label + '.' + key + '\\n')
    process.exitCode = 97
    throw Error('network blocked')
  }
}
block(require('node:net'), ['connect', 'createConnection', 'createServer'], 'net')
block(require('node:net').Socket.prototype, ['connect'], 'Socket')
block(require('node:tls'), ['connect'], 'tls')
block(require('node:http'), ['request', 'get'], 'http')
block(require('node:https'), ['request', 'get'], 'https')
block(require('node:http2'), ['connect'], 'http2')
block(require('node:dgram'), ['createSocket'], 'dgram')
block(require('node:dns'), ['lookup', 'resolve'], 'dns')
block(require('node:dns').promises, ['lookup', 'resolve'], 'dns.promises')
block(globalThis, ['fetch', 'WebSocket'], 'global')
const plan = JSON.parse(process.env.SIMULATED_TOOLS)
const real = cp.execFileSync
const windows = process.platform === 'win32'
const write = (path, body) => { fs.mkdirSync(dirname(path), { recursive: true }); fs.writeFileSync(path, body) }
cp.execFileSync = (file, args, options) => {
  if (file === 'git') {
    if (plan.gitError) throw Object.assign(Error('git'), { status: 128, stderr: plan.gitError })
    return real(file, args, options)
  }
  fs.appendFileSync(plan.log, JSON.stringify({ file, args, cwd: options.cwd, env: options.env }) + '\\n')
  if (args.includes('-c')) return JSON.stringify(plan.probe)
  const tool = args[args.indexOf('-m') + 1]
  if (tool === plan.fail) throw Error('Command failed: simulated ' + tool)
  const venv = tool === 'venv' ? args.at(-1) : dirname(dirname(file))
  const site = join(venv, windows ? 'Lib/site-packages' : 'lib/python3.12/site-packages')
  if (tool === 'venv') {
    write(join(venv, 'pyvenv.cfg'), 'home = ' + plan.home + '\\r\\nversion = 3.12.0\\r\\nexecutable = ' + plan.executable + '\\r\\n')
    if (windows) write(join(venv, 'Scripts/python.exe'), 'launcher')
    else {
      // The links that venv makes on Linux.
      fs.mkdirSync(join(venv, 'bin'))
      fs.symlinkSync(plan.probe.python, join(venv, 'bin/python3'))
      fs.symlinkSync('python3', join(venv, 'bin/python'))
      fs.mkdirSync(join(venv, 'lib'))
      fs.symlinkSync('lib', join(venv, 'lib64'))
    }
    fs.mkdirSync(site, { recursive: true })
  }
  if (tool === 'ensurepip') {
    write(join(site, 'pip/__init__.py'), 'pip')
    write(join(site, 'pip/__pycache__/init.pyc'), 'compiled')
    write(join(site, 'pip-99.0.dist-info/METADATA'), 'pip')
  }
  if (tool === 'pip') {
    for (const [name, body] of Object.entries(plan.packages)) write(join(site, name), body)
    write(join(venv, windows ? 'Scripts/playwright.exe' : 'bin/playwright'), 'entry point')
  }
  if (tool === 'playwright') {
    for (const [name, body] of Object.entries(plan.downloads)) write(join(options.env.PLAYWRIGHT_BROWSERS_PATH, name), body)
  }
  return ''
}
for (const key of ['exec', 'execFile', 'execSync', 'fork', 'spawn', 'spawnSync']) {
  cp[key] = () => { throw Error('unexpected child process') }
}
require('node:module').syncBuiltinESMExports()
`)
const probed = { version: [3, 12], python, ensurepip: true, bits64: true, freeThreaded: false }
let runs = 0
function run(args, { status = 0, stdout, stderr, tools = {}, extra = {}, tool = script, base = options } = {}) {
  const log = join(home, 'calls-' + ++runs + '.jsonl')
  const plan = { log, probe: probed, home: dirname(python), executable: python, downloads, packages, ...tools }
  const result = spawnSync(process.execPath, ['--require', simulate, tool, ...args],
    { ...base, env: { ...base.env, ...extra, SIMULATED_TOOLS: JSON.stringify(plan) } })
  const output = args.join(' ') + '\n' + result.stdout + result.stderr
  assert.equal(result.status, status, output)
  assert.doesNotMatch(result.stderr, /network blocked|unexpected child process/)
  if (stdout) assert.match(result.stdout, stdout, output)
  if (stderr) assert.match(result.stderr, stderr, output)
  const calls = existsSync(log) ? readFileSync(log, 'utf8').trim().split('\n').map(line => JSON.parse(line)) : []
  return { stdout: result.stdout, stderr: result.stderr, calls }
}

const site = join(home, '撮影 案件')
const state = join(site, '.agent/.local/plugins/design-bridge')
const capture = join(state, 'capture')
const marker = join(capture, 'owner.json')
const venv = join(capture, '.venv')
const inside = join(venv, win ? 'Scripts/python.exe' : 'bin/python')
const sitePackages = join(venv, win ? 'Lib/site-packages' : 'lib/python3.12/site-packages')
const records = join(home, '.agent/.local/plugins/design-bridge')
const recordFile = join(records, 'capture-environments.json')
const owned = () => JSON.parse(readFileSync(marker, 'utf8'))
const environments = () => existsSync(recordFile) ? JSON.parse(readFileSync(recordFile, 'utf8')).environments : {}
const entry = () => environments()[owned().id]
const git = (cwd, ...args) => execFileSync('git', args, { ...options, cwd })
function project(dir) {
  mkdirSync(dir, { recursive: true })
  git(dir, 'init', '-q')
  writeFileSync(join(dir, '.gitignore'), '/.agent/.local/\n')
}
const setup = (...more) => ['setup', '--project-root', site, ...more]
const teardown = (...more) => ['teardown', '--project-root', site, ...more]
const verify = ['verify', '--project-root', site]
const digest = ({ extra, tool } = {}) => /^Plan digest: ([0-9a-f]{64})$/m.exec(run(setup(), { extra, tool }).stdout)[1]
const approved = choice => ['--python', python, '--allow-download', digest(choice)]
const build = (choice = {}) => run(setup(...approved(choice)), { stdout: /^Ready /m, ...choice })
function checked(ok, choice = {}) {
  const r = run(verify, { status: ok ? 0 : 1, ...choice })
  const result = JSON.parse(r.stdout)
  assert.equal(result.ok, ok, r.stdout)
  assert.deepEqual(r.calls, [])
  return result
}
project(site)

// Only --project-root names the target, as an absolute path.
for (const args of [[], [site], ['status'], ['setup'], ['setup', site], ['setup', '-WorkDir', site], ['setup', '--work-dir', site],
  setup('-RequirementsPath', join(site, 'r.txt')), setup('-MinPythonVersion', '3.12'), setup('--skip-browser'), setup(site),
  setup('--project-root', site), ['setup', '--project-root', '--python'], setup('--python'), setup('--allow-download'),
  setup('--install-existing'), setup('--apply'), ['setup', '--project-root', '.'], ['setup', '--project-root', '撮影 案件'],
  teardown('--allow-download', 'x'), ['teardown', '-WorkDir', site], ['verify'], [...verify, '--apply'],
  ['verify', '--project-root', '.'], ...(win ? [['setup', '--project-root', site.slice(2)], ['setup', '--project-root', 'C:x']] : [])]) {
  assert.deepEqual(run(args, { status: 2, stderr: /Usage: setup_venv\.sh --project-root <absolute path>/ }).calls, [], args.join(' '))
}
assert.ok(!existsSync(join(site, '.agent')))

// The preview shows the whole plan, hides proxy credentials, and creates nothing.
const secrets = { HTTPS_PROXY: 'http://user:s3cret@proxy.example:8080', HTTP_PROXY: 'proxy.example:3128' }
const first = run(setup(), { stdout: /^Preview only/, extra: secrets })
for (const text of ['playwright 1.66.1, greenlet 3.5.6, Chromium headless shell 161.0.8219.4', 'pypi.org, files.pythonhosted.org',
  'cdn.playwright.dev, playwright.download.prss.microsoft.com', win ? 'ffmpeg, winldd' : 'ffmpeg',
  'HTTP proxy.example:3128, HTTPS proxy.example:8080', 'about 500 MB', capture,
  sha256(readFileSync(join(setupFolder, 'requirements.txt'))), sha256(readFileSync(join(setupFolder, 'browsers.json')))]) {
  assert.ok(first.stdout.includes(text), text)
}
assert.doesNotMatch(first.stdout, /s3cret|user:/)
assert.deepEqual(first.calls, [])
const plain = digest()
assert.equal(digest(), plain)
assert.notEqual(digest({ extra: secrets }), plain)
assert.notEqual(digest({ tool: copy('noted plugin', at => appendFileSync(join(at, 'requirements.txt'), '# note\n')) }), plain)
// --allow-download must repeat the digest of the plan as it is now.
for (const wrong of ['0'.repeat(64), digest({ extra: secrets })]) {
  assert.deepEqual(run(setup('--python', python, '--allow-download', wrong), { status: 1, stderr: /plan digest does not match/ }).calls, [])
}
run(setup('--allow-download', plain), { status: 1, stderr: /needs --python/ })
assert.ok(!existsSync(join(site, '.agent')) && !existsSync(recordFile))

// A given interpreter is a local file outside the project, and nothing runs while it is refused.
write(join(site, 'tools', basename(python)), 'inside')
for (const [value, message] of [[basename(python), /absolute path on a local drive/], ['bin/' + basename(python), /absolute path/],
  [join(home, 'missing', basename(python)), /does not name a file/], [dirname(python), /does not name a file/],
  [join(site, 'tools', basename(python)), /outside the project/], ...(win ? [[python.slice(2), /absolute path/],
    ['\\\\localhost\\share\\python.exe', /local drive/], ['\\\\?\\' + python, /local drive/], ['//localhost/share/python.exe', /local drive/]] : [])]) {
  for (const more of [[], ['--allow-download', plain]]) {
    assert.deepEqual(run(setup('--python', value, ...more), { status: 1, stderr: message }).calls, [], value)
  }
}
// What the interpreter says is checked before anything is created.
for (const [probe, message] of [[{ ...probed, version: [3, 11] }, /3\.12, 3\.13 or 3\.14 is required/],
  [{ ...probed, version: [3, 15] }, /is required/], [{ ...probed, version: [2, 7] }, /is required/], [{ ...probed, bits64: false }, /64-bit/],
  [{ ...probed, freeThreaded: true }, /free-threaded/], [{ ...probed, ensurepip: false }, /no ensurepip/],
  [{ ...probed, python: sibling }, /interpreter itself/], ['other', /did not answer/]]) {
  const r = run(setup('--python', python, '--allow-download', plain), { tools: { probe }, status: 1, stderr: message })
  assert.deepEqual(r.calls.map(call => call.args.slice(0, 4)), [['-I', '-X', 'utf8', '-c']])
}
assert.ok(!existsSync(join(site, '.agent')) && !existsSync(recordFile))

{
  // A program in the project must not start instead of git, and Python is never looked up by name. Windows also
  // searches the working directory, and every system resolves a relative PATH entry from it.
  const fakeGit = win ? join(process.env.SystemRoot, 'System32', 'where.exe') : '#!/bin/sh\nexit 3\n'
  const fakePython = win ? process.execPath : '#!/bin/sh\nexit 9\n'
  function plant(files, from, use) {
    for (const file of files) {
      const path = join(site, file)
      mkdirSync(dirname(path), { recursive: true })
      if (win) copyFileSync(from, path)
      else writeFileSync(path, from, { mode: 0o755 })
    }
    try { use() } finally {
      for (const file of files) rmSync(join(site, file), { recursive: true, maxRetries: 5, retryDelay: 200 })
    }
  }
  const relative = { ...options, env: { ...env, PATH: ['bin', env.PATH].join(win ? ';' : ':') } }
  const gits = win ? [['git.exe', options], ['git.com', options], ['bin/git.exe', relative]] : [['bin/git', relative]]
  const naive = "require('node:child_process').execFileSync('git', ['--version'], { stdio: 'ignore' })"
  for (const [file, base] of gits) plant([file], fakeGit, () => {
    const at = { ...base, cwd: site }
    assert.notEqual(spawnSync(process.execPath, ['-e', naive], at).status, 0, file + ' was not found')
    run(teardown(), { base: at, stdout: /^Absent / })
  })
  const pythons = win ? [[['python.exe'], options], [['bin/python.exe'], relative]] : [[['bin/python3', 'bin/python'], relative]]
  for (const [files, base] of pythons) plant(files, fakePython, () => {
    assert.deepEqual(run(setup('--allow-download', plain), { base: { ...base, cwd: site }, status: 1, stderr: /needs --python/ }).calls, [])
  })
}

// Old layouts beside the new folder are neither used nor removed.
const old = [join(state, '.venv/pyvenv.cfg'), join(state, 'pending.tsv'),
  join(site, '.claude/.local/plugins/design-bridge/.venv/pyvenv.cfg'), join(site, '.claude/design-bridge.json')]
for (const file of old) write(file, 'old')
// Only the listed variables and the fixed ones reach the children.
const noisy = { DEBUG_FILE: join(home, 'debug.log'), DEBUG: 'pw:*', NODE_OPTIONS: '--no-warnings', NODE_PATH: home,
  NODE_TLS_REJECT_UNAUTHORIZED: '0', SSL_CERT_FILE: 'x', REQUESTS_CA_BUNDLE: 'x', PIP_INDEX_URL: 'https://example.invalid',
  pip_extra_index_url: 'https://example.invalid', PIP_CONFIG_FILE: 'x', PYTHONPATH: home, PYTHONHOME: home,
  PLAYWRIGHT_DOWNLOAD_HOST: 'https://example.invalid', PLAYWRIGHT_BROWSERS_PATH: join(home, 'elsewhere'),
  npm_config_playwright_download_host: 'x', PWDEBUG: '1', SELENIUM_REMOTE_URL: 'http://127.0.0.1:9' }
const proxies = { HTTP_PROXY: 'http://127.0.0.1:9', HTTPS_PROXY: 'http://127.0.0.1:9', NO_PROXY: 'localhost' }
const built = build({ extra: { ...noisy, ...proxies }, tools: { probe: { ...probed, version: [3, 14] } } })
assert.equal(built.calls[0].file, python)
assert.deepEqual(built.calls[0].args.slice(0, 4), ['-I', '-X', 'utf8', '-c'])
assert.deepEqual(built.calls.slice(1).map(call => [call.file, ...call.args]), [
  [python, '-I', '-X', 'utf8', '-m', 'venv', '--without-pip', venv],
  [inside, '-I', '-X', 'utf8', '-m', 'ensurepip'],
  [inside, '-I', '-X', 'utf8', '-m', 'pip', 'install', '--require-hashes', '--only-binary=:all:', '--no-deps', '--no-compile',
    '--disable-pip-version-check', '--no-input', '-r', join(setupFolder, 'requirements.txt')],
  [inside, '-I', '-X', 'utf8', '-m', 'playwright', 'install', '--only-shell', 'chromium']])
const allowed = ['PATH', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'LANG',
  'LC_ALL', 'NoDefaultCurrentDirectoryInExePath', 'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy']
const fixed = { PLAYWRIGHT_BROWSERS_PATH: join(capture, 'ms-playwright'), PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS: '1',
  PLAYWRIGHT_SKIP_BROWSER_GC: '1', PIP_CONFIG_FILE: win ? 'nul' : '/dev/null' }
for (const call of built.calls) {
  assert.equal(call.cwd, setupFolder)
  assert.deepEqual(Object.keys(call.env).filter(key => !Object.hasOwn(fixed, key) &&
    !allowed.some(name => win ? name.toLowerCase() === key.toLowerCase() : name === key)), [])
  for (const [name, value] of Object.entries({ ...fixed, ...proxies, NoDefaultCurrentDirectoryInExePath: '1' })) {
    assert.equal(call.env[name], value, name)
  }
}
// The extra downloads and the compiled files are gone, and the record holds what was built.
assert.deepEqual(readdirSync(join(capture, 'ms-playwright')), [folder])
assert.ok(!existsSync(join(sitePackages, 'pip/__pycache__')))
assert.deepEqual(readdirSync(capture).sort(), ['.venv', 'ms-playwright', 'owner.json'])
const { id } = owned()
assert.match(id, /^[0-9a-f]{32}$/)
assert.deepEqual(owned(), { plugin: 'design-bridge', id, folder: capture })
const record = entry()
assert.deepEqual(Object.keys(record).sort(), ['browser', 'browsers', 'capture', 'created', 'home', 'invoked', 'project', 'python',
  'requirements', 'sitePackages', 'venvFiles'])
assert.deepEqual([record.project, record.capture, record.python, record.invoked, record.home], [site, capture, python, python, dirname(python)])
assert.equal(record.requirements, sha256(readFileSync(join(setupFolder, 'requirements.txt'))))
assert.equal(record.browsers, sha256(readFileSync(join(setupFolder, 'browsers.json'))))
assert.deepEqual(record.browser, { folder, files: counted.length, sha256: tree })
for (const key of ['sitePackages', 'venvFiles']) assert.match(record[key].sha256, /^[0-9a-f]{64}$/)
assert.ok(!Number.isNaN(Date.parse(record.created)))
assert.deepEqual(readdirSync(records), ['capture-environments.json'])

// A matching environment is kept without running anything, and verify says so.
for (const more of [[], ['--python', python], ['--allow-download', plain]]) {
  assert.deepEqual(run(setup(...more), { stdout: /^Preserved existing environment / }).calls, [])
}
const other = join(home, 'second', basename(python))
write(other, 'stand-in')
run(setup('--python', other), { status: 1, stderr: /another Python/ })
assert.deepEqual(checked(true), { ok: true, python: inside, browsers: join(capture, 'ms-playwright'), chromium: '161.0.8219.4' })
write(join(capture, 'ms-playwright', folder, 'DEPENDENCIES_VALIDATED'), '')
run(setup(), { stdout: /^Preserved/ })

// Anything that differs from the record makes it unowned: it is not used, run or removed.
function unowned(message) {
  const r = run(setup(), { status: 1, stderr: message })
  assert.match(r.stderr, /not used, run or removed/)
  assert.deepEqual(r.calls, [])
  assert.deepEqual(run(teardown('--apply'), { status: 1, stderr: /Refusing to remove/ }).calls, [])
  run(teardown(), { stdout: /--apply will refuse/ })
  assert.match(checked(false).reason, message)
  assert.ok(existsSync(marker))
}
function altered(path, body, message) {
  const before = existsSync(path) ? readFileSync(path) : null
  write(path, body)
  unowned(message)
  if (before === null) rmSync(path)
  else writeFileSync(path, before)
}
const binary = join(capture, 'ms-playwright', folder, 'shell-test/headless')
// A file that cannot be read is reported as such, not as a mismatch.
if (!win && process.getuid() !== 0) {
  const { mode } = statSync(binary)
  chmodSync(binary, 0)
  assert.match(checked(false).reason, /cannot be read \(EACCES\)/)
  chmodSync(binary, mode)
}
altered(binary, 'altered', /browser does not match/)
altered(join(dirname(binary), 'added.dll'), 'added', /browser does not match/)
mkdirSync(join(capture, 'ms-playwright/ffmpeg-1013'))
unowned(/browser does not match/)
rmSync(join(capture, 'ms-playwright/ffmpeg-1013'), { recursive: true })
altered(join(sitePackages, 'planted.pth'), 'import os', /installed packages do not match/)
altered(join(sitePackages, 'sitecustomize.py'), 'x', /installed packages do not match/)
altered(join(sitePackages, 'playwright/__init__.py'), 'altered', /installed packages do not match/)
write(join(sitePackages, 'playwright/__pycache__/x.pyc'), 'x')
unowned(/installed packages do not match/)
rmSync(join(sitePackages, 'playwright/__pycache__'), { recursive: true })
altered(join(venv, win ? 'Scripts/playwright.exe' : 'bin/playwright'), 'altered', /virtual environment changed/)
if (win) altered(inside, 'other launcher', /virtual environment changed/)
else {
  unlinkSync(inside)
  write(inside, 'program')
  unowned(/virtual environment changed/)
  rmSync(inside)
  symlinkSync('python3', inside)
}
altered(join(venv, 'pyvenv.cfg'), 'home = ' + site + '\nexecutable = ' + python + '\n', /virtual environment changed/)
altered(join(venv, 'pyvenv.cfg'), 'home = ' + dirname(python) + '\n', /virtual environment changed/)
if (win) altered(join(venv, 'pyvenv.cfg'), 'home = \\\\localhost\\share\nexecutable = ' + python + '\n', /virtual environment changed/)
const mine = owned()
for (const [data, message] of [[{ ...mine, id: '0'.repeat(32) }, /no record of it/], [{ ...mine, folder: join(site, 'x') }, /no owner marker/],
  [{ ...mine, plugin: 'other' }, /no owner marker/], [{ ...mine, id: '__proto__' }, /no owner marker/],
  ...(win ? [[{ ...mine, folder: '\\\\?\\' + capture }, /no owner marker/]] : [])]) {
  writeFileSync(marker, JSON.stringify(data))
  unowned(message)
}
// A relative folder would match when run from the project, so only a full local path is accepted.
writeFileSync(marker, JSON.stringify({ ...mine, folder: '.agent/.local/plugins/design-bridge/capture' }))
assert.deepEqual(run(setup(), { base: { ...options, cwd: site }, status: 1, stderr: /no owner marker/ }).calls, [])
writeFileSync(marker, JSON.stringify(mine) + '\n')
const saved = readFileSync(recordFile, 'utf8')
for (const [edit, message] of [[(e, all) => { delete all[mine.id] }, /no record of it/],
  [e => { e.project = join(home, 'elsewhere') }, /names another folder/], [e => { e.capture = join(home, 'elsewhere') }, /names another folder/],
  [e => { e.python = join(site, 'tools', basename(python)) }, /not a local path outside/], [e => { e.home = join(site, 'tools') }, /not a local path outside/],
  [e => { e.python = sibling }, /virtual environment changed/], [e => { e.browser.sha256 = '0'.repeat(64) }, /browser does not match/],
  [e => { e.sitePackages.sha256 = '0'.repeat(64) }, /installed packages do not match/],
  [e => { e.venvFiles.sha256 = '0'.repeat(64) }, /virtual environment changed/],
  ...(win ? [[e => { e.python = '\\\\localhost\\share\\python.exe' }, /not a local path outside/]] : [])]) {
  const data = JSON.parse(saved)
  edit(data.environments[mine.id], data.environments)
  writeFileSync(recordFile, JSON.stringify(data))
  unowned(message)
}
writeFileSync(recordFile, '{')
run(setup(), { status: 1, stderr: /cannot be read/ })
writeFileSync(recordFile, saved)
run(setup(), { stdout: /^Preserved/ })

// A copy of the project, with a program and a startup file planted in its capture/, is never used.
const forged = join(home, 'forged project')
const forgedCapture = join(forged, '.agent/.local/plugins/design-bridge/capture')
project(forged)
cpSync(join(site, '.agent'), join(forged, '.agent'), { recursive: true, verbatimSymlinks: true })
const planted = join(forgedCapture, '.venv', win ? 'Lib/site-packages/planted.pth' : 'lib/python3.12/site-packages/planted.pth')
write(planted, 'import os')
if (win) write(join(forgedCapture, '.venv/Scripts/python.exe'), 'planted')
for (const [data, message] of [[null, /no owner marker/], [{ ...mine, folder: forgedCapture }, /names another folder/],
  [{ ...mine, id: 'f'.repeat(32), folder: forgedCapture }, /no record of it/]]) {
  if (data) writeFileSync(join(forgedCapture, 'owner.json'), JSON.stringify(data))
  for (const args of [['setup', '--project-root', forged], ['setup', '--project-root', forged, '--python', python, '--allow-download', plain],
    ['teardown', '--project-root', forged, '--apply']]) {
    assert.deepEqual(run(args, { status: 1, stderr: message }).calls, [])
  }
  run(['verify', '--project-root', forged], { status: 1, stdout: /"ok":false/ })
}
assert.ok(existsSync(planted))
run(setup(), { stdout: /^Preserved/ })

// Another definition: the environment is intact, so it is not used but can be removed and built again.
const edited = copy('edited plugin', at => appendFileSync(join(at, 'requirements.txt'), '# note\n'))
run(setup(), { tool: edited, status: 1, stderr: /another definition/ })
assert.match(checked(false, { tool: edited }).reason, /another definition/)
run(teardown(), { tool: edited, stdout: /^Preview only, --apply required / })
assert.deepEqual(run(teardown('--apply'), { tool: edited, stdout: /^Removed / }).calls, [])
assert.ok(!existsSync(capture))
assert.deepEqual(environments(), {})
for (const file of old) assert.equal(readFileSync(file, 'utf8'), 'old', file)
run(teardown('--apply'), { stdout: /^Absent / })
assert.match(checked(false).reason, /no capture environment/)

// A failed build stays unready and can be removed.
for (const [tools, message] of [[{ fail: 'venv' }, /simulated venv/], [{ fail: 'ensurepip' }, /simulated ensurepip/],
  [{ fail: 'pip' }, /simulated pip/], [{ fail: 'playwright' }, /simulated playwright/],
  [{ downloads: { ...downloads, [folder + '/shell-test/headless']: 'other' } }, /downloaded browser does not match/],
  [{ downloads: { ...downloads, 'chromium-1260/chrome': 'full' } }, /Unexpected downloads/],
  [{ packages: { ...packages, 'requests-2.32.0.dist-info/METADATA': 'x' } }, /Unexpected packages/],
  [{ packages: { ...packages, 'playwright-1.66.0.dist-info/METADATA': 'x' } }, /Unexpected packages/],
  [{ packages: { ...packages, 'distutils-precedence.pth': 'import x' } }, /startup files/],
  [{ packages: { ...packages, 'usercustomize.py': 'x' } }, /startup files/]]) {
  const r = run(setup(...approved()), { tools, status: 1, stderr: message })
  assert.match(r.stderr, /Setup did not finish\. To rebuild/)
  assert.equal(entry().browser, null)
  assert.deepEqual(run(setup(), { status: 1, stderr: /incomplete/ }).calls, [])
  assert.match(checked(false).reason, /incomplete/)
  run(teardown('--apply'), { stdout: /^Removed / })
  assert.deepEqual(environments(), {})
}
// An unfinished environment is removed only while the virtual environment matches the record.
run(setup(...approved()), { tools: { fail: 'pip' }, status: 1, stderr: /simulated pip/ })
const config = readFileSync(join(venv, 'pyvenv.cfg'))
writeFileSync(join(venv, 'pyvenv.cfg'), 'home = interpreter\nexecutable = interpreter/' + basename(python) + '\n')
run(teardown('--apply'), { status: 1, stderr: /virtual environment changed/ })
writeFileSync(join(venv, 'pyvenv.cfg'), config)
run(teardown('--apply'), { stdout: /^Removed / })
// A virtual environment made from another interpreter is left for the user to check.
run(setup(...approved()), { tools: { executable: sibling }, status: 1, stderr: /does not use the given Python/ })
run(teardown('--apply'), { status: 1, stderr: /virtual environment changed/ })
rmSync(capture, { recursive: true })

// A removal that stops part way can be repeated.
build()
if (win) {
  const holder = spawn(process.execPath, ['-e', 'setTimeout(() => {}, 60000)'], { cwd: join(venv, 'Scripts'), env, stdio: 'ignore' })
  run(teardown('--apply'), { status: 1, stderr: /Removal stopped/ })
  holder.kill()
  await once(holder, 'exit')
} else if (process.getuid() !== 0) {
  chmodSync(venv, 0o500)
  run(teardown('--apply'), { status: 1, stderr: /Removal stopped/ })
  chmodSync(venv, 0o700)
}
run(teardown('--apply'), { stdout: /^Removed / })
assert.deepEqual(environments(), {})

// The project is a local Git repository root that ignores .agent/.local/ and does not hold the user's record.
writeFileSync(join(site, '.gitignore'), '/.agent/.local/\n!/.agent/.local/\n')
for (const args of [setup(), teardown()]) run(args, { status: 1, stderr: /ignored and untracked/ })
assert.match(checked(false).reason, /ignored and untracked/)
writeFileSync(join(site, '.gitignore'), '/.agent/.local/\n')
git(site, 'add', '-f', '--', '.agent/.local/plugins/design-bridge/pending.tsv')
run(setup(), { status: 1, stderr: /ignored and untracked/ })
git(site, 'rm', '--cached', '-q', '--', '.agent/.local/plugins/design-bridge/pending.tsv')
for (const dir of [join(site, 'tools'), join(home, 'no project')]) {
  run(['setup', '--project-root', dir], { status: 1, stderr: /root of a Git repository/ })
}
run(setup(), { base: { ...options, env: { ...env, PATH: join(home, 'no programs') } }, status: 1, stderr: /git was not found/ })
run(setup(), { tools: { gitError: 'fatal: detected dubious ownership in repository' }, status: 1, stderr: /safe\.directory/ })
for (const user of [site, join(site, 'user')]) {
  run(setup(), { base: { ...options, env: { ...env, HOME: user, USERPROFILE: user } }, status: 1, stderr: /record folder of this user/ })
}
mkdirSync(join(records, 'capture-environments.lock'))
run(setup(...approved()), { status: 1, stderr: /Another setup is writing the record/ })
assert.ok(!existsSync(join(capture, '.venv')))
rmSync(join(records, 'capture-environments.lock'), { recursive: true })
const unsupported = copy('unsupported plugin', at => writeFileSync(join(at, 'browsers.json'), JSON.stringify({ environments: {} })))
for (const more of [[], ['--python', python, '--allow-download', plain]]) {
  assert.deepEqual(run(setup(...more), { tool: unsupported, status: 1, stderr: /No recorded browser digest/ }).calls, [])
}
rmSync(capture, { recursive: true, force: true })
// Windows paths are compared without regard to case, and the record keeps the real one.
if (win) {
  build()
  run(['setup', '--project-root', site.toUpperCase()], { stdout: /^Preserved/ })
  run(['verify', '--project-root', site.toLowerCase()], { stdout: /"ok":true/ })
  run(teardown('--apply'), { stdout: /^Removed / })
}

if (links) {
  const outside = join(home, '撮影の外')
  write(join(outside, 'keep'), 'keep')
  const kind = win ? 'junction' : 'dir'
  build()
  for (const at of ['linked', '.venv/linked', 'ms-playwright/' + folder + '/linked', ...(win ? [] : ['.venv/bin/linked', '.venv/lib64'])]) {
    const link = join(capture, at)
    if (at === '.venv/lib64') unlinkSync(link)
    symlinkSync(outside, link, kind)
    unowned(/It has links/)
    unlinkSync(link)
    if (at === '.venv/lib64') symlinkSync('lib', link)
  }
  // Many links are listed briefly.
  for (let i = 0; i < 7; i++) symlinkSync(outside, join(capture, 'linked' + i), kind)
  run(teardown('--apply'), { status: 1, stderr: /"[^"]+linked0", .* and 2 more/ })
  for (let i = 0; i < 7; i++) unlinkSync(join(capture, 'linked' + i))
  // Links on the way to the project, the environment, the interpreter or the record are refused.
  const linked = join(home, '別の案件')
  project(linked)
  for (const at of ['.agent', '.agent/.local/plugins/design-bridge', '.agent/.local/plugins/design-bridge/capture',
    '.agent/.local/plugins/design-bridge/capture/ms-playwright']) {
    const link = join(linked, at)
    mkdirSync(dirname(link), { recursive: true })
    symlinkSync(outside, link, kind)
    for (const args of [['setup', '--project-root', linked], ['teardown', '--project-root', linked, '--apply']]) {
      run(args, { status: 1, stderr: /in the way/ })
    }
    unlinkSync(link)
    rmSync(join(linked, '.agent'), { recursive: true, force: true })
  }
  const alias = join(home, 'project alias')
  symlinkSync(site, alias, kind)
  run(['setup', '--project-root', alias], { status: 1, stderr: /in the way/ })
  const tools = join(home, 'tool alias')
  symlinkSync(join(site, 'tools'), tools, kind)
  run(setup('--python', join(tools, basename(python))), { status: 1, stderr: /outside the project/ })
  const moved = join(home, 'moved records')
  renameSync(records, moved)
  symlinkSync(moved, records, kind)
  run(setup(), { status: 1, stderr: /in the way of the record folder/ })
  unlinkSync(records)
  renameSync(moved, records)
  assert.deepEqual(readdirSync(outside), ['keep'])
  run(teardown('--apply'), { stdout: /^Removed / })
}
console.log('PASS capture setup: plan approval, interpreter, child environment, record ownership, content checks,',
  'verify and removal' + (links ? ', links' : ''))
