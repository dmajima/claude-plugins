// Asks git about a project without letting git read the project's Git settings or objects. The files of a
// project can come from someone else, and git acts on them: settings name programs to run, other config files
// and other machines (Windows would send the user's credentials there over SMB), and a sparse index makes git
// read objects, through alternates or from the remote of a partial clone. So each question gets a Git directory
// made here, which holds settings of its own and the project's info/exclude, together with the project's index
// and work tree. The host may already have run git in the project; this covers only the git commands of the
// plugin itself.
import { spawnSync } from 'node:child_process'
import { accessSync, constants, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, isAbsolute, join, parse, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
// Windows searches a bare command name in the working directory before PATH unless this is set
// in the spawning process.
process.env.NoDefaultCurrentDirectoryInExePath = '1'
const windows = process.platform === 'win32'
// Two leading separators name another machine or a device (\\server, //server, \\?\ and \\.\), and so does
// an NT path (\??\).
const remote = /^[\\/](?:[\\/]|\?\?[\\/])/
// On macOS and some Linux systems, looking below /net or /Network connects to the host named there.
const automount = /^\/(?:net|network)\/[^/]+/i
// Windows takes these names, with any extension, for devices.
const device = /^(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9\u00b9\u00b2\u00b3]) *(?:\.|$)/i
// What git accepts as HEAD, within its first 255 bytes: a ref under refs/ or an object name.
const head = /^(?:ref:[ \t\r\n]*refs\/|[0-9a-fA-F]{40})/
// Git takes the object format of a repository from the config of its common Git directory alone. Any value but a
// plain sha1, a continued line or a stray quote included, counts as another format.
const objectFormat = /(?<!compat)objectformat\s*=(?![ \t]*(?:sha1|"sha1")[ \t]*(?:[#;][^\n]*)?(?:\r?\n|$))/i
const maxPointer = 4096
const maxText = 1024 * 1024
const maxIndex = 256 * 1024 * 1024
// All the settings of the Git directory made for a question.
const settings = '[core]\n\trepositoryformatversion = 0\n\tbare = false\n'
// What must not be tracked: .agent, .agent/.local and anything below it, in any spelling, since a file or a
// link in their place lets Git replace the folder that the plugin writes.
const localData = /^\.agent(?:\/\.local(?:\/|$)|$)/i
const notRepository = 'The project root is not the root of a Git repository'
const network = 'The repository information of the project names a network path, which git would read from another machine'

class Refused extends Error {}
function check(ok, reason) {
  if (!ok) throw new Refused(reason)
}
const stat = path => lstatSync(path, { throwIfNoEntry: false })
// Whether the path is the folder or lies below it.
function within(folder, path) {
  const rest = relative(folder, path)
  return rest !== '..' && !rest.startsWith('..' + sep) && !isAbsolute(rest)
}
// Windows drops a trailing dot or space from a name, opens a stream after a colon and takes some names for
// devices, so git could open something other than what the walk looked at.
const sameName = name => name === '.' || name === '..' || !(/[. ]$/.test(name) || name.includes(':') || device.test(name))

// The one line of a .git or commondir file. Git takes all of such a file but its final line breaks.
function line(file, prefix, reason) {
  const info = stat(file)
  check(info?.isFile() && info.size <= maxPointer, reason)
  const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(readFileSync(file))
  const value = text.replace(/[\r\n]+$/, '')
  check(value.startsWith(prefix) && value.length > prefix.length && !/[\r\n\0]/.test(value), reason)
  return value.slice(prefix.length)
}

// The path that .git or commondir names, from base. It is walked as written, one level at a time, so that a link
// inside the project is refused before anything below it is looked at, in link/.. too and however the way to it
// is spelled. Links above the project are the user's own arrangement.
function walk(root, base, value) {
  const { root: start } = parse(value)
  let path = start ? resolve(base, start) : base
  for (const name of value.slice(start.length).split(windows ? /[\\/]/ : /\//)) {
    if (!name || name === '.') continue
    if (name === '..') path = dirname(path)
    else {
      path = join(path, name)
      // Before it is looked at. Only the host that holds the project itself may be named.
      const mount = automount.exec(path)?.[0]
      check(!mount || mount === automount.exec(root)?.[0], network)
      check(!stat(path)?.isSymbolicLink() || !within(root, realpathSync.native(dirname(path))),
        'The repository information of the project leads through a link or junction inside the project')
    }
  }
  return path
}

// The folder that .git or commondir names.
function folder(root, base, value) {
  check(!remote.test(value), network)
  // Windows would read \folder and C:folder from the drive that git works on.
  check(!windows || !/^(?:[\\/]|[A-Za-z]:(?![\\/]))/.test(value),
    'The repository information of the project names a path without its drive')
  check(!windows || value.replace(/^[A-Za-z]:/, '').split(/[\\/]/).every(name => !name || sameName(name)),
    'The repository information of the project names a path that Windows reads differently (a trailing dot or space, a colon or a device name)')
  const path = walk(root, base, value)
  check(!remote.test(path), network)
  check(stat(path)?.isDirectory(), 'The Git directory named by the project is not a real folder')
  return path
}

// Git takes a .git without these for no repository at all.
function checkGitDirectory(gitdir, common) {
  const broken = notRepository + ' (its Git directory lacks HEAD, objects or refs)'
  const file = join(gitdir, 'HEAD')
  const info = stat(file)
  check(info?.isFile() && info.size <= maxPointer && head.test(readFileSync(file).toString('latin1', 0, 255)), broken)
  for (const name of ['objects', 'refs']) {
    const path = join(common, name)
    check(stat(path)?.isDirectory(), broken)
    accessSync(path, constants.X_OK)
  }
}

// A file of the Git directory that is read: absent, or a plain file of at most limit bytes.
function plain(path, limit, name) {
  const info = stat(path)
  check(!info || (info.isFile() && info.size <= limit),
    name + ' of the Git directory must be a plain file of at most ' + limit / maxText + ' MiB')
  return Boolean(info)
}

// Checks the repository information, and returns what git gets of the project: its index and info/exclude.
function inspect(root) {
  const entry = join(root, '.git')
  const info = stat(entry)
  check(info, notRepository)
  check(info.isDirectory() || info.isFile(),
    '.git of the project must be a folder or a file that names one, not a link or junction')
  const gitdir = info.isDirectory() ? entry :
    folder(root, root, line(entry, 'gitdir: ', 'The .git file of the project must hold one line, gitdir: <folder>'))
  const pointer = join(gitdir, 'commondir')
  const common = !stat(pointer) ? gitdir :
    folder(root, gitdir, line(pointer, '', 'The commondir file of the Git directory must hold one line naming a folder'))
  checkGitDirectory(gitdir, common)
  const index = join(gitdir, 'index')
  const exclude = join(common, 'info/exclude')
  // A split index keeps its shared part in a sharedindex file, which git looks for in the Git directory and beside
  // the index (checked with Git 2.41). The one beside the index is checked here.
  const shared = readdirSync(gitdir).filter(name => /^sharedindex\./i.test(name)).map(name => join(gitdir, name))
  // Git would follow a link in these.
  for (const path of [index, ...shared, join(common, 'info'), exclude]) {
    check(!stat(path)?.isSymbolicLink(), 'index, sharedindex, info and info/exclude of the Git directory must not be links')
  }
  // Git reads an index of another object format as garbage, which can list nothing without an error.
  const config = join(common, 'config')
  check(!plain(config, maxText, 'config') || !objectFormat.test(readFileSync(config, 'latin1')),
    'The config of the project names an object format other than sha1 (a SHA-256 repository is not supported)')
  for (const path of shared) plain(path, maxIndex, 'sharedindex')
  return {
    index: plain(index, maxIndex, 'index') ? index : undefined,
    exclude: plain(exclude, maxText, 'info/exclude') ? readFileSync(exclude) : undefined
  }
}

// Git can fail to read a part of the index, report it as an error and still exit with 0.
function answer(result, statuses) {
  check(result.error?.code !== 'ENOENT', 'git was not found on PATH')
  check(result.error?.code !== 'ETIMEDOUT', 'git did not answer within 30 seconds')
  const error = /^(?:error|fatal|BUG): .*/m.exec(result.stderr ?? '')?.[0]
  check(!result.error && !error && statuses.includes(result.status),
    'Git reported an error for the project: ' + JSON.stringify((error ?? result.error?.code ?? 'exit ' + result.status).slice(0, 200)))
  return result
}

// The questions, with a Git directory made for them: what git tracks of .agent, and whether it ignores all of the
// places with core.ignorecase on and off. Returns the second answer.
function ask(root, { index, exclude }, places) {
  // No GIT_ variable of the caller, so no other repository, index or setting takes part. Messages stay in
  // English, and nothing is fetched.
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(?:GIT_|LC_ALL$)/i.test(key)))
  Object.assign(env, { LC_ALL: 'C', GIT_NO_LAZY_FETCH: '1', GIT_ALLOW_PROTOCOL: 'none' })
  if (index) env.GIT_INDEX_FILE = index
  const gitdir = mkdtempSync(join(tmpdir(), 'design-bridge-git-'))
  try {
    for (const name of ['objects', 'refs', 'info']) mkdirSync(join(gitdir, name))
    writeFileSync(join(gitdir, 'HEAD'), 'ref: refs/heads/main\n')
    writeFileSync(join(gitdir, 'config'), settings)
    if (exclude) writeFileSync(join(gitdir, 'info/exclude'), exclude)
    // -C keeps the paths relative to the project, even when this script lies inside it. Only .gitignore and
    // info/exclude count: the project's settings can replace the user's core.excludesFile, so that the user's own
    // git would ignore less than this one.
    const git = (...args) => spawnSync('git', ['-C', root, '--git-dir=' + gitdir, '--work-tree=' + root,
      '-c', 'core.fsmonitor=false', '-c', 'core.sparseCheckout=false', '-c', 'core.protectNTFS=true',
      '-c', 'core.excludesFile=/dev/null', ...args],
    { cwd: here, env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true, timeout: 30000, maxBuffer: maxIndex })
    // All of .agent in any spelling. A pathspec that ignores case is matched against every entry, so an index out
    // of order cannot hide one from a search by prefix.
    const listed = git('ls-files', '-z', '--', ':(icase).agent')
    // The buffer is as large as the largest index. A listing past it is not read whole, so it counts as tracked.
    check(listed.error?.code !== 'ENOBUFS' && !answer(listed, [0]).stdout.split('\0').some(path => localData.test(path)),
      'Tracked local data: git tracks .agent, .agent/.local or a file below it in the project')
    // The project's settings can turn core.ignorecase either way, and a rule can count one way only. Git lists the
    // places that it ignores, one in each line.
    return ['true', 'false'].every(value => answer(
      git('-c', 'core.ignorecase=' + value, 'check-ignore', '--no-index', '--', ...places), [0, 1]).stdout.split('\n').filter(Boolean).length === places.length)
  } finally {
    // A folder left behind must not replace the answer.
    try { rmSync(gitdir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }) } catch {}
  }
}

// What git, reading neither the Git settings of the project nor its objects, says about .agent/.local/. Either
// { problem }, the reason to refuse the project: its repository information does not pass, or git tracks a part of
// the folder. Or { ignored }, whether git ignores all of the places that the caller names: the folder below it that is
// written to, as a relative path with a slash at its end, and a file in it, with no link on the way to either. The
// folder is not enough: a project can take back the rule for what is in it, and in a .gitignore file a line of spaces,
// or an empty one with CRLF, matches any path that ends with a slash. Nor is the file, which a rule can name alone.
// That git does not ignore them refuses nothing. It is a state that the caller reports, and the skill asks the user
// about it. Call it before the plugin writes there or trusts what is there. It does not promise that the user's own
// git sees the same in a .git that someone else prepared (the limits are listed in references/git-check.md).
export function gitBoundary(root, places) {
  let found
  try {
    found = inspect(root)
  } catch (error) {
    return { problem: error instanceof Refused ? error.message : 'The repository information of the project cannot be read' }
  }
  try {
    return { ignored: ask(root, found, places) }
  } catch (error) {
    return { problem: error instanceof Refused ? error.message : 'Git could not be asked about the project (' + error.code + ')' }
  }
}
