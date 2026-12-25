// What the acceptance tests share: project-harness from the outside. Every call starts one of the entries that the
// skills and the hosts name, as a process of its own, for a project of fixtures.mjs. A call may change files only
// when the test says so. No module of the plugin is imported, so the tests cannot repeat its judgement.
import assert from 'node:assert/strict'
import { spawn, spawnSync } from 'node:child_process'
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, readlinkSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join, posix } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'
import { digest } from './fixtures.mjs'

export const plugin = join(repo, 'plugins/project-harness')
export const hosts = ['claude', 'codex']
export const forward = path => path.replaceAll('\\', '/')
export const refs = '.agent/references/'
export const paths = { state: refs + '.sync-state.json', registry: refs + 'design/screens.json', index: refs + 'design/README.md',
  parent: refs + 'README.md', spec: refs + 'specs/login-screen.md', tokens: 'mocks/_tokens.html', layout: 'mocks/_layout.html' }
export const [S1, S2, S3] = ['S001_login', 'S002_reset', 'S003_menu']
export const doc = id => `specs/screens/${id}.md`, html = id => `mocks/${id}.html`, png = id => `specs/assets/${id}.png`
// The words of the instruction (chapters 2 and 3, chapter 4 work 3) that a user has to read.
export const words = { unchanged: '記録時から変更なし', documentChanged: '設計書変更・モック要確認', mockToCheck: 'モック要確認',
  compare: '突合', capture: '再撮影候補', difference: '差分確認', unverified: '未照合', unknown: '未確認', noMock: '未作成', noImage: '未撮影' }

// The values of a record that chapter 3 of the instruction names. What else a record holds is the plugin's own affair.
export const named = {
  mock: ({ specSha256, screenSha256, tokensSha256, layoutSha256, htmlSha256 }) => ({ specSha256, screenSha256, tokensSha256, layoutSha256, htmlSha256 }),
  capture: ({ htmlSha256, pngSha256, resources }) => ({ htmlSha256, pngSha256, resources })
}

