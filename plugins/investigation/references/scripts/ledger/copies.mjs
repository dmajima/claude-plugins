// A copy of a repository inside the task folder: of one that is only on a server, of a folder that somebody handed over, or of another version.
// This is the only part that goes to the network, and only to the address that was named for it.
import { spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { lstatSync, readdirSync, renameSync, rmSync, statSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { InputError, need } from './files.mjs'
import { findGit, openRepository } from './git.mjs'
import { readAddress } from './links.mjs'
import { mask } from './mask.mjs'
import { enter, patiently, WORK } from './store.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const REPOS = ['workspace', 'repos']
const FOLDER = /^[\p{L}\p{N}][\p{L}\p{N}._-]{0,59}$/u
const remove = dir => rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })

const schemeOf = text => /^([a-z][a-z0-9+.-]+):\/\//i.exec(text)?.[1].toLowerCase()
// git@example.com:team/shop.git is an address, but neither C:\work\shop nor ext::program is one.
export const isFolder = from => { const text = String(from ?? '').trim(); return !schemeOf(text) && !/^(?:[\w.-]+@)?[\w.-]{2,}:(?!:|[\\/]{2})\S+$/.test(text) }
// Say what to give instead, before anything is made.
export function sourceOf(from) {
  const given = String(from ?? '').trim(), scheme = schemeOf(given), text = scheme ? given.replaceAll(' ', '%20') : given
  need(text && text.length <= 400 && !/[\x00-\x1f\x7f]/.test(text), 'give --from with the address of a repository or a folder')
  if (isFolder(text)) {
    const folder = resolve(text), like = /^[\w.-]+(?:\/[\w.-]+)+$/.test(text) ? `. For a repository on a server write the whole address, such as https://${/^[\w-]+\.[\w.-]+\//.test(text) ? text : 'github.com/' + text}` : ''
    need(statSync(folder, { throwIfNoEntry: false })?.isDirectory(), `no such folder: ${text}${like}`)
    const repo = openRepository(folder)
    need(repo.git && repo.head, `${text} holds no Git history. Give it as --root instead`)
    return { from: repo.root, folder: true, repo, name: repo.root.split(/[\\/]/).at(-1) }
  }
  need(!scheme || ['https', 'http', 'ssh'].includes(scheme), `an address that starts with ${scheme}:// is not used. Give one with https, http or ssh`)
  need(!/^[^/]*\/\/[^/@]*:[^/@]*@/.test(text), 'the address holds a password or a token. Give it without them. Git signs in with what is stored on this machine')
  const at = readAddress(text)
  need(at, 'this is not the address of a repository')
  const [, change] = /^(?:pull|merge_requests)\/(\d+)/.exec(at.rest) ?? []
  const version = change ? `refs/${at.rest.startsWith('pull') ? 'pull' : 'merge-requests'}/${change}/head` : /^(?:tree|blob|src|commit|commits)\/(?:branch\/|tag\/|commit\/)?([^/]+)/.exec(at.rest)?.[1] ?? /[?&]version=G[BTC]([^&#]+)/.exec(text)?.[1]
  need(!at.rest && !/[?#]/.test(text), `this is the address of a page. Give the one of its repository, ${at.web}${version ? `, and the version with --at, such as --at ${version}` : ''}`)
  return { from: /^http/.test(scheme ?? '') ? text.replace(/\/\/[^/@]*@/, '//').replace(/\/+$/, '') : text, name: at.path.split('/').at(-1) }
}

// Where the settings of the user say how to sign in, or which way leads out, they stay. What would lead Git to another folder goes.
const MISLEADING = /^GIT_(?:DIR|WORK_TREE|INDEX_FILE|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|COMMON_DIR|NAMESPACE|PREFIX|TEMPLATE_DIR|CEILING_DIRECTORIES|EXTERNAL_DIFF|PAGER|TRACE.*|REDIRECT_.*)$/i
function runner(program, folder) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !MISLEADING.test(key)))
  // Nobody sits here to type a password. Large files stay on the server. Messages in English can be recognised.
  Object.assign(env, { GIT_ALLOW_PROTOCOL: folder ? 'file' : 'https:http:ssh', GIT_TERMINAL_PROMPT: '0', GCM_INTERACTIVE: 'never', GIT_LFS_SKIP_SMUDGE: '1', LC_ALL: 'C' })
  const run = (args, options = []) => spawnSync(program, ['--no-pager', ...options, ...args], { cwd: here, env, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, timeout: 30 * 60 * 1000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
  const ssh = env.GIT_SSH_COMMAND ?? (run(['config', '--get', 'core.sshCommand']).stdout?.trim() || 'ssh')
  if (!env.GIT_SSH && /(?:^|[\\/"'\s])ssh(?:\.exe)?["']?(?:\s|$)/i.test(ssh)) env.GIT_SSH_COMMAND = ssh + ' -oBatchMode=yes'
  // The files may ask for any filter that the user has set up. Take them as they are stored.
  const filters = [...new Set([...(run(['config', '--name-only', '--get-regexp', '^filter\\.']).stdout ?? '').matchAll(/^filter\.(.+)\.\w+$/gm)].map(match => match[1]))]
  const plain = [...['core.hooksPath=/dev/null', 'core.longPaths=true', 'core.fsmonitor=false', 'submodule.recurse=false', 'advice.detachedHead=false', 'clone.defaultRemoteName=origin'], ...filters.flatMap(name => ['smudge=', 'process=', 'required=false'].map(end => `filter.${name}.${end}`))].flatMap(item => ['-c', item])
  return args => run(args, plain)
}

const MISSING = /remote branch .+ not found|couldn't find remote ref|not our ref|unadvertised object/i
const CLOSED = /could not resolve|failed to connect|couldn't connect|connection (?:refused|timed out|reset)|network is unreachable|operation timed out|CONNECT tunnel|from proxy/i
const LOCKED = /could not read (?:username|password)|authentication failed|prompts disabled|permission denied|access denied|error: 40[134]|not found|host key verification failed|could not read from remote/i
function explain({ stderr, error }, from, at) {
  const lines = (stderr ?? '').split(/\r?\n/).filter(line => /^(?:fatal|error|remote|ssh|git@|host key|permission)/i.test(line)), said = 'Git reports: "' + mask(lines.slice(0, 3).join(' / ') || error?.code || 'no message', {}).slice(0, 400) + '"'
  if (error?.code === 'ETIMEDOUT') return `${from} took longer than 30 minutes. Take only the version itself with --history none`
  if (/invalid path/.test(stderr)) return `${from} holds file names that this system cannot write (${said}). Investigate it on Linux or in a cloud session, or read single files with a tool of the host`
  if (MISSING.test(stderr)) return `${from} has no branch, tag or commit "${at}", or the server gives it only together with the history. Leave out --history none`
  if (CLOSED.test(stderr)) return `commands do not reach ${from} from here (${said}). Ask the user to let this command use the network, or read single files with a tool of the host`
  if (LOCKED.test(stderr)) return `the server does not show ${from} to this machine, or it does not exist (${said}). Check the address with the user. To sign in, the user runs Git or "gh auth login" in a terminal of their own, or adds the repository to the cloud session. Otherwise read single files with a tool of the host`
  return `git could not copy ${from}: ${said}`
}

// Take the copy beside the tasks first. A command that fails or is stopped leaves no half of it behind in a task.
export function takeCopy(home, { from, at, history = 'all' }) {
  const source = sourceOf(from), program = findGit(home.root)
  need(program, 'git was not found on PATH')
  need(at === undefined || /^(?!-)[^\x00-\x20\x7f~^:?*[\\]{1,200}$/.test(at), 'invalid --at')
  need(['all', 'none'].includes(history), '--history is "all" or "none"')
  const work = enter(home.root, WORK, true), run = runner(program, source.folder)
  // Another command may be sweeping at the same time. What is left then goes the next time.
  for (const name of readdirSync(work)) if (/^\.copy-/.test(name) && Date.now() - (lstatSync(join(work, name), { throwIfNoEntry: false })?.mtimeMs ?? Infinity) > 6 * 3600 * 1000) try { remove(join(work, name)) } catch { /* it lies beside the tasks */ }
  const dir = join(work, `.copy-${process.pid}-${randomUUID().slice(0, 4)}`), short = history === 'none', exact = /^(?:[0-9a-f]{40}|[0-9a-f]{64}|refs\/.+)$/.test(at ?? '')
  const git = (...args) => { const result = run(args); if (result.status !== 0) throw new InputError(explain(result, source.from, at)); return result }
  const ask = (...args) => { const result = run(['-C', dir, ...args]); return result.status === 0 ? result.stdout.trim() : '' }
  // A link of the repository could lead a reader out of it, so it becomes a small file that names its target.
  const settings = ['core.symlinks=false', 'core.autocrlf=false', 'core.longPaths=true']
  try {
    if (short && exact) {
      git('init', '--quiet', '--template=', dir)
      for (const item of settings) git('-C', dir, 'config', ...item.split('='))
      git('-C', dir, 'remote', 'add', 'origin', source.from)
      git('-C', dir, 'fetch', '--quiet', '--depth', '1', 'origin', at)
      git('-C', dir, 'checkout', '--quiet', '--detach', 'FETCH_HEAD', '--')
    } else {
      const { stderr } = git('clone', '--quiet', '--template=', ...settings.flatMap(item => ['-c', item]), ...(source.folder ? ['--no-local'] : []), ...(short ? ['--depth', '1', ...(at ? ['--branch', at] : [])] : at ? ['--no-checkout'] : []), '--', source.from, dir)
      if (at && !short) choose(at, { dir, git, ask, source })
      source.warnings = stderr.split(/\r?\n/).filter(line => line.trim() && !/^remote: /.test(line)).slice(0, 10).map(line => mask(line, {}))
    }
    const repo = openRepository(dir)
    need(repo.head, `${source.from} holds no commit yet`)
    // The copy of a folder belongs to the same server as the folder, when the server has this version too.
    const known = source.folder && source.repo.address(repo.head)
    if (known && readAddress(known)) git('-C', dir, 'config', 'remote.origin.url', known)
    return { dir, repo, name: source.name, warnings: source.warnings ?? [], record: { from: source.from, ...(at && { at }), ...(short && { history }) }, discard: () => { if (lstatSync(dir, { throwIfNoEntry: false })) remove(dir) } }
  } catch (error) {
    remove(dir)
    throw error
  }
}

function choose(at, { dir, git, ask, source: { from, folder, repo } }) {
  const commit = name => ask('rev-parse', '--verify', '--quiet', '--end-of-options', name + '^{commit}')
  if (commit('refs/remotes/origin/' + at)) return git('-C', dir, 'checkout', '--quiet', '-B', at, 'refs/remotes/origin/' + at, '--')
  let id = commit('refs/tags/' + at) || (/^[0-9a-f]{7,40}$/i.test(at) ? commit(at) : '')
  // An ordinary copy leaves out a pull request, and whatever the folder itself knows only from its server.
  const rest = !id && (/^refs\//.test(at) ? at : folder && repo.find(at))
  if (rest) { git('-C', dir, 'fetch', '--quiet', 'origin', rest); id = commit('FETCH_HEAD') }
  if (!id) {
    const names = ask('for-each-ref', '--sort=-creatordate', '--format=%(refname:lstrip=2)', 'refs/tags', 'refs/remotes/origin').split('\n').map(name => name.replace(/^origin\//, '')).filter(name => name && name !== 'HEAD')
    const near = names.filter(name => name.toLowerCase().includes(at.toLowerCase().replace(/^v/, '')))
    need(false, `${from} has no branch, tag or commit "${at}". ${near.length ? 'Near it' : 'There are'}: ${(near.length ? near : names).slice(0, 8).join(', ')}`)
  }
  git('-C', dir, 'checkout', '--quiet', '--detach', id, '--')
}

const placeOf = (taskDir, folder) => { need(FOLDER.test(folder), 'invalid folder name of a copy: ' + folder); return join(enter(taskDir, REPOS, true), folder) }
// Whatever else lies there is not ours to throw away.
export const checkPlace = (taskDir, folder) => need(!lstatSync(placeOf(taskDir, folder), { throwIfNoEntry: false }), `workspace/repos/${folder} exists already, and it was not made by this command. Move it aside, or choose another name with --as`)
export function placeCopy(taskDir, folder, copy) {
  const target = placeOf(taskDir, folder), old = lstatSync(target, { throwIfNoEntry: false }), aside = copy.dir + '-old'
  need(!old || (old.isDirectory() && !old.isSymbolicLink()), 'unexpected link: ' + folder)
  if (old) patiently(() => renameSync(target, aside))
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
  const repo = openRepository(dir), folder = /^(?:[a-z]:)?[\\/]/i.test(record.from) && record.from.split(/[\\/]/).filter(Boolean).at(-1)
  return { ...repo, copy: record, taken: statSync(join(dir, '.git/HEAD')).mtime, address: () => repo.origin(), privateNames: () => [...repo.privateNames(), ...(folder ? [folder] : [])] }
}
