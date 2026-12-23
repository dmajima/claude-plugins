// Builds, checks and removes the capture environment of one project. setup_venv.sh and teardown_venv.sh call
// it, and capture runs its verify action before it starts anything. Never infer a project from the plugin path.
import { execFileSync } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'
import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, readlinkSync, realpathSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const scripts = dirname(fileURLToPath(import.meta.url))
const plugin = 'design-bridge'
// Windows searches a bare command name in the working directory before PATH unless this is set
// in the spawning process. Child processes also start from this script's folder, never the project.
process.env.NoDefaultCurrentDirectoryInExePath = '1'
const windows = process.platform === 'win32'
const environment = process.platform + '-' + process.arch
const requirements = join(scripts, 'requirements.txt')
const browsersFile = join(scripts, 'browsers.json')
const recorded = JSON.parse(readFileSync(browsersFile, 'utf8'))
// This user's own record of capture environments. A project cannot write it, so a copied or forged capture/
// is never trusted.
const records = join(homedir(), '.agent/.local/plugins', plugin)
const recordFile = join(records, 'capture-environments.json')
// The Python versions whose package wheels have a recorded hash in requirements.txt.
const supported = [12, 13, 14]
const packageServers = 'pypi.org, files.pythonhosted.org'
const browserServers = 'cdn.playwright.dev, playwright.download.prss.microsoft.com'
// The installer brings these along with the headless shell. Capture uses neither, so they are removed.
const extras = windows ? ['ffmpeg', 'winldd'] : ['ffmpeg']
// Only these variables of the caller reach a child process. Proxy settings stay for office networks.
const inherited = ['PATH', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'LANG', 'LC_ALL', 'NoDefaultCurrentDirectoryInExePath', 'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy']
const passed = () => Object.fromEntries(Object.entries(process.env).filter(([key]) => inherited.some(name => windows ? name.toLowerCase() === key.toLowerCase() : name === key)))
// Says what a virtual environment would be made from. Nothing is created before it passes.
const probe = 'import sys;import json;import sysconfig;import importlib.util;sys.stdout.reconfigure(encoding="utf-8");sys.stderr.reconfigure(encoding="utf-8");print(json.dumps({"version":sys.version_info[:2],"python":getattr(sys,"_base_executable","") or sys.executable,"ensurepip":importlib.util.find_spec("ensurepip") is not None,"bits64":sys.maxsize>2**32,"freeThreaded":bool(sysconfig.get_config_var("Py_GIL_DISABLED"))}))'
const refusal = 'The project must be a Git repository root whose .agent/.local/ is ignored and untracked'
const rebuild = 'To rebuild, remove it with teardown_venv.sh --project-root <project> --apply, then run setup without --allow-download, check the plan, and run it with --allow-download <plan digest>'
const byHand = 'It is not used, run or removed. Check it and remove it by hand'
const removal = { recursive: true, maxRetries: 5, retryDelay: 200 }

function usage(reason) {
  if (reason) console.error(reason)
  console.error('Usage: setup_venv.sh --project-root <absolute path> [--python <absolute path>] [--allow-download <plan digest>]\n' +
    '       teardown_venv.sh --project-root <absolute path> [--apply]\n' +
    '       node check-workspace.mjs verify --project-root <absolute path>')
  process.exit(2)
}

function parse([action, ...args]) {
  if (!['setup', 'teardown', 'verify'].includes(action)) usage()
  const options = { action }
  const take = () => {
    const value = args.shift()
    if (!value || value.startsWith('-')) usage()
    return value
  }
  while (args.length) {
    const key = args.shift()
    if (key === '--project-root' && !options.project) options.project = take()
    else if (action === 'setup' && key === '--python' && !options.python) options.python = take()
    else if (action === 'setup' && key === '--allow-download' && !options.approved) options.approved = take()
    else if (action === 'teardown' && key === '--apply' && !options.apply) options.apply = true
    else usage()
  }
  if (!options.project) usage()
  if (!absolute(options.project)) usage('--project-root needs an absolute path')
  return options
}

