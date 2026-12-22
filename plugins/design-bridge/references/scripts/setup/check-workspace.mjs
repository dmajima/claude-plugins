// Called before setup and teardown. Never infer a project from the plugin install path.
import { execFileSync } from 'node:child_process'
import { lstatSync, realpathSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'

import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const scripts = dirname(fileURLToPath(import.meta.url))
const plugin = 'design-bridge'
// Windows searches a bare command name in the working directory before PATH unless this is set
// in the spawning process. Child processes also start from this script's folder, never the project.
process.env.NoDefaultCurrentDirectoryInExePath = '1'

function check(input, persistent = false) {
  const workspace = resolve(input)
  // A delegated plugin can keep its own interpreter under the same task and progress file.
  const scoped = !persistent && basename(dirname(workspace)) === plugin &&
    basename(resolve(workspace, '../..')) === 'workspace'
  const task = scoped ? resolve(workspace, '../../..') : dirname(workspace)
  const work = dirname(task)
  const root = persistent ? resolve(workspace, '../../../..') : resolve(work, '../../..')
  const local = persistent && basename(resolve(workspace, '../../..')) === '.claude' ? '.claude' : '.agent'
  if (persistent) {
    if (plugin !== 'design-bridge' || workspace !== join(root, local, '.local/plugins/design-bridge') ||
        !existsSync(join(root, '.git'))) return false
    for (let dir = work; dir !== root; dir = dirname(dir)) {
      if (lstatSync(dir, { throwIfNoEntry: false }) && realpathSync.native(dir) !== dir) return false
    }
  } else if (basename(workspace) !== 'workspace' || work !== join(root, '.agent/.local/work') ||
      !/^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(basename(task)) || basename(task).endsWith('.') ||
      realpathSync.native(task) !== task || /(^|[\\/])\.\.([\\/]|$)/.test(input)) return false
  function regular(file) {
    const info = lstatSync(file)
    return info.isFile() && info.nlink === 1 && realpathSync.native(file) === file
  }
  if (!persistent && !regular(join(task, 'progress.md'))) return false
  const venv = join(workspace, '.venv')
  const chain = scoped ? [join(task, 'workspace'), dirname(workspace), workspace, venv] : [workspace, venv]
  for (const path of chain) {
    const info = lstatSync(path, { throwIfNoEntry: false })
    if (info && (!info.isDirectory() || info.isSymbolicLink() || realpathSync.native(path) !== path)) return false
    if (path === venv && info && !regular(join(path, 'pyvenv.cfg'))) return false
  }
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^GIT_/i.test(k)))
  const git = (...args) => execFileSync('git', ['-C', root, '-c', 'core.fsmonitor=false', ...args], {
    cwd: scripts, env, stdio: ['ignore', 'pipe', 'pipe'], encoding: 'utf8'
  }).trim()
  for (let dir = root; ; dir = dirname(dir)) {
    if (lstatSync(join(dir, '.git'), { throwIfNoEntry: false })) {
      if (dir !== root || realpathSync.native(git('rev-parse', '--show-toplevel')) !== root) return false
      git('check-ignore', '-q', '--no-index', '--', local + '/.local/')
      return !git('ls-files', '--', local + '/.local/')
    }
    if (dirname(dir) === dir) return true
  }
}


function usage() {
  console.error('Expected -WorkDir <workspace> and valid setup or teardown flags')
  process.exit(2)
}
function main([action, ...args]) {
  if (!['setup', 'teardown'].includes(action)) {
    if (!check(action)) throw Error('Expected a verified task workspace')
    return
  }
  const setup = action === 'setup'
  let work, project, req, minimum, apply = false, install = false, skipBrowser = false
  function take() {
    const value = args.shift()
    if (!value || value.startsWith('-')) usage()
    return value
  }
  while (args.length) {
    const key = args.shift()
    if (['-WorkDir', '--work-dir'].includes(key) && !work) work = take()
    else if (setup && ['-RequirementsPath', '--requirements-path'].includes(key) && !req) req = take()
    else if (setup && ['-MinPythonVersion', '--min-python-version'].includes(key) && !minimum) minimum = take()
    else if (setup && key === '--install-existing') install = true
    else if (!setup && key === '--apply') apply = true
    else if (key === '--project-root' && plugin === 'design-bridge' && !project) project = take()
    else if (setup && key === '--skip-browser' && plugin === 'design-bridge') skipBrowser = true
    else if (key.startsWith('-') || !key) usage()
    else if (!work) work = key
    else if (setup && !req) req = key
    else if (setup && !minimum) minimum = key
    else usage()
  }
  if (!!project === !!work || (minimum && !/^\d+\.\d+(?:\.\d+)?$/.test(minimum))) usage()
  if (project) {
    const legacy = !existsSync(join(project, '.agent/design-bridge.json')) &&
      existsSync(join(project, '.claude/design-bridge.json'))
    work = join(project, legacy ? '.claude' : '.agent', '.local/plugins/design-bridge')
  }
  let verified = false
  try { verified = check(work, !!project) } catch { /* invalid workspace */ }
  if (!verified) throw Error('Expected a verified task workspace and a regular virtual environment')
  const venv = resolve(work, '.venv')
  const marker = join(venv, '.agent-venv-owner')
  const owner = JSON.stringify([plugin, venv])
  const existing = existsSync(venv)
  if (!setup) {
    if (!existing) return console.log('Absent', venv)
    if (!apply) return console.log('Preview only, --apply required', venv)
    const info = lstatSync(marker, { throwIfNoEntry: false })
    if (!info?.isFile() || info.nlink !== 1 || readFileSync(marker, 'utf8') !== owner || !check(work, !!project))
      throw Error('Refusing to remove an unowned environment')
    rmSync(venv, { recursive: true })
    return console.log('Removed', venv)
  }
  if (existing) {
    const info = lstatSync(marker, { throwIfNoEntry: false })
    const owned = info?.isFile() && info.nlink === 1 && realpathSync.native(marker) === marker &&
      readFileSync(marker, 'utf8') === owner
    if (!owned) throw Error('Preserved unowned environment. Do not use or modify it. Select the plugin workspace.')
    if (!install) return console.log('Preserved existing environment. Verify dependencies before use', venv)
  }
  req = resolve(req || join(scripts, 'requirements.txt'))
  if (!lstatSync(req).isFile()) throw Error('Invalid requirements file')
  const python = join(venv, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  const run = (cmd, ...argv) => execFileSync(cmd, argv, { stdio: 'inherit', cwd: scripts })
  let launcher = python
  if (!existing) {
    launcher = process.platform === 'win32' ? 'python' : 'python3'
    try { execFileSync(launcher, ['--version'], { stdio: 'ignore', cwd: scripts }) } catch { launcher = 'python' }
  }
  if (minimum) run(launcher, '-I', '-c', 'import sys;sys.stdout.reconfigure(encoding="utf-8");sys.exit(sys.version_info[:3] < tuple(map(int,sys.argv[1].split("."))))', minimum)
  if (!existing) {
    mkdirSync(work, { recursive: true })
    mkdirSync(venv)
    run(launcher, '-I', '-m', 'venv', venv)
    if (!check(work, !!project)) throw Error('Invalid new environment')
    writeFileSync(marker, owner, { flag: 'wx' })
  }
  run(python, '-I', '-m', 'pip', 'install', '-r', req)
  if (plugin === 'design-bridge' && !skipBrowser) run(python, '-I', '-m', 'playwright', 'install', 'chromium')
  console.log('Ready', python)
}
try { main(process.argv.slice(2)) } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
