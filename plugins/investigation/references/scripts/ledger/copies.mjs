// A copy of a repository inside the task folder: of one that is only on a server, of a folder that somebody handed over, or of another version.
// This is the only part that goes to the network, and only to the address that was named for it.
import { spawnSync } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { decode, InputError, isAsset, isEnvFile, isNear, linkFinder, need, unify } from './files.mjs'
import { findGit, openRepository, SILENT } from './git.mjs'
import { readAddress } from './links.mjs'
import { mask } from './mask.mjs'
import { listFiles } from './scan.mjs'
import { enter, locked, patiently, WORK } from './store.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const REPOS = ['workspace', 'repos']
// Windows keeps some names for devices.
const FOLDER = /^(?!(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$))[\p{L}\p{N}][\p{L}\p{N}._-]{0,59}$/iu
const HALF = /^\.copy-\d+-[0-9a-f]{4}(?:-old)?$/
const remove = dir => rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })

const schemeOf = text => /^([a-z][a-z0-9+.-]+):\/\//i.exec(text)?.[1].toLowerCase()
// git@example.com:team/shop.git is an address, but neither C:\work\shop nor ext::program is one.
export const isFolder = from => { const text = String(from ?? '').trim(); return !schemeOf(text) && !/^(?:[\w.-]+@)?[\w.-]{2,}:(?!:|[\\/]{2})\S+$/.test(text) }
// An address leads away from this machine, and so does a folder that another computer shares.
export const staysHere = from => isFolder(from) && isNear(String(from ?? '').trim())
const isDirectory = path => { try { return statSync(path).isDirectory() } catch { return false } }
// Say what to give instead, before anything is made.
export function sourceOf(from) {
  const given = String(from ?? '').trim(), scheme = schemeOf(given), text = scheme ? given.replaceAll(' ', '%20') : given
  need(text && text.length <= 400 && !/[\x00-\x1f\x7f]/.test(text), 'give --from with the address of a repository or a folder')
  if (isFolder(text)) {
    const folder = resolve(text), like = /^[\w.-]+(?:\/[\w.-]+)+$/.test(text) ? `. For a repository on a server write the whole address, such as https://${/^[\w-]+\.[\w.-]+\//.test(text) ? text : 'github.com/' + text}` : ''
    need(isDirectory(folder), `no such folder: ${text}${like}`)
    const isBare = ['HEAD', 'objects', 'refs'].every(name => lstatSync(join(folder, name), { throwIfNoEntry: false })) && !lstatSync(join(folder, '.git'), { throwIfNoEntry: false })
    need(!isBare, `${text} is a bare repository, the form in which a server keeps it. There are no files in it to read. Make an ordinary clone of it in a new folder first (git clone ${text} <new folder>), then give that folder`)
    const repo = openRepository(folder, { anywhere: true })
    need(repo.git && repo.head, `${text} holds no Git history. Give it as --root instead`)
    return { from: repo.root, folder: true, repo, name: repo.root.split(/[\\/]/).at(-1) }
  }
  need(!scheme || ['https', 'http', 'ssh'].includes(scheme), `an address that starts with ${scheme}:// is not used. Give one with https, http or ssh`)
  // user:password@host, with "//" before it or without. A port is no password.
  need(!(scheme ? /^[^/]*\/\/[^/@]*:(?!\d+\/)[^@]*@/ : /^[^/@]*:[^@]*@[^/@]*:/).test(text), 'the address holds a password or a token. Give it without them. Git signs in with what is stored on this machine')
  const at = readAddress(text.replace(/[?#;].*$/s, ''))
  need(at, 'this is not the address of a repository')
  const [, change] = /^(?:pull|merge_requests)\/(\d+)/.exec(at.rest) ?? []
  const version = change ? `refs/${at.rest.startsWith('pull') ? 'pull' : 'merge-requests'}/${change}/head` : /^(?:tree|blob|src|commit|commits)\/(?:branch\/|tag\/|commit\/)?([^/]+)/.exec(at.rest)?.[1] ?? /[?&]version=G[BTC]([^&#]+)/.exec(text)?.[1]
  need(!at.rest && !/[?#;]/.test(text), `this is the address of a page. Give the one of its repository, ${at.web}${version ? `, and the version with --at, such as --at ${version}` : ''}`)
  return { from: /^http/.test(scheme ?? '') ? text.replace(/\/\/[^/@]*@/, '//').replace(/\/+$/, '') : text, name: at.path.split('/').at(-1) }
}

// Where the settings of the user say how to sign in, or which way leads out, they stay. What would lead Git to another folder goes.
const MISLEADING = /^GIT_(?:DIR|WORK_TREE|INDEX_FILE|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|COMMON_DIR|NAMESPACE|PREFIX|TEMPLATE_DIR|CEILING_DIRECTORIES|EXTERNAL_DIFF|PAGER|TRACE.*|REDIRECT_.*)$/i
function runner(program, folder) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !MISLEADING.test(key)))
  // Nobody sits here to type a password. Large files stay on the server. Messages in English can be recognised.
  // These scripts may lie inside the repository that is investigated. Its settings are not those of the user.
  Object.assign(env, SILENT, { GIT_CEILING_DIRECTORIES: dirname(here), GIT_ALLOW_PROTOCOL: folder ? 'file' : 'https:http:ssh', GIT_TERMINAL_PROMPT: '0', GCM_INTERACTIVE: 'never', GIT_LFS_SKIP_SMUDGE: '1', LC_ALL: 'C' })
  const run = (args, options = [], more) => spawnSync(program, ['--no-pager', ...options, ...args], { cwd: here, env: { ...env, ...more }, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, timeout: 30 * 60 * 1000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
  const ssh = env.GIT_SSH_COMMAND ?? (run(['config', '--get', 'core.sshCommand']).stdout?.trim() || 'ssh')
  if (!env.GIT_SSH && /(?:^|[\\/"'\s])ssh(?:\.exe)?["']?(?:\s|$)/i.test(ssh)) env.GIT_SSH_COMMAND = ssh + ' -oBatchMode=yes'
  const plain = ['core.hooksPath=/dev/null', 'core.longPaths=true', 'core.fsmonitor=false', 'submodule.recurse=false', 'advice.detachedHead=false', 'clone.defaultRemoteName=origin',
    // The server that was named may point to another one. Nobody has agreed to ask that.
    'http.followRedirects=false', 'transfer.bundleURI=false', 'fetch.uriProtocols='].flatMap(item => ['-c', item])
  return (args, more) => run(args, plain, more)
}

// A server that has moved a repository, or wants ".git" behind its name, says so. On the same server that is still the same place.
const MOVED = /returned error: 30[1278]\b/
function movedTo(run, address) {
  const [, place] = /<= recv header: location: *(\S+)/i.exec(run(['ls-remote', '--', address, 'HEAD'], { GIT_TRACE_CURL: '1', GIT_TRACE_CURL_NO_DATA: '1' }).stderr ?? '') ?? []
  if (!place) return null
  const old = new URL(address), next = new URL(place, address), target = next.origin + next.pathname.replace(/\/info\/refs$/, '')
  need(/\/info\/refs$/.test(next.pathname), `${address} answers with another page, ${target}. Mostly it wants somebody to sign in there. Check the address with the user`)
  const same = next.hostname === old.hostname && (next.protocol === old.protocol ? next.port === old.port : next.protocol === 'https:' && !old.port && !next.port)
  need(same, `${address} sends on to another server, ${target}, so nothing was copied. Look at that address with the user, then give it with --from`)
  return target
}

const MISSING = /remote branch .+ not found|couldn't find remote ref|not our ref|unadvertised object/i
const CLOSED = /could not resolve|failed to connect|couldn't connect|connection (?:refused|timed out|reset)|network is unreachable|operation timed out|CONNECT tunnel|from proxy/i
const LOCKED = /could not read (?:username|password)|authentication failed|prompts disabled|permission denied|access denied|error: 40[134]|not found|host key verification failed|could not read from remote/i
function explain({ stderr, error }, { from, folder }, at) {
  const lines = (stderr ?? '').split(/\r?\n/).filter(line => /^(?:fatal|error|remote|ssh|git@|host key|permission)/i.test(line)), said = 'Git reports: "' + mask(lines.slice(0, 3).join(' / ') || error?.code || 'no message', {}).replace(/[\x00-\x1f\x7f-\x9f]+/g, ' ').slice(0, 400) + '"'
  if (error?.code === 'ETIMEDOUT') return `${from} took longer than 30 minutes. Take only the version itself with --history none`
  if (/invalid path/.test(stderr)) return `${from} holds file names that this system cannot write (${said}). Investigate it on Linux or in a cloud session, or read single files with a tool of the host`
  if (MISSING.test(stderr)) return `${from} has no branch, tag or commit "${at}", or the server gives it only together with the history. Leave out --history none`
  if (folder) return /promisor|lazy fetch|transport '[^']*' not allowed/.test(stderr) ? `${from} is a partial clone, and some of its files lie only on its server. Look at the folder itself with --root, or give the address of its server` : `git could not copy ${from}: ${said}`
  if (CLOSED.test(stderr)) return `commands do not reach ${from} from here (${said}). Ask the user to let this command use the network, or read single files with a tool of the host`
  if (LOCKED.test(stderr)) return `the server does not show ${from} to this machine, or it does not exist (${said}). Check the address with the user. To sign in, the user runs Git or "gh auth login" in a terminal of their own, or adds the repository to the cloud session. Otherwise read single files with a tool of the host`
  return `git could not copy ${from}: ${said}`
}

// Git may keep a file in another form than it has on the disk: a large file as a pointer, a text in UTF-8, and "$Id$" without its version.
function isStoredAs(repo, path, bytes) {
  const stored = repo.blob('HEAD', path)
  const [, sum] = /^version https:\/\/git-lfs\.github\.com\/spec\/v1\n(?:.*\n)*?oid sha256:([0-9a-f]{64})\n/.exec(stored.subarray(0, 1024).toString('latin1')) ?? []
  if (sum) return createHash('sha256').update(bytes).digest('hex') === sum
  const wanted = repo.attempt('check-attr', '-z', 'working-tree-encoding', '--', path)?.toString('utf8').split('\0')[2] ?? 'unset', name = /^(?:unspecified|set|unset)$/.test(wanted) ? undefined : wanted.replace(/-BOM$/i, '')
  const plain = (bytes, name) => { try { return unify(decode(bytes, name)?.text ?? '').replace(/^\ufeff/, '').replace(/\$Id: [^$\n]*\$/g, '$Id$') } catch (error) { if (error instanceof InputError) return null; throw error } }, text = plain(stored)
  return Boolean(text) && text === plain(bytes, name)
}
// What lies in the folder and in none of its commits: files that were changed, added or taken away, and settings that Git ignores. "git status" would start
// the filters of that folder, so compare the content here. `all` is false when there was too much to read.
function uncommitted(repo) {
  const { files, skipped } = listFiles(repo), stored = new Map(repo.raw('ls-tree', '-r', '-z', '--full-tree', 'HEAD').toString('utf8').split('\0').flatMap(entry => { const [, id, path] = /^100\d{3} blob ([0-9a-f]+)\t([\s\S]+)$/.exec(entry) ?? []; return id ? [[path, id]] : [] }))
  const idOf = (bytes, size) => createHash(size === 64 ? 'sha256' : 'sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex'), behindLink = linkFinder(repo.root), began = Date.now(), found = []
  // Only a file with attributes can ask for another form.
  const mayDiffer = files.some(path => path.split('/').at(-1) === '.gitattributes' && /\b(?:filter|working-tree-encoding|ident)\b/.test(readFileSync(join(repo.root, path), 'latin1')))
  let all = true
  for (const path of files) {
    const id = stored.get(path)
    stored.delete(path)
    // Nobody searches pictures or quotes them.
    if (isAsset(path)) continue
    if (!id) { found.push(path); continue }
    if (Date.now() - began > 30000) { all = false; continue }
    let bytes
    try {
      // A link that took the place of a file is a change, and it may lead anywhere.
      if (!lstatSync(join(repo.root, path)).isFile() || behindLink(dirname(path))) { found.push(path); continue }
      bytes = readFileSync(join(repo.root, path))
    } catch (error) { if (error.code === 'ENOENT') found.push(path); continue }
    // Line breaks may have been changed on the way to the disk.
    if (idOf(bytes, id.length) !== id && idOf(Buffer.from(bytes.toString('latin1').replaceAll('\r\n', '\n'), 'latin1'), id.length) !== id && !(mayDiffer && isStoredAs(repo, path, bytes))) found.push(path)
  }
  const passed = new Set(skipped.map(([path]) => path))
  // What a build has made says nothing new.
  const ignored = skipped.flatMap(([path, reason]) => ['ignored', 'secret', 'closed'].includes(reason) && !stored.has(path) ? [path] : [])
  return { all, names: [...found.filter(path => !isEnvFile(path)), ...[...stored.keys()].filter(path => !passed.has(path) && !path.startsWith('.agent/') && !isAsset(path)), ...found.filter(isEnvFile), ...ignored].slice(0, 5000) }
}

// Take the copy beside the tasks first. A command that fails or is stopped leaves no half of it behind in a task.
export function takeCopy(home, { from, at, history = 'all' }) {
  const source = sourceOf(from), program = findGit(home.root)
  need(program, 'git was not found on PATH. Ask the user to install Git, or read single files with a tool of the host')
  need(at === undefined || /^(?!-)[^\x00-\x20\x7f~^:?*[\\]{1,200}$/.test(at), 'invalid --at')
  need(['all', 'none'].includes(history), '--history is "all" or "none"')
  const work = enter(home.root, WORK, true), run = runner(program, source.folder)
  // Another command may be sweeping at the same time. What is left then goes the next time.
  for (const name of readdirSync(work)) if (HALF.test(name) && Date.now() - (lstatSync(join(work, name), { throwIfNoEntry: false })?.mtimeMs ?? Infinity) > 6 * 3600 * 1000) try { remove(join(work, name)) } catch { /* it lies beside the tasks */ }
  const dir = join(work, `.copy-${process.pid}-${randomUUID().slice(0, 4)}`), short = history === 'none', exact = /^(?:[0-9a-f]{40}|[0-9a-f]{64}|refs\/.+)$/.test(at ?? '')
  const check = result => { if (result.status !== 0) throw new InputError(explain(result, source, at)); return result }, git = (...args) => check(run(args))
  const ask = (...args) => { const result = run(['-C', dir, ...args]); return result.status === 0 ? result.stdout.trim() : '' }
  let address = source.from
  const reach = work => {
    for (let steps = 0; ; steps++) {
      const result = run(work(address)), next = steps < 3 && !source.folder && MOVED.test(result.stderr) && movedTo(run, address)
      if (!next) return check(result)
      address = next
    }
  }
  // The folder is read by a program that obeys the settings of that folder, and they can name a command that fetches missing files.
  const serve = source.folder ? ['--upload-pack', `GIT_NO_LAZY_FETCH=1 GIT_ALLOW_PROTOCOL=${randomUUID()} git-upload-pack`] : []
  // A link of the repository could lead a reader out of it, so it becomes a small file that names its target.
  const settings = ['core.symlinks=false', 'core.longPaths=true'], warnings = []
  // The files may ask for any filter that the user has set up, which is a program as well. Take them as they are stored.
  const plainly = () => { mkdirSync(join(dir, '.git/info'), { recursive: true }); writeFileSync(join(dir, '.git/info/attributes'), '* -filter -text -ident !working-tree-encoding\n') }
  try {
    if (short && exact) {
      git('init', '--quiet', '--template=', dir)
      for (const item of settings) git('-C', dir, 'config', ...item.split('='))
      reach(to => ['-C', dir, 'fetch', '--quiet', '--depth', '1', ...serve, '--', to, at])
      git('-C', dir, 'remote', 'add', 'origin', address)
      plainly()
      git('-C', dir, 'checkout', '--quiet', '--detach', 'FETCH_HEAD', '--')
    } else {
      reach(to => ['clone', '--quiet', '--no-checkout', '--template=', ...serve, ...settings.flatMap(item => ['-c', item]), ...(source.folder ? ['--no-local'] : []), ...(short ? ['--depth', '1', ...(at ? ['--branch', at] : [])] : []), '--', to, dir])
      plainly()
      if (at && !short) choose(at, { dir, git, ask, source, serve })
      else if (ask('rev-parse', '--verify', '--quiet', 'HEAD^{commit}')) git('-C', dir, 'checkout', '--quiet', 'HEAD', '--')
    }
    const repo = openRepository(dir)
    if (!repo.head) { const names = branchesIn(ask); need(false, names.length ? `${source.from} does not say which branch is the main one. Give one with --at: ${names.slice(0, 8).join(', ')}` : `${source.from} holds no commit yet`) }
    // The copy of a folder belongs to the same server as the folder, when the server has this version too. A password in that address stays where it is.
    const known = source.folder && readAddress(source.repo.address(repo.head))
    if (known) git('-C', dir, 'config', 'remote.origin.url', known.web)
    // Whoever asks for a version does not mean what lies there beside it.
    const { all, names: left } = source.folder && !at ? uncommitted(source.repo) : { all: true, names: [] }
    if (left.length || !all) warnings.push(`only commits are copied. ${[left.length && `What is not committed there is missing here: ${left.slice(0, 8).join(', ')}${left.length > 8 ? ` and ${left.length - 8} more` : ''}`, !all && 'The folder is too large to check in time whether more is missing'].filter(Boolean).join('. ')}. To look at the folder as it is, use --root or "repos"`)
    if (address.replace(/\.git$/, '') !== source.from.replace(/\.git$/, '')) warnings.push(`the server calls this repository ${address} now`)
    return { dir, repo, name: source.name, warnings, record: { from: source.from, ...(at && { at }), ...(short && { history }), ...(left.length && { left }), ...(!all && { unchecked: true }) }, discard: () => { if (lstatSync(dir, { throwIfNoEntry: false })) remove(dir) } }
  } catch (error) {
    remove(dir)
    throw error
  }
}

const branchesIn = (ask, ...more) => ask('for-each-ref', '--sort=-creatordate', '--format=%(refname:lstrip=2)', ...more, 'refs/remotes/origin').split('\n').map(name => name.replace(/^origin\//, '')).filter(name => name && name !== 'HEAD')
function choose(at, { dir, git, ask, serve, source: { from, folder, repo } }) {
  const commit = name => ask('rev-parse', '--verify', '--quiet', '--end-of-options', name + '^{commit}')
  if (commit('refs/remotes/origin/' + at)) return git('-C', dir, 'checkout', '--quiet', '-B', at, 'refs/remotes/origin/' + at, '--')
  let id = commit('refs/tags/' + at) || (/^[0-9a-f]{7,40}$/i.test(at) ? commit(at) : '')
  // An ordinary copy leaves out a pull request, and whatever the folder itself knows only from its server.
  const rest = !id && (/^refs\//.test(at) ? at : folder && repo.find(at))
  if (rest) { git('-C', dir, 'fetch', '--quiet', ...serve, 'origin', rest); id = commit('FETCH_HEAD') }
  if (!id) {
    const names = branchesIn(ask, 'refs/tags'), near = names.filter(name => name.toLowerCase().includes(at.toLowerCase().replace(/^v/, '')))
    need(false, `${from} has no branch, tag or commit "${at}". ${near.length ? 'Near it' : 'There are'}: ${(near.length ? near : names).slice(0, 8).join(', ')}`)
  }
  git('-C', dir, 'checkout', '--quiet', '--detach', id, '--')
}

const placeOf = (taskDir, folder) => { need(FOLDER.test(folder), 'invalid folder name of a copy: ' + folder); return join(enter(taskDir, REPOS, true), folder) }
// Whatever else lies there is not ours to throw away.
export const checkPlace = (taskDir, folder, way = 'choose another name with --as') => need(!lstatSync(placeOf(taskDir, folder), { throwIfNoEntry: false }), `workspace/repos/${folder} exists already, and it was not made by this command. Move it aside, or ${way}`)
// `again`: an earlier command has put a copy there, and this one takes its place.
export const placeCopy = (taskDir, folder, copy, options) => locked(dirname(placeOf(taskDir, folder)), folder, () => put(taskDir, folder, copy, options))
function put(taskDir, folder, copy, { again = false } = {}) {
  if (!again) checkPlace(taskDir, folder)
  const target = placeOf(taskDir, folder), old = lstatSync(target, { throwIfNoEntry: false }), aside = copy.dir + '-old'
  need(!old || (old.isDirectory() && !old.isSymbolicLink()), 'unexpected link: ' + folder)
  try { if (old) patiently(() => renameSync(target, aside)) } catch (error) {
    if (!['EPERM', 'EACCES', 'EBUSY'].includes(error.code)) throw error
    need(false, `another program holds workspace/repos/${folder} open, such as an editor, a terminal or a search. Close it there, then run the command again. The old copy is still in place`)
  }
  try { patiently(() => renameSync(copy.dir, target)) } catch (error) { if (old) renameSync(aside, target); throw error }
  // What another program still holds open is swept away another day.
  try { if (old) remove(aside) } catch { /* it lies beside the tasks */ }
  return target
}

// A short name for the folder. Paths in it can be long already.
export const folderOf = name => { const plain = name.replace(/[^\p{L}\p{N}._-]+/gu, '-').replace(/^[^\p{L}\p{N}]+/u, '').slice(0, 40).replace(/[.-]+$/, ''); return FOLDER.test(plain) ? plain : 'target' }

// Null when the copy is gone. Everything else reads it like any other repository.
export function openCopy(taskDir, record) {
  need(FOLDER.test(record?.folder ?? ''), 'invalid folder name of a copy')
  const dir = enter(taskDir, [...REPOS, record.folder])
  if (!dir) return null
  need(lstatSync(join(dir, '.git/HEAD'), { throwIfNoEntry: false })?.isFile(), `the copy in workspace/repos/${record.folder} is damaged. Take it again with copy`)
  const head = join(dir, '.git/HEAD'), stamp = () => { const { ino, mtimeNs } = statSync(head, { bigint: true }); return `${ino} ${mtimeNs}` }, before = stamp()
  const repo = openRepository(dir), folder = /^(?:[a-z]:)?[\\/]/i.test(record.from) && record.from.split(/[\\/]/).filter(Boolean).at(-1)
  // Everything in a copy of a server came from there. In the copy of a folder that is known for the version it was taken from, and what stands before it.
  const known = commit => isFolder(record.from) ? repo.attempt('merge-base', '--is-ancestor', commit, 'HEAD') !== null : true
  return { ...repo, copy: record, left: record.left ?? [], taken: statSync(head).mtime, steady: () => { try { return stamp() === before } catch { return false } }, address: commit => readAddress(repo.origin()) && known(commit) ? repo.origin() : null, privateNames: () => [...repo.privateNames(), ...(folder ? [folder] : [])] }
}
