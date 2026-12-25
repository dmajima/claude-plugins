// A capture environment that design-bridge 0.8.0 built keeps working after the move to project-harness, and the
// other way round for a rollback. The key of the storage, the owner marker, the record in the home folder and the
// digests of the dependency definition all have to stay the same, or every user would download about 500 MB again.
// Python, pip and the browser installer are simulated, so no interpreter and no network take part.
// Run: node tests/harness/capture-compat.mjs [plugin directory]
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const plugin = process.argv[2] ? resolve(process.argv[2]) : join(repo, 'plugins/project-harness')
const legacy = '17dcc322850dc4f901dcdf73b135fb7a6765688b'
const win = process.platform === 'win32'
const home = sandbox('capture-compat-')
const account = join(repo, 'tests/extra/account-home.cjs')
const sha256 = data => createHash('sha256').update(data).digest('hex')
const put = (path, body) => { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, body) }
const setup = 'references/scripts/setup/'

try {
  mkdirSync(join(home, 'release'))
  execFileSync('tar', ['-xf', '-'], { cwd: join(home, 'release'), input: execFileSync('git', ['archive', legacy, 'plugins/design-bridge'],
    { cwd: repo, maxBuffer: 64 * 1024 * 1024 }) })
  const released = join(home, 'release/plugins/design-bridge')
  // The two files whose digests decide whether an environment is current, comments included.
  for (const file of ['requirements.txt', 'browsers.json']) {
    assert.equal(sha256(readFileSync(join(plugin, setup + file))), sha256(readFileSync(join(released, setup + file))),
      file + ' changed: existing capture environments would have to be rebuilt')
  }

  // Both versions get the record of the same stand-in browser.
  const folder = 'chromium_headless_shell-1260'
  const program = 'shell-test/headless'
  const tree = sha256(program + '\0' + 'program'.length + '\0' + sha256('program') + '\n')
  const versions = { old: released, new: plugin }
  for (const [name, from] of Object.entries(versions)) {
    versions[name] = join(home, name + ' plugin')
    cpSync(from, versions[name], { recursive: true })
    writeFileSync(join(versions[name], setup + 'browsers.json'), JSON.stringify({ chromium: '161.0.8219.4', environments: {
      [process.platform + '-' + process.arch]: { revision: 1260, folder, files: 1, sha256: tree } } }))
  }

  const python = join(home, 'interpreter', win ? 'python.exe' : 'python3')
  put(python, 'stand-in')
  const simulate = join(home, 'simulate.cjs')
  writeFileSync(simulate, `'use strict'
const cp = require('node:child_process')
const fs = require('node:fs')
const { dirname, join } = require('node:path')
const python = ${JSON.stringify(python)}
const windows = process.platform === 'win32'
const write = (path, body) => { fs.mkdirSync(dirname(path), { recursive: true }); fs.writeFileSync(path, body) }
cp.execFileSync = (file, args, options) => {
  if (args.includes('-c')) return JSON.stringify({ version: [3, 12], python, ensurepip: true, bits64: true, freeThreaded: false })
  const tool = args[args.indexOf('-m') + 1]
  const venv = tool === 'venv' ? args.at(-1) : dirname(dirname(file))
  const site = join(venv, windows ? 'Lib/site-packages' : 'lib/python3.12/site-packages')
  if (tool === 'venv') {
    write(join(venv, 'pyvenv.cfg'), 'home = ' + dirname(python) + '\\nversion = 3.12.0\\nexecutable = ' + python + '\\n')
    if (windows) write(join(venv, 'Scripts/python.exe'), 'launcher')
    else { fs.mkdirSync(join(venv, 'bin')); fs.symlinkSync(python, join(venv, 'bin/python3')); fs.symlinkSync('python3', join(venv, 'bin/python')) }
    fs.mkdirSync(site, { recursive: true })
  }
  if (tool === 'ensurepip') { write(join(site, 'pip/__init__.py'), 'pip'); write(join(site, 'pip-99.0.dist-info/METADATA'), 'pip') }
  if (tool === 'pip') for (const name of ['playwright-1.66.1', 'greenlet-3.5.6']) {
    write(join(site, name.split('-')[0], '__init__.py'), name)
    write(join(site, name + '.dist-info/METADATA'), name)
  }
  if (tool === 'playwright') write(join(options.env.PLAYWRIGHT_BROWSERS_PATH, ${JSON.stringify(folder + '/' + program)}), 'program')
  return ''
}
require('node:module').syncBuiltinESMExports()
`)
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
    TEMP: process.env.TEMP, TMP: process.env.TMP, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }
  function workspace(version, action, project, args = [], expected = 0) {
    const result = spawnSync(process.execPath, ['--require', account, '--require', simulate,
      join(versions[version], setup + 'check-workspace.mjs'), action, '--project-root', project, ...args],
    { cwd: home, encoding: 'utf8', env })
    assert.equal(result.status, expected, version + ' ' + action + ': ' + result.stdout + result.stderr)
    return result.stdout
  }
  const records = join(home, '.agent/.local/plugins/design-bridge/capture-environments.json')
  for (const [builder, user] of [['old', 'new'], ['new', 'old']]) {
    const project = join(home, '撮影 案件 ' + builder)
    mkdirSync(project)
    execFileSync('git', ['init', '-q'], { cwd: project, env })
    put(join(project, '.gitignore'), '/.agent/.local/\n')
    const capture = join(project, '.agent/.local/plugins/design-bridge/capture')
    const digest = /^Plan digest: ([0-9a-f]{64})$/m.exec(workspace(builder, 'setup', project))[1]
    assert.match(workspace(builder, 'setup', project, ['--python', python, '--allow-download', digest]), /^Ready /m)
    const before = readFileSync(records, 'utf8')
    const marker = readFileSync(join(capture, 'owner.json'), 'utf8')
    assert.equal(JSON.parse(marker).plugin, 'design-bridge')

    // The other version accepts it as its own and current, without changing a byte.
    const report = JSON.parse(workspace(user, 'verify', project))
    assert.equal(report.ok, true, JSON.stringify(report))
    assert.equal(report.browserSha256, tree)
    assert.match(workspace(user, 'setup', project), /^Preserved existing environment /m)
    assert.deepEqual([readFileSync(records, 'utf8'), readFileSync(join(capture, 'owner.json'), 'utf8')], [before, marker])
    // The plan that a user approves also names the same definitions and place.
    assert.deepEqual(JSON.parse(workspace(builder, 'verify', project)), report)

    // A changed definition is the reason to rebuild, so the comparison above is not empty.
    const requirements = join(versions[user], setup + 'requirements.txt')
    const original = readFileSync(requirements)
    writeFileSync(requirements, Buffer.concat([original, Buffer.from('# a comment\n')]))
    assert.match(workspace(user, 'verify', project, [], 1), /incomplete or made from another definition/)
    writeFileSync(requirements, original)

    // The other version also removes it, after its preview.
    assert.match(workspace(user, 'teardown', project), /Preview only/)
    assert.ok(existsSync(capture))
    assert.match(workspace(user, 'teardown', project, ['--apply']), /^Removed /m)
    assert.ok(!existsSync(capture))
    assert.deepEqual(Object.values(JSON.parse(readFileSync(records, 'utf8')).environments), [])
    console.log('PASS capture environment built by the', builder, 'version, used and removed by the', user, 'one')
  }
  assert.deepEqual(readdirSync(join(home, '.agent/.local/plugins')), ['design-bridge'])
} finally {
  rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