// Windows also treats \folder and C:folder as relative to the process, so a drive or a share must be named.
const absolute = value => windows ? /^(?:[A-Za-z]:[\\/]|[\\/]{2})/.test(value) : value.startsWith('/')
// Shares and device paths (\\server, \\?\ and \\.\).
const network = value => windows && /^[\\/]{2}/.test(value)
const local = value => typeof value === 'string' && absolute(value) && !network(value)
const real = path => { try { return realpathSync.native(path) } catch { return undefined } }
// Windows paths compare without regard to case.
const samePath = (a, b) => typeof a === 'string' && typeof b === 'string' && relative(a, b) === ''
const within = (folder, path) => {
  const rest = relative(folder, path)
  return rest !== '..' && !rest.startsWith('..' + sep) && !isAbsolute(rest)
}
const sha256 = data => createHash('sha256').update(data).digest('hex')
const shown = items => items.slice(0, 5).map(item => JSON.stringify(item)).join(', ') + (items.length > 5 ? ' and ' + (items.length - 5) + ' more' : '')

// The project is named without links, so the records can keep its real path.
function projectRoot(given) {
  const path = resolve(given)
  const found = real(path)
  if (found && !samePath(found, path)) throw Error('A link, junction or file is in the way: ' + path)
  return found ?? path
}

// Everything lives in one folder, apart from the other state of the plugin.
function layout(root) {
  const capture = join(root, '.agent/.local/plugins', plugin, 'capture')
  const venv = join(capture, '.venv')
  return { root, capture, venv, browsers: join(capture, 'ms-playwright'), marker: join(capture, 'owner.json'),
    python: join(venv, windows ? 'Scripts/python.exe' : 'bin/python') }
}

// The project is a Git repository root with .agent/.local/ ignored and untracked, the records stay outside it,
// and every folder on the way to the environment is real.
function verifyProject({ root, venv, browsers }) {
  if (network(root)) throw Error('Capture needs the project on a local drive')
  if (!existsSync(join(root, '.git'))) throw Error('--project-root must be the root of a Git repository')
  if (within(root, records) || within(root, real(records) ?? records)) {
    throw Error('The project must not contain the record folder of this user: ' + records)
  }
  const folders = [root, browsers]
  for (let dir = venv; !samePath(dir, root); dir = dirname(dir)) folders.push(dir)
  for (const dir of folders) {
    const info = lstatSync(dir, { throwIfNoEntry: false })
    if (info && (!info.isDirectory() || !samePath(real(dir), dir))) throw Error('A link, junction or file is in the way: ' + dir)
  }
  const git = (...args) => execFileSync('git', ['-C', root, '-c', 'core.fsmonitor=false', ...args], {
    cwd: scripts, env: passed(), stdio: ['ignore', 'pipe', 'pipe'], encoding: 'utf8'
  }).trim()
  let top, tracked
  try {
    top = git('rev-parse', '--show-toplevel')
    git('check-ignore', '-q', '--no-index', '--', '.agent/.local/')
    tracked = git('ls-files', '--', '.agent/.local/')
  } catch (error) { throw gitRefusal(error) }
  if (!samePath(real(top), root) || tracked) throw Error(refusal)
}
function gitRefusal(error) {
  if (error.code === 'ENOENT') return Error('git was not found on PATH')
  const detail = String(error.stderr ?? '').trim().split('\n')[0]
  if (detail.includes('dubious ownership')) return Error('git does not trust this repository (safe.directory): ' + detail)
  return Error(detail ? refusal + ': ' + detail : refusal)
}

// Links above the plugin folder are the user's own arrangement. From the plugin folder down there are none.
function plainRecords() {
  const info = lstatSync(records, { throwIfNoEntry: false })
  if (info && (!info.isDirectory() || !samePath(real(records), join(real(dirname(records)), basename(records))))) {
    throw Error('A link or file is in the way of the record folder: ' + records)
  }
}
function readRecords() {
  plainRecords()
  const info = lstatSync(recordFile, { throwIfNoEntry: false })
  if (!info) return {}
  let data
  if (info.isFile() && info.nlink === 1) {
    try { data = JSON.parse(readFileSync(recordFile, 'utf8')) } catch { data = undefined }
  }
  if (!data?.environments || typeof data.environments !== 'object') {
    throw Error('The record of capture environments cannot be read: ' + recordFile)
  }
  return data.environments
}
// A temporary file and a rename, so a reader never sees half a file.
function replace(file, text) {
  const temporary = file + '.' + randomBytes(8).toString('hex') + '.tmp'
  writeFileSync(temporary, text, { flag: 'wx', mode: 0o600 })
  renameSync(temporary, file)
}
// Under a lock, so setups of other projects keep their entries.
function updateRecords(change) {
  mkdirSync(records, { recursive: true })
  plainRecords()
  const lock = join(records, 'capture-environments.lock')
  try {
    mkdirSync(lock)
  } catch (error) {
    if (error.code !== 'EEXIST') throw error
    throw Error('Another setup is writing the record. Try again, or remove ' + lock + ' if none is running')
  }
  try {
    const environments = readRecords()
    change(environments)
    replace(recordFile, JSON.stringify({ environments }, null, 2) + '\n')
  } finally { rmSync(lock, removal) }
}

