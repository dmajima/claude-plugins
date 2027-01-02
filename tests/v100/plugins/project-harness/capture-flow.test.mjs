// 撮影の全体の流れ。本物の Python と、ブラウザの代役を使う。部品とブラウザの段は代役で、何も取得しない。
// The whole path: setup with the package and browser steps simulated, then run_via_job.sh has check-workspace.mjs verify
// the environment, starts the virtual environment's Python with the fixed flags, and capture.py renders.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { appendFileSync, cpSync, existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join, resolve } from 'node:path'
import { test } from 'node:test'
import { bash, plugin, python, sandbox, withPython } from './support/place.mjs'

const win = process.platform === 'win32'
// The record of environments is looked up in HOME, which is the sandbox here.
const account = join(import.meta.dirname, 'support/account-home.cjs')
const home = sandbox('capture-flow-')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
  TEMP: process.env.TEMP, TMP: process.env.TMP, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1',
  // Should a stand-in ever fail to take its place, the real tool reaches nothing.
  HTTP_PROXY: 'http://127.0.0.1:9', HTTPS_PROXY: 'http://127.0.0.1:9' }
const write = (path, body) => {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, body)
}
const sha256 = data => createHash('sha256').update(data).digest('hex')
const forward = path => path.replaceAll('\\', '/')

