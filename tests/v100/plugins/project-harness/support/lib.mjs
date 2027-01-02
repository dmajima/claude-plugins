// Throwaway projects for the tests of the screens: a Git repository, and a harness made by harness.mjs itself.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fire } from '../../../support/fire.mjs'
import { plugin } from './place.mjs'

export { plugin }
export const refs = '.agent/references/'
export const files = { state: refs + '.sync-state.json', registry: refs + 'design/screens.json', index: refs + 'design/README.md', parent: refs + 'README.md' }
export const win = process.platform === 'win32'
export const forward = path => path.replaceAll('\\', '/')
export const sha256 = data => createHash('sha256').update(data).digest('hex')
// The links that a user without special rights can make: a junction on Windows.
export const folderLink = win ? 'junction' : 'dir'

export const variables = home => ({ PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
  TEMP: process.env.TEMP, TMP: process.env.TMP, GIT_CONFIG_NOSYSTEM: '1', LANG: 'C.UTF-8' })

export function open(root, home, tools = plugin) {
  const env = variables(home)
  const scripts = join(tools, 'scripts')
  const options = { cwd: home, env, encoding: 'utf8', windowsHide: true, maxBuffer: 1 << 28 }
  // コミットの後に裏で動く片付け（.git/objects のロック）が、直後の写しと重なって失敗しないように止める。
  const git = (...args) => execFileSync('git', ['-C', root, '-c', 'core.hooksPath=disabled', '-c', 'core.autocrlf=false', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
    '-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid', ...args], { ...options, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
  const at = file => join(root, file)
  const put = (file, body) => {
    mkdirSync(dirname(at(file)), { recursive: true })
    writeFileSync(at(file), body)
  }
  const load = file => readFileSync(at(file), 'utf8')
  const commit = message => {
    git('add', '-A')
    git('commit', '-q', '--allow-empty', '-m', message)
    return git('rev-parse', 'HEAD')
  }
  const node = (script, args, extra = {}) => spawnSync(process.execPath, [...(extra.preload ? ['--require', extra.preload] : []),
    join(scripts, script), ...args], { ...options, env: { ...env, ...extra.env } })
  // fail is a pattern for the message, and code the exit code that goes with it.
  function answer(run, fail, code = 1) {
    assert.equal(run.status, fail ? code : 0, run.stdout + run.stderr)
    if (!fail) return JSON.parse(run.stdout)
    assert.match(run.stderr, fail)
    return run.stdout ? JSON.parse(run.stdout) : run.stderr
  }
  const screens = (args, fail, code, extra) => answer(node('screens.mjs', [...args, '--root', root], extra), fail, code)
  // Shows the plan, checks that nothing was written, and applies what was shown.
  function apply(args, fail, code) {
    const before = tree()
    const plan = screens(args, fail, code)
    assert.deepEqual(tree(), before, 'a preview wrote something: ' + args.join(' '))
    if (fail) return plan
    assert.equal(plan.mode, 'preview')
    const done = screens([...args, '--apply', '--expect', plan.plan])
    assert.deepEqual([done.mode, done.files, done.plan], ['apply', plan.files, plan.plan])
    const after = tree()
    const changed = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(path => before[path] !== after[path]).sort()
    assert.deepEqual(changed, plan.files.map(item => item.path).sort())
    for (const item of plan.files) assert.deepEqual([item.before, item.after], [before[item.path] ?? null, after[item.path]], item.path)
    return done
  }
  const harness = (args, fail) => answer(node('harness.mjs', [...args, '--root', root]), fail)
  // The digest of every file, .git aside.
  function tree() {
    const found = {}
    const walk = (folder, prefix) => {
      for (const name of readdirSync(folder)) {
        const path = join(folder, name)
        if (prefix + name === '.git') continue
        const info = lstatSync(path)
        if (info.isDirectory()) walk(path, prefix + name + '/')
        else found[prefix + name] = info.isSymbolicLink() ? 'link' : sha256(readFileSync(path))
      }
    }
    walk(root, '')
    return found
  }
  const check = (id, ...args) => screens(['check', ...(id ? ['--screen', id] : []), ...args])
  // The codes of one screen, sorted, and its state in words.
  const codes = id => {
    const [found] = check(id).screens
    return [found.state, ...found.findings.map(item => item.code).sort()]
  }
  return { root, git, at, put, load, commit, node, screens, apply, harness, tree, check, codes, env, options,
    exists: file => existsSync(at(file)), remove: file => rmSync(at(file), { recursive: true, force: true }), state: () => JSON.parse(load(files.state)) }
}

export function create(home, name, contents = {}, { init = true, threshold = '1', tools } = {}) {
  const root = join(home, name)
  mkdirSync(root)
  const project = open(root, home, tools)
  project.git('init', '-q', '-b', 'main')
  for (const [file, body] of Object.entries({ 'src/app.txt': 'one\n', ...contents })) project.put(file, body)
  project.commit('starting point')
  if (init) {
    project.harness(['init', '--host', 'both', '--threshold', threshold, '--apply'])
    project.commit('harness')
  }
  return project
}

export const spec = (title, more = '') => `---\ntitle: ${title}仕様\nsources: []\nstatus: agreed\nupdated: 2026-12-25\n---\n\n# ${title}仕様\n\n## 概要\n\n${title}の目的と業務ルール。\n${more}`
export const page = (id, text = '項目') => `# ${id}\n\n## 表示項目\n\n- ${text}\n`
export const html = (id, text = '画面') => `<!doctype html><meta charset="utf-8"><title>${id}</title><link rel="stylesheet" href="css/site.css"><p>${text}</p>\n`
export const png = text => Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10]), Buffer.from(text)])