// The marker in the project only points at the record.
function readMarker(paths) {
  try {
    const info = lstatSync(paths.marker)
    if (!info.isFile() || info.nlink !== 1 || !samePath(real(paths.marker), paths.marker)) return null
    const data = JSON.parse(readFileSync(paths.marker, 'utf8'))
    return data?.plugin === plugin && /^[0-9a-f]{32}$/.test(data.id) && local(data.folder) && samePath(data.folder, paths.capture) ? data : null
  } catch { return null }
}
// The path is checked again right before the marker is written.
function writeMarker(paths, id) {
  verifyProject(paths)
  replace(paths.marker, JSON.stringify({ plugin, id, folder: paths.capture }) + '\n')
}
// An empty folder holds nothing to protect.
const present = ({ capture }) => existsSync(capture) && readdirSync(capture).length > 0

function venvConfig({ venv }) {
  let text
  try { text = readFileSync(join(venv, 'pyvenv.cfg'), 'utf8') } catch { return undefined }
  return { home: /^home *= *(.*?)\s*$/m.exec(text)?.[1], executable: /^executable *= *(.*?)\s*$/m.exec(text)?.[1] }
}
const builtFrom = (config, from) => local(config.home) && local(config.executable) &&
  samePath(real(config.home) ?? config.home, from.home) && samePath(real(config.executable) ?? config.executable, from.python)

// venv itself makes the interpreter links and lib64 on Linux. Every other link below the environment is
// refused, so nothing is written or removed through one.
function venvLink({ venv }, path, from) {
  if (windows) return false
  const target = readlinkSync(path)
  if (path === join(venv, 'lib64')) return target === 'lib'
  if (dirname(path) !== join(venv, 'bin')) return false
  if (!isAbsolute(target)) return basename(target) === target && target !== '.' && target !== '..'
  return target === from.invoked || samePath(real(target), from.python)
}
function linksBelow(paths, from) {
  const found = []
  const walk = dir => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name)
      const info = lstatSync(path)
      if (info.isSymbolicLink()) {
        if (!venvLink(paths, path, from)) found.push(path)
      } else if (info.isDirectory()) {
        if (samePath(real(path), path)) walk(path)
        else found.push(path)
      }
    }
  }
  walk(paths.capture)
  return found
}

// Every file below the folder, as relative path, size and content digest. Anything else, links included, fails
// unless it is skipped.
function treeDigest(folder, skip = () => false) {
  const files = []
  const walk = (dir, prefix) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name)
      if (skip(prefix + name, path)) continue
      const info = lstatSync(path)
      if (info.isDirectory()) walk(path, prefix + name + '/')
      else if (info.isFile()) files.push(prefix + name)
      else throw Error('Not a plain file: ' + path)
    }
  }
  walk(folder, '')
  const tree = createHash('sha256')
  for (const name of files.sort()) {
    const body = readFileSync(join(folder, name))
    tree.update(name + '\0' + body.length + '\0' + sha256(body) + '\n')
  }
  return { files: files.length, sha256: tree.digest('hex') }
}
const sameDigest = (a, b) => a?.files === b?.files && a?.sha256 === b?.sha256
// The installer's own markers are not part of the recorded browser.
const browserDigest = folder => treeDigest(folder, name => name === 'INSTALLATION_COMPLETE' || name === 'DEPENDENCIES_VALIDATED')
function sitePackages({ venv }) {
  if (windows) return join(venv, 'Lib/site-packages')
  const versions = readdirSync(join(venv, 'lib')).filter(name => /^python3\.\d+$/.test(name))
  if (versions.length !== 1) throw Error('Unexpected virtual environment layout: ' + venv)
  return join(venv, 'lib', versions[0], 'site-packages')
}
// The interpreter and scripts of the environment, apart from the packages and the links checked above.
function venvDigest(paths) {
  const packages = sitePackages(paths)
  return treeDigest(paths.venv, (name, path) => path === packages || lstatSync(path).isSymbolicLink())
}