// { path: SHA-256 } of everything below a folder: '' for a folder, and a link by its target, without following it.
// Git writes its index and objects on its own.
export function snapshot(root) {
  const found = {}
  const walk = (folder, prefix) => {
    for (const name of readdirSync(folder)) {
      const [path, full] = [prefix + name, join(folder, name)]
      if (['.git/index', '.git/objects'].includes(path)) continue
      const info = lstatSync(full)
      found[path] = info.isSymbolicLink() ? 'link to ' + readlinkSync(full) : info.isDirectory() ? '' : digest(readFileSync(full))
      if (found[path] === '') walk(full, path + '/')
    }
  }
  walk(root, '')
  return found
}
export const changed = (before, after) =>
  [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(path => before[path] !== after[path]).sort()

// The record of capture environments lies in the home folder of the account. The scripts start node by its name, so a
// wrapper lets the sandbox stand in for that folder in every process of theirs, and can load more before they run.
// Returns the PATH that finds it.
export function accountHome(space, bash, name = 'bin', ...preloads) {
  const bin = join(space.home, name)
  mkdirSync(bin)
  const required = [join(repo, 'tests/extra/account-home.cjs'), ...preloads].map(file => ' --require "' + forward(file) + '"').join('')
  writeFileSync(join(bin, 'node'), '#!/bin/sh\nexec "' + forward(process.execPath) + '"' + required + ' "$@"\n', { mode: 0o755 })
  return [bin, dirname(bash), space.env.PATH].join(delimiter)
}

// A disk for the calls to work on, as a file for node to load first. REFUSES names the end of a path that no file can
// be put in. MEET names a folder where a process that is about to put a file in its place waits until another one is
// about to do so too, for three seconds at most. Then they go on, one right after the other.
export function disk(space) {
  const file = join(space.home, 'disk.cjs')
  writeFileSync(file, `'use strict'
const fs = require('node:fs')
const { join } = require('node:path')
const { MEET, REFUSES } = process.env
const { renameSync } = fs
const wait = ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
fs.renameSync = (from, to) => {
  if (REFUSES && String(to).split(/[\\\\/]/).join('/').endsWith(REFUSES)) throw Object.assign(Error('refused'), { code: 'EACCES' })
  if (MEET) {
    fs.writeFileSync(join(MEET, String(process.pid)), '')
    for (let i = 0; i < 60 && fs.readdirSync(MEET).length < 2; i++) wait(50)
    if (fs.readdirSync(MEET).sort()[0] !== String(process.pid)) wait(200)
  }
  return renameSync(from, to)
}
require('node:module').syncBuiltinESMExports()
`)
  return file
}

// Returns what makes the calls for a project. space is the workspace of fixtures.mjs, bash an absolute path.
export function entrances(space, bash) {
  const shell = { PATH: dirname(bash) + delimiter + space.env.PATH }
  // Claude Code names the plugin and the project. Codex names the plugin and starts in the project.
  const names = (root, host) => host === 'codex' ? { PLUGIN_ROOT: forward(plugin) } :
    { CLAUDECODE: '1', CLAUDE_PLUGIN_ROOT: forward(plugin), CLAUDE_PROJECT_DIR: forward(root) }

  return project => {
    const { root } = project
    const full = path => join(root, path)
    const text = path => project.read(path).toString('utf8')

    function call(file, args, { host = 'claude', status = 0, says, writes, cwd = space.home, env, input } = {}) {
      const before = snapshot(root)
      const run = spawnSync(file, args, { cwd, input, encoding: 'utf8', windowsHide: true, maxBuffer: 1 << 28,
        env: { ...space.env, ...names(root, host), ...env } })
      const all = run.stdout + run.stderr
      assert.ok([status].flat().includes(run.status), `exit ${run.status} instead of ${status}: ${args.join(' ')}\n${all}`)
      for (const pattern of [says ?? []].flat()) assert.match(run.stderr || run.stdout, pattern)
      if (!writes) assert.deepEqual(changed(before, snapshot(root)), [], 'nothing may be written by: ' + args.join(' '))
      return run
    }
    const command = (name, args, preload) =>
      [...(preload ? ['--require', preload] : []), join(plugin, 'references/scripts', name), ...args, '--root', root]
    // The answer of a script is JSON. A refusal leaves it out, and the reason is what is returned.
    const script = name => (args, { preload, ...options } = {}) => {
      const { stdout, stderr } = call(process.execPath, command(name, args, preload), options)
      return stdout ? JSON.parse(stdout) : stderr
    }
    const [screens, harness, design, work] = ['screens.mjs', 'harness.mjs', 'local-design.mjs', 'work.mjs'].map(script)

    // One call of each host, which meet right before they write. Returns the exit status and the output of both.
    function together(name, calls) {
      const [preload, MEET] = [disk(space), mkdtempSync(join(space.home, 'meet-'))]
      return Promise.all(calls.map((args, i) => new Promise((resolve, reject) => {
        const child = spawn(process.execPath, command(name, args, preload),
          { cwd: space.home, windowsHide: true, env: { ...space.env, ...names(root, hosts[i]), MEET } })
        let output = ''
        for (const stream of [child.stdout, child.stderr]) stream.setEncoding('utf8').on('data', part => { output += part })
        child.on('error', reject).on('close', status => resolve({ status, output }))
      })))
    }

    // Shows the plan of a command, and applies the plan that was shown. Only the files of the plan may change.
    function apply(...args) {
      const plan = screens(args)
      const before = snapshot(root)
      screens([...args, '--apply', '--expect', plan.plan], { writes: true })
      const wrote = changed(before, snapshot(root)).filter(path => !lstatSync(full(path)).isDirectory())
      assert.deepEqual(wrote, plan.files.map(item => item.path).sort(), 'more or less than the plan: ' + args.join(' '))
      return wrote
    }
    // A check fails when it finds something inconsistent, and names every reason with its files and the next step.
    function check(...args) {
      const answer = screens(['check', ...args], { status: [0, 1] })
      for (const { message, paths, next } of [...answer.errors, ...answer.notes, ...answer.screens.flatMap(item => item.findings)]) {
        assert.ok(message && next && paths.length, 'a reason without its files or the next step: ' + message)
      }
      return answer
    }
    const screen = (id, ...args) => check('--screen', id, ...args).screens.find(item => item.id === id)

    // The way that bridge-mock records a mock: the inputs before the work, then the plan.
    const record = (id, ...more) => apply('record', '--screen', id, '--mock', '--inputs', screen(id).inputs, ...more)

    // What a host adds when a session starts: the output of the one command that its manifest leads to.
    function notice(host) {
      const manifest = JSON.parse(readFileSync(join(plugin, `.${host}-plugin/plugin.json`), 'utf8'))
      const handlers = JSON.parse(readFileSync(join(plugin, manifest.hooks), 'utf8')).hooks.SessionStart.flatMap(group => group.hooks)
      assert.equal(handlers.length, 1)
      const { stdout } = call(bash, ['--noprofile', '--norc', '-c', handlers[0].command], { host, cwd: host === 'codex' ? root : space.home,
        env: shell, input: JSON.stringify({ hook_event_name: 'SessionStart', source: 'startup' }) })
      return stdout.trim() && JSON.parse(stdout).hookSpecificOutput.additionalContext
    }
    const validate = (options, host = 'both') => call(bash, ['--noprofile', '--norc',
      forward(join(plugin, 'references/scripts/validate/validate_harness.sh')), '--host', host, forward(root)], { ...options, env: shell }).stdout

    // Everything that relative links lead to from a document, through the documents on the way.
    function reached(from) {
      const found = new Set()
      const open = [from]
      while (open.length) {
        const file = open.pop()
        for (const [, target] of text(file).matchAll(/\]\(([^)\s]+)\)/g)) {
          if (/^[a-z]+:/i.test(target)) continue
          const path = posix.normalize(posix.join(posix.dirname(file), decodeURIComponent(target)))
          assert.ok(existsSync(full(path)), `${file} leads to ${path}, which is not there`)
          if (!found.has(path) && path.endsWith('.md')) open.push(path)
          found.add(path)
        }
      }
      return found
    }
    return { ...project, full, text, exists: path => existsSync(full(path)), sha: path => digest(project.read(path)),
      state: () => JSON.parse(text(paths.state)), registry: () => JSON.parse(text(paths.registry)), snapshot: () => snapshot(root),
      call, screens, harness, design, work, together, apply, check, screen, record, notice, validate, reached }
  }
}