test('撮影の全体の流れ: 構築、確認、描画、承認、記録', withPython, () => {
  const base = execFileSync(resolve(python), ['-I', '-X', 'utf8', '-c',
    "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8'); print(sys._base_executable)"],
  { encoding: 'utf8' }).trim()

  // The stand-in headless shell, recorded in a copy of the plugin, and the stand-in packages.
  const folder = 'chromium_headless_shell-1260'
  const shell = win ? 'chrome-headless-shell-win64/chrome-headless-shell.exe' : 'chrome-headless-shell-linux64/chrome-headless-shell'
  const downloads = { [folder + '/' + shell]: 'stand-in browser' }
  const tree = sha256(shell + '\0' + Buffer.byteLength(downloads[folder + '/' + shell]) + '\0' + sha256('stand-in browser') + '\n')
  const copy = join(home, 'plugin')
  cpSync(plugin, copy, { recursive: true })
  const setupFolder = join(copy, 'scripts/setup')
  writeFileSync(join(setupFolder, 'browsers.json'), JSON.stringify({ chromium: '161.0.8219.4', environments: {
    [process.platform + '-' + process.arch]: { revision: 1260, folder, files: 1, sha256: tree } } }))
  const packages = {
    'playwright/__init__.py': '',
    'playwright/__main__.py': '',
    'playwright/sync_api.py': readFileSync(join(import.meta.dirname, 'support/capture_driver.py'), 'utf8'),
    'playwright-1.66.1.dist-info/METADATA': 'playwright',
    'greenlet/__init__.py': '',
    'greenlet-3.5.6.dist-info/METADATA': 'greenlet'
  }
  // The interpreter and the virtual environment are real; the package and browser steps are not run.
  const simulate = join(home, 'simulate.cjs')
  writeFileSync(simulate, `'use strict'
const cp = require('node:child_process')
const fs = require('node:fs')
const { dirname, join } = require('node:path')
const real = cp.execFileSync
const plan = JSON.parse(process.env.SIMULATED)
const write = (path, body) => { fs.mkdirSync(dirname(path), { recursive: true }); fs.writeFileSync(path, body) }
cp.execFileSync = (file, args, options) => {
  if (file === 'git' || args.includes('-c') || args.includes('venv')) return real(file, args, options)
  const tool = args[args.indexOf('-m') + 1]
  const venv = dirname(dirname(file))
  const lib = process.platform === 'win32' ? 'Lib' : 'lib/' + fs.readdirSync(join(venv, 'lib')).find(name => name.startsWith('python3'))
  const site = join(venv, lib, 'site-packages')
  if (tool === 'ensurepip') { write(join(site, 'pip/__init__.py'), ''); write(join(site, 'pip-99.0.dist-info/METADATA'), 'pip') }
  if (tool === 'pip') for (const [name, body] of Object.entries(plan.packages)) write(join(site, name), body)
  if (tool === 'playwright') for (const [name, body] of Object.entries(plan.downloads)) write(join(options.env.PLAYWRIGHT_BROWSERS_PATH, name), body)
  return ''
}
require('node:module').syncBuiltinESMExports()
`)

  const project = join(home, '撮影 案件')
  const state = join(project, '.agent/.local/plugins/design-bridge/capture')
  const task = '20261223_01_撮影'
  const work = join(project, '.agent/.local/work', task)
  mkdirSync(project)
  execFileSync('git', ['init', '-q'], { cwd: project, env })
  write(join(project, '.gitignore'), '/.agent/.local/\n')
  write(join(work, 'progress.md'), '# 進捗\n')
  write(join(project, 'specs/screens/S001.md'), '# S001\n')
  const mock = '<!doctype html><meta charset="utf-8"><p>試験</p>\n'
  write(join(project, 'mocks/S001.html'), mock)

  const workspace = join(setupFolder, 'check-workspace.mjs')
  function setup(...args) {
    const r = spawnSync(process.execPath, ['--require', account, '--require', simulate, workspace, 'setup', '--project-root', project, ...args],
      { cwd: home, encoding: 'utf8', env: { ...env, SIMULATED: JSON.stringify({ packages, downloads }) } })
    assert.equal(r.status, 0, r.stdout + r.stderr)
    return r.stdout
  }
  const digest = /^Plan digest: ([0-9a-f]{64})$/m.exec(setup())[1]
  assert.match(setup('--python', base, '--allow-download', digest), /^Ready /m)

  const scripts = join(copy, 'skills/mock-capture/scripts/capture')
  // run_via_job.sh starts "node" from PATH; the wrapper keeps HOME as the account's home folder.
  const bin = join(home, 'bin')
  mkdirSync(bin)
  writeFileSync(join(bin, 'node'), '#!/bin/sh\nexec "' + forward(process.execPath) + '" --require "' + forward(account) + '" "$@"\n', { mode: 0o755 })
  function capture(...args) {
    const given = ['--project-root', project, '--task', task, ...args]
    const r = spawnSync(bash, [forward(join(scripts, 'run_via_job.sh')), ...given],
      { cwd: home, encoding: 'utf8', env: { ...env, PATH: bin + delimiter + env.PATH }, timeout: 600000 })
    assert.equal(r.stderr, '', r.stderr)
    const summary = JSON.parse(r.stdout)
    assert.equal(summary.exitCode, r.status, r.stdout)
    return summary
  }
  function verified() {
    const r = spawnSync(process.execPath, ['--require', account, workspace, 'verify', '--project-root', project], { cwd: home, encoding: 'utf8', env })
    return JSON.parse(r.stdout)
  }
  function bytecode(dir) {
    return readdirSync(dir, { withFileTypes: true }).some(entry => entry.name === '__pycache__' ||
      (entry.isDirectory() && bytecode(join(dir, entry.name))))
  }

  const image = join(project, 'specs/assets/S001.png')
  // The summary names the last line of the log by its digest. Only that line lists the files that were used.
  function logged(outcome) {
    const line = readFileSync(join(work, 'capture-log.jsonl'), 'utf8').trimEnd().split('\n').at(-1)
    assert.equal(outcome.recordSha256, sha256(line))
    assert.equal(Object.hasOwn(outcome, 'resources'), false)
    const { inputs, mockSha256, resources } = JSON.parse(line)
    assert.deepEqual([outcome.inputs, outcome.mockSha256], [inputs, mockSha256])
    return { inputs, mockSha256, resources }
  }
  const written = capture('--screen', 'S001')
  assert.deepEqual([written.exitCode, written.screens[0].result], [0, 'written'], JSON.stringify(written))
  assert.equal(readFileSync(image, 'utf8'), 'PNG S001.html')
  assert.deepEqual(logged(written.screens[0]), { inputs: 'current', mockSha256: sha256(mock), resources: [] })
  // Capture leaves the environment as recorded: no bytecode, so the next check still passes.
  assert.equal(bytecode(join(state, '.venv')), false)
  assert.equal(verified().ok, true, JSON.stringify(verified()))
  assert.equal(capture('--screen', 'S001').screens[0].result, 'unchanged')
  writeFileSync(image, 'edited by hand')
  const waiting = capture('--screen', 'S001')
  const [confirm] = waiting.screens
  assert.deepEqual([waiting.exitCode, confirm.result, confirm.existingSha256], [3, 'confirm', sha256('edited by hand')])
  assert.equal(readFileSync(image, 'utf8'), 'edited by hand')
  assert.equal(readFileSync(join(project, confirm.pendingImage), 'utf8'), 'PNG S001.html')
  const record = join(work, 'capture-pending/S001.json')
  const waits = { version: 1, task, screen: 'S001', existingSha256: confirm.existingSha256, pngSha256: confirm.pngSha256,
    mockSha256: sha256(mock), resources: [] }
  assert.equal(readFileSync(record, 'utf8'), JSON.stringify(waits) + '\n')
  // The approval passes through the shell unchanged, and the waiting bytes are put in place.
  const replaced = capture('--screen', 'S001', '--replace', 'S001=' + confirm.existingSha256 + ':' + confirm.pngSha256)
  assert.deepEqual([replaced.exitCode, replaced.screens[0].replaced, readFileSync(image, 'utf8')], [0, true, 'PNG S001.html'])
  assert.equal(existsSync(join(project, confirm.pendingImage)), false)
  assert.equal(existsSync(record), false)
  assert.deepEqual(logged(replaced.screens[0]), { inputs: 'current', mockSha256: sha256(mock), resources: [] })
  const lines = readFileSync(join(work, 'capture-log.jsonl'), 'utf8').trim().split('\n').map(line => JSON.parse(line))
  assert.deepEqual([lines.length, lines.at(-1).replaced, lines.at(-1).browserSha256], [4, true, tree])
  // A mock that changes while its image waits: the approved image is put in place, named as rendered from the old one.
  writeFileSync(image, 'edited again')
  const [again] = capture('--screen', 'S001').screens
  writeFileSync(join(project, 'mocks/S001.html'), mock + '<p>変更</p>\n')
  const late = capture('--screen', 'S001', '--replace', 'S001=' + again.existingSha256 + ':' + again.pngSha256)
  assert.deepEqual([late.exitCode, late.screens[0].result, readFileSync(image, 'utf8')], [0, 'written', 'PNG S001.html'])
  assert.deepEqual(logged(late.screens[0]), { inputs: 'changed', mockSha256: sha256(mock), resources: [] })
  writeFileSync(join(project, 'mocks/S001.html'), mock)

  // That Git does not ignore the local data stops neither the check nor the capture. That it tracks some of it stops both.
  const git = (...args) => execFileSync('git', args, { cwd: project, env })
  assert.ok(!Object.hasOwn(verified(), 'ignored'))
  write(join(project, '.gitignore'), '# none\n')
  assert.deepEqual([verified().ok, verified().ignored], [true, false])
  const open = capture('--screen', 'S001')
  assert.deepEqual([open.exitCode, open.screens[0].result], [0, 'unchanged'])
  git('add', '-f', '--', join(work, 'progress.md'))
  const tracked = capture('--screen', 'S001')
  assert.deepEqual([tracked.exitCode, tracked.error], [2, 'environment'])
  assert.match(tracked.reason, /Tracked local/)
  git('rm', '-q', '--cached', '--', join(work, 'progress.md'))
  write(join(project, '.gitignore'), '/.agent/.local/\n')

  // Positive control: without -B the capture refuses to run, before it could write bytecode into the environment.
  const launcher = join(scripts, 'launch.mjs')
  const original = readFileSync(launcher, 'utf8')
  writeFileSync(launcher, original.replace("'-B', ", ''))
  assert.deepEqual([capture('--screen', 'S001').error, bytecode(join(state, '.venv'))], ['launch', false])
  writeFileSync(launcher, original)

  // A changed driver is not started: the check fails first, and the change would leave a mark if it ran.
  const site = win ? join(state, '.venv/Lib/site-packages') :
    join(state, '.venv/lib', readdirSync(join(state, '.venv/lib')).find(name => name.startsWith('python3')), 'site-packages')
  const mark = join(home, 'ran')
  appendFileSync(join(site, 'playwright/sync_api.py'), '\nopen(' + JSON.stringify(mark) + ', "w", encoding="utf-8").close()\n')
  writeFileSync(image, 'kept')
  const refused = capture('--screen', 'S001')
  assert.deepEqual([refused.exitCode, refused.error, refused.reason],
    [2, 'environment', 'The installed packages do not match the record'])
  assert.equal(existsSync(mark), false)
  assert.equal(readFileSync(image, 'utf8'), 'kept')
})