function changedContent(paths, entry) {
  try {
    if (readdirSync(paths.browsers).join('/') !== entry.browser.folder ||
        !sameDigest(browserDigest(join(paths.browsers, entry.browser.folder)), entry.browser)) return 'The browser does not match the record'
    if (!sameDigest(treeDigest(sitePackages(paths)), entry.sitePackages)) return 'The installed packages do not match the record'
    if (!sameDigest(venvDigest(paths), entry.venvFiles)) return 'The virtual environment changed'
  } catch (error) {
    if (['EACCES', 'EBUSY', 'EPERM'].includes(error.code)) {
      return 'Some files cannot be read (' + error.code + '). Close the programs using them and try again'
    }
    return 'The environment does not match the record: ' + error.message
  }
}

// Owned: the marker names an entry of this user's record, and everything recorded about the environment still
// holds. Anything else is left alone.
function assess(paths) {
  const marker = readMarker(paths)
  if (!marker) return { problem: 'It has no owner marker of this plugin' }
  const entry = readRecords()[marker.id]
  if (!entry) return { problem: 'This user has no record of it' }
  if (!local(entry.project) || !local(entry.capture) || !samePath(entry.project, paths.root) || !samePath(entry.capture, paths.capture)) {
    return { problem: 'The record names another folder' }
  }
  if (![entry.python, entry.invoked, entry.home].every(value => local(value) && !within(paths.root, value))) {
    return { problem: 'The recorded interpreter is not a local path outside the project' }
  }
  const links = linksBelow(paths, entry)
  if (links.length) return { problem: 'It has links: ' + shown(links) }
  const config = venvConfig(paths)
  if (config ? !builtFrom(config, entry) : entry.browser) return { problem: 'The virtual environment changed' }
  const changed = entry.browser && changedContent(paths, entry)
  return changed ? { problem: changed } : { id: marker.id, entry }
}
// Current: complete, built from the present definitions, and its interpreter is still there.
const current = (paths, entry) => Boolean(entry.browser) && entry.requirements === sha256(readFileSync(requirements)) &&
  entry.browsers === sha256(readFileSync(browsersFile)) && existsSync(paths.python) && existsSync(entry.python)

const pins = () => Object.fromEntries([...readFileSync(requirements, 'utf8').matchAll(/^([\w.-]+)==([^\s\\]+)/gm)].map(([, name, version]) => [name, version]))
// Only the host and port of a proxy are shown, never a user name or password.
function proxyHost(value) {
  if (!value) return 'none'
  try { return new URL(value.includes('://') ? value : 'http://' + value).host || 'unreadable' } catch { return 'unreadable' }
}
// What an approval covers. A change to any of it changes the digest that --allow-download must repeat.
function plan(paths) {
  return { versions: { ...pins(), chromium: recorded.chromium }, packageServers, browserServers, location: paths.capture,
    requirements: sha256(readFileSync(requirements)), browsers: sha256(readFileSync(browsersFile)), removed: extras,
    proxy: { http: proxyHost(process.env.http_proxy || process.env.HTTP_PROXY), https: proxyHost(process.env.https_proxy || process.env.HTTPS_PROXY) } }
}
const planDigest = scope => sha256(JSON.stringify(scope))
function preview(paths) {
  const scope = plan(paths)
  const digest = planDigest(scope)
  console.log('Preview only. Nothing was created or downloaded.')
  console.log('Versions: playwright ' + scope.versions.playwright + ', greenlet ' + scope.versions.greenlet +
    ', Chromium headless shell ' + scope.versions.chromium)
  console.log('Package servers: ' + packageServers)
  console.log('Headless shell servers: ' + browserServers)
  console.log('Also downloaded, then removed because capture does not use them: ' + extras.join(', '))
  console.log('Proxy: HTTP ' + scope.proxy.http + ', HTTPS ' + scope.proxy.https)
  console.log('Size: about 500 MB on disk (virtual environment and headless shell)')
  console.log('Location: ' + paths.capture)
  console.log('Dependency definition SHA-256: ' + scope.requirements)
  console.log('Browser record SHA-256: ' + scope.browsers)
  console.log('Plan digest: ' + digest)
  console.log('After approval, run setup again with --python <absolute path of Python 3.12 to 3.14> --allow-download ' + digest)
}

// The interpreter is named explicitly. Nothing is searched for, and nothing inside the project is started.
function interpreter(value, root) {
  if (!local(value)) throw Error('--python needs an absolute path on a local drive')
  const found = real(value)
  if (!found || !statSync(found).isFile()) throw Error('--python does not name a file (on Windows, include .exe): ' + value)
  if (network(found) || within(root, value) || within(root, found)) throw Error('--python must be a local file outside the project')
  return found
}