// Whether one of the reasons has the words and names the file.
export const says = (screen, word, path) =>
  screen.findings.some(({ message, paths }) => message.includes(word) && (!path || paths.includes(path)))
export const reasons = screen => [screen.state, ...screen.findings.map(({ message, paths }) => message + ' ' + paths.join(' '))].join('\n')

// Runs the conditions of one ID and prints one line for it. A condition that does not hold is named below that line,
// and the ones after it still run.
async function scenario([id, title, run]) {
  const at = performance.now()
  const broken = []
  let count = 0
  const note = (name, error) => { broken.push(name + '\n      ' + String(error?.message ?? error).trim().replaceAll('\n', '\n      ')) }
  const condition = (name, use) => {
    count++
    try { return Promise.resolve(use()).catch(error => note(name, error)) } catch (error) { note(name, error) }
  }
  try { await run(condition) } catch (error) {
    count++
    note('the projects that the conditions need', error)
  }
  console.log(broken.length ? 'FAIL' : 'PASS', id, title + ` (${count - broken.length} of ${count} conditions, ${Math.round((performance.now() - at) / 1000)}s)`)
  for (const text of broken) console.log('  - ' + text)
  if (broken.length) process.exitCode = 1
}

// With the IDs that are wanted, runs them here. Without any, each one runs in a process of its own, side by side, and
// the lines come in order. args are what the test file was started with, up to the IDs.
export async function report(scenarios, args, wanted) {
  for (const id of wanted) {
    const found = scenarios.find(item => item[0] === id)
    assert.ok(found, 'Not an ID of this file: ' + id)
    await scenario(found)
  }
  if (wanted.length) return
  const runs = scenarios.map(([id]) => new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [process.argv[1], ...args, id], { stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true })
    let output = ''
    for (const stream of [child.stdout, child.stderr]) stream.setEncoding('utf8').on('data', text => { output += text })
    child.on('error', reject).on('close', (status, signal) => resolve({ id, status, signal, output }))
  }))
  for (const run of runs) {
    const { id, status, signal, output } = await run
    process.stdout.write(output)
    if (status === 0) continue
    // Whoever did not get to the end says nothing about its ID.
    if (signal) console.log('FAIL', id, 'ended by ' + signal)
    process.exitCode = 1
  }
}