// Two screens of one specification, with templates and one stylesheet.
export function withScreens(project) {
  project.put(refs + 'specs/login-screen.md', spec('ログイン'))
  project.put(refs + 'specs/README.md', '# 仕様\n\n- [ログイン](login-screen.md)\n')
  for (const id of ['S001_login', 'S002_reset']) {
    project.put('specs/screens/' + id + '.md', page(id))
    project.put('mocks/' + id + '.html', html(id))
  }
  project.put('mocks/_tokens.html', '<style>:root { --main: #123456 }</style>\n')
  project.put('mocks/_layout.html', '<main></main>\n')
  project.put('mocks/css/site.css', 'p { color: var(--main) }\n')
  return project
}
export const both = ['--screen', 'S001_login=specs/login-screen.md', '--screen', 'S002_reset=specs/login-screen.md']

// Records the mock of a screen the way the skill does: the inputs first, then the plan.
export function recordMock(project, id, ...more) {
  const { inputs } = project.check(id).screens[0]
  return project.apply(['record', '--screen', id, '--mock', '--inputs', inputs, ...more])
}

// One line as capture.py appends it to capture-log.jsonl, key by key, and the digest that its summary shows.
export const task = '20261225_01_撮影'
export function captured(project, id, change = {}, folder = task) {
  const digest = path => sha256(readFileSync(project.at(path)))
  const image = 'specs/assets/' + id + '.png'
  const line = JSON.stringify({ time: '2026-12-25T00:00:00Z', chromium: '131.0.0.0', browserSha256: 'c'.repeat(64), screen: id, result: 'written',
    mockSha256: digest('mocks/' + id + '.html'), pngSha256: project.exists(image) ? digest(image) : null, existingSha256: null, replaced: false,
    inputs: 'current', served: 2, blocked: 0, cspBlocked: 0, resources: [{ path: 'mocks/css/site.css', sha256: digest('mocks/css/site.css') }], ...change })
  const log = '.agent/.local/work/' + folder + '/capture-log.jsonl'
  project.put(log, (project.exists(log) ? project.load(log) : '') + line + '\n')
  return sha256(line)
}
export const recordCapture = (project, id, entry, ...more) =>
  project.apply(['record', '--screen', id, '--capture', '--task', task, '--entry', entry, ...more])

// What a host adds when a session starts in the project: the text, or null. It always ends well.
export async function notice(project, host) {
  const [{ status, said }] = await fire('project-harness', host, { session_id: 'sample', cwd: project.root, hook_event_name: 'SessionStart', source: 'startup' },
    { home: project.env.HOME })
  assert.equal(status, 0, host + ': the hook did not end well')
  return said
}
// The part that both hosts share, without their entries. For copies of the scripts, which have no registration.
notice.once = (project, tools = plugin, limit = 12000) => JSON.parse(execFileSync(process.execPath, [join(import.meta.dirname, 'notice.mjs'), tools, project.root, String(limit)], project.options))

// A copy of the plugin's scripts and templates with some of their text replaced.
export function changedPlugin(home, name, edits, from = plugin) {
  const folder = join(home, 'plugins', name)
  for (const part of ['scripts', 'references/templates']) cpSync(join(from, part), join(folder, part), { recursive: true })
  for (const [file, old, to] of edits) {
    const path = join(folder, 'scripts', file)
    const source = readFileSync(path, 'utf8')
    assert.equal(source.split(old).length, 2, name + ': must match once in ' + file + ': ' + old)
    writeFileSync(path, source.replace(old, () => to))
  }
  return folder
}