// Asks the named interpreter what an environment would be made from. Nothing is created before this passes.
function inspect(value, env) {
  let found
  try {
    found = JSON.parse(execFileSync(value, ['-I', '-X', 'utf8', '-c', probe], {
      cwd: scripts, env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: 60000
    }))
  } catch { found = undefined }
  const base = found?.python
  if (!local(base)) {
    throw Error('--python did not answer as a Python interpreter (give the interpreter itself, not a shim or script): ' + value)
  }
  const [major, minor] = found.version ?? []
  if (major !== 3 || !supported.includes(minor)) {
    throw Error('Python 3.12, 3.13 or 3.14 is required (the recorded package hashes cover these): ' + major + '.' + minor)
  }
  if (!found.bits64) throw Error('A 64-bit Python is required')
  if (found.freeThreaded) throw Error('A free-threaded Python build is not supported')
  if (!found.ensurepip) throw Error('This Python has no ensurepip (on Debian or Ubuntu, add the python3-venv package)')
  const python = real(base)
  if (!samePath(python, real(value))) {
    throw Error('--python must be the interpreter itself, not a launcher or a virtual environment: ' + base)
  }
  return { python, invoked: base, home: real(dirname(base)) }
}

// The installer also brings tools that capture does not use. They are removed, and nothing else may remain.
function pruneDownloads({ browsers }, folder) {
  for (const name of readdirSync(browsers)) {
    if (/^(?:\.links|(?:ffmpeg|winldd)-\d+)$/.test(name)) rmSync(join(browsers, name), removal)
  }
  const left = readdirSync(browsers)
  if (left.length !== 1 || left[0] !== folder) throw Error('Unexpected downloads: ' + shown(left))
}
function removeBytecode(folder) {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const path = join(folder, entry.name)
    if (entry.name === '__pycache__') rmSync(path, removal)
    else if (entry.isDirectory()) removeBytecode(path)
  }
}
// The environment holds pip and the two pinned packages, with nothing that runs when Python starts.
function checkPackages(folder) {
  const names = readdirSync(folder)
  const startup = names.filter(name => /\.pth$|^(?:site|user)customize(?:\.|$)/i.test(name))
  if (startup.length) throw Error('Unexpected startup files in site-packages: ' + shown(startup))
  const found = names.filter(name => name.endsWith('.dist-info')).map(name => name.slice(0, -'.dist-info'.length))
  const pinned = Object.entries(pins()).map(([name, version]) => name + '-' + version)
  const pip = found.filter(name => /^pip-[^-]+$/.test(name))
  if (pip.length !== 1 || found.length !== pinned.length + 1 || !pinned.every(name => found.includes(name))) {
    throw Error('Unexpected packages in site-packages: ' + shown(found))
  }
}

function build(python, paths, expected) {
  // No host check with the downloaded winldd, no removal of other browsers, and no pip configuration files.
  const toolEnv = { ...passed(), PLAYWRIGHT_BROWSERS_PATH: paths.browsers, PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS: '1', PLAYWRIGHT_SKIP_BROWSER_GC: '1', PIP_CONFIG_FILE: windows ? 'nul' : '/dev/null' }
  const run = (command, ...argv) => execFileSync(command, argv, { stdio: 'inherit', cwd: scripts, env: toolEnv })
  const base = inspect(python, toolEnv)
  const id = randomBytes(16).toString('hex')
  mkdirSync(paths.capture, { recursive: true })
  verifyProject(paths)
  // The record comes first, so an interrupted build can still be removed.
  updateRecords(environments => {
    for (const [key, entry] of Object.entries(environments)) if (samePath(entry.capture, paths.capture)) delete environments[key]
    environments[id] = { project: paths.root, capture: paths.capture, ...base, requirements: sha256(readFileSync(requirements)),
      browsers: sha256(readFileSync(browsersFile)), browser: null, sitePackages: null, venvFiles: null, created: new Date().toISOString() }
  })
  writeMarker(paths, id)
  try {
    run(python, '-I', '-X', 'utf8', '-m', 'venv', '--without-pip', paths.venv)
    const config = venvConfig(paths)
    if (!config || !builtFrom(config, base)) throw Error('The new virtual environment does not use the given Python')
    run(paths.python, '-I', '-X', 'utf8', '-m', 'ensurepip')
    run(paths.python, '-I', '-X', 'utf8', '-m', 'pip', 'install', '--require-hashes', '--only-binary=:all:', '--no-deps', '--no-compile',
      '--disable-pip-version-check', '--no-input', '-r', requirements)
    run(paths.python, '-I', '-X', 'utf8', '-m', 'playwright', 'install', '--only-shell', 'chromium')
    pruneDownloads(paths, expected.folder)
    const packages = sitePackages(paths)
    removeBytecode(packages)
    checkPackages(packages)
    const links = linksBelow(paths, base)
    if (links.length) throw Error('The new environment has links: ' + shown(links))
    const browser = browserDigest(join(paths.browsers, expected.folder))
    if (!sameDigest(browser, expected)) throw Error('The downloaded browser does not match the recorded value. Do not use it')
    updateRecords(environments => Object.assign(environments[id],
      { browser: { folder: expected.folder, ...browser }, sitePackages: treeDigest(packages), venvFiles: venvDigest(paths) }))
  } catch (error) {
    throw Error(error.message + '\nSetup did not finish. ' + rebuild)
  }
  console.log('Ready', paths.python)
}

// An existing environment is only kept. Nothing in it runs, and a rebuild starts with teardown.
function keep(options, paths) {
  const { problem, entry } = assess(paths)
  if (problem) throw Error('Preserved ' + paths.capture + '. ' + problem + '. ' + byHand)
  if (options.python && !samePath(real(options.python), entry.python)) throw Error('The environment was made with another Python. ' + rebuild)
  if (!current(paths, entry)) throw Error('The environment is incomplete or made from another definition. Nothing was changed. ' + rebuild)
  console.log('Preserved existing environment', paths.python)
}

function setup(options, paths) {
  const expected = recorded.environments[environment]
  if (!expected) throw Error('No recorded browser digest for ' + environment + '. Nothing was downloaded')
  if (options.python) interpreter(options.python, paths.root)
  if (present(paths)) return keep(options, paths)
  if (!options.approved) return preview(paths)
  if (options.approved !== planDigest(plan(paths))) {
    throw Error('The plan digest does not match. Run setup without --allow-download, check the plan, and approve it again')
  }
  if (!options.python) throw Error('A new environment needs --python <absolute path of Python 3.12 to 3.14>')
  build(options.python, paths, expected)
}

function teardown(options, paths) {
  if (!present(paths)) return console.log('Absent', paths.capture)
  const { problem, id } = assess(paths)
  if (!options.apply) {
    console.log('Preview only, --apply required', paths.capture)
    if (problem) console.log(problem + '. --apply will refuse to remove it')
    return
  }
  if (problem) throw Error('Refusing to remove ' + paths.capture + '. ' + problem + '. ' + byHand)
  // Recorded as incomplete first, so a removal that stops part way can be repeated. The marker goes last.
  updateRecords(environments => Object.assign(environments[id], { browser: null, sitePackages: null, venvFiles: null }))
  try {
    for (const name of readdirSync(paths.capture)) if (name !== basename(paths.marker)) rmSync(join(paths.capture, name), removal)
    rmSync(paths.capture, removal)
  } catch (error) {
    throw Error('Removal stopped (' + error.code + '). Close the programs using the folder and run teardown again: ' + error.message)
  }
  updateRecords(environments => delete environments[id])
  console.log('Removed', paths.capture)
}

// Run by capture before it starts anything. Nothing below capture/ runs here.
function verify(paths) {
  if (!present(paths)) return { ok: false, reason: 'There is no capture environment' }
  const { problem, entry } = assess(paths)
  if (problem) return { ok: false, reason: problem }
  if (!current(paths, entry)) return { ok: false, reason: 'The environment is incomplete or made from another definition' }
  return { ok: true, python: paths.python, browsers: paths.browsers, chromium: recorded.chromium }
}

function main(argv) {
  const options = parse(argv)
  if (options.action === 'verify') {
    let result
    try {
      const paths = layout(projectRoot(options.project))
      verifyProject(paths)
      result = verify(paths)
    } catch (error) { result = { ok: false, reason: error.message } }
    console.log(JSON.stringify(result))
    process.exitCode = result.ok ? 0 : 1
    return
  }
  const paths = layout(projectRoot(options.project))
  verifyProject(paths)
  if (options.action === 'setup') setup(options, paths)
  else teardown(options, paths)
}
try { main(process.argv.slice(2)) } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
