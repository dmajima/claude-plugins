// Disposable repositories and the packaged command. No network, no user configuration.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { cpSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { rm } from 'node:fs/promises'
import { availableParallelism, tmpdir } from 'node:os'
import { delimiter, dirname, join, resolve } from 'node:path'
import { after } from 'node:test'
import { packaged } from '../../support/packaged.mjs'
import { repository as repo, windows } from '../../support/repo.mjs'
export { repo, windows }

// The scripts are tried as they reach the user. In the sources the shared parts are missing.
export const plugin = packaged('investigation'), scripts = join(plugin, 'scripts')
// Nearly all of the time goes into starting programs, so as many tests run side by side as the machine can bear.
export const concurrency = Math.max(4, Math.min(12, Math.floor(availableParallelism() / 2)))

// Hundreds of small repositories come together in one run, in a folder of their own outside of every repository. They are taken away again side by side at the end. V100_KEEP leaves them there to be looked at.
const place = realpathSync.native(mkdtempSync(join(tmpdir(), 'inv-')))
export const sandbox = prefix => mkdtempSync(join(place, prefix))
// Another program may still hold a file. What stays then is taken away on the way out, or by the system one day.
if (process.env.NODE_TEST_CONTEXT && !process.env.V100_KEEP) after(() => Promise.allSettled(readdirSync(place).map(name => rm(join(place, name), { recursive: true, force: true, maxRetries: 3, retryDelay: 50 }))))
process.on('exit', () => { if (!process.env.V100_KEEP) try { rmSync(place, { recursive: true, force: true, maxRetries: 3 }) } catch { /* see above */ } })

// Whatever may need a server belongs to the entry that goes to the network.
const entry = args => join(scripts, args[0] === 'copy' || args.some(arg => /^--(?:from|previous)\b/.test(arg)) ? 'fetch.mjs' : 'ledger.mjs')
// The tests may themselves run in the cloud, and inside of another test. A host may also have told Windows not to look for programs in the current directory, which would hide that the scripts do.
const clean = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(?:GIT_|CLAUDE_CODE_REMOTE$|NODE_TEST|NODE_OPTIONS$|NoDefaultCurrentDirectoryInExePath$)/i.test(key)))
export const env = { ...clean, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(place, 'no-such-settings') }
// On Windows the first git.exe may do nothing but start the real one, which is twice as slow, thousands of times. The first bash.exe may be the one of WSL. The right ones lie beside the programs of Git.
export let bash = 'bash'
if (windows) {
  const name = Object.keys(env).find(key => key.toUpperCase() === 'PATH'), programs = execFileSync('git', ['--exec-path'], { env, encoding: 'utf8', windowsHide: true }).trim()
  env[name] = [resolve(programs, '../../bin'), env[name]].join(delimiter)
  bash = resolve(programs, '../../../bin/bash.exe')
}
// What Git Bash starts as an administrator reads files that are closed to everybody else. That is how GitHub Actions runs the tests on Windows.
export const canRead = path => { try { readFileSync(path); return true } catch { return false } }
export const put = (root, path, content) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), content) }
// After a commit Git tidies up in the background, with a lock in .git/objects that comes and goes. A copy made meanwhile can fail.
export const git = (root, ...args) => execFileSync('git', ['-c', 'core.autocrlf=false', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0', '-c', 'user.name=Fixture Author', '-c', 'user.email=t@example.invalid', ...args], { cwd: root, env, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] }).trim()
export const commit = (root, message) => { git(root, 'add', '-A'); git(root, 'commit', '-qm', message); return git(root, 'rev-parse', 'HEAD') }

// A task is numbered within its day. Tests that count on one day work in a region where it is about noon now, so midnight never falls between two commands. (The signs of these names are turned round.)
export const noon = () => { const ahead = 12 - new Date().getUTCHours(), zone = `Etc/GMT${ahead > 0 ? '-' : '+'}${Math.abs(ahead)}`; return { zone, file: { '.agent/project.md': `- タイムゾーン　${zone}\n` } } }

export const source = 'class Shipping {\n  // free from 5000\n  decimal Fee(decimal total, bool member) {\n    var limit = config.Get("FreeLimit", 5000);\n    if (member) return 0;\n    return total >= limit ? 0 : 550;\n  }\n}\n'
const copyOf = from => { const root = sandbox('inv-'); cpSync(from, root, { recursive: true }); return root }
let empty
function build(files) {
  if (!empty) { empty = sandbox('inv-'); git(empty, 'init', '-q', '-b', 'main', '--template=') }
  const root = copyOf(empty)
  for (const [path, content] of Object.entries(files)) put(root, path, content)
  git(root, 'add', '-A'); git(root, 'commit', '-qm', 'first')
  return root
}
// Most tests begin with the same files, and some build the same repository again and again. Git makes it once, and the tests get copies.
const specimens = new Map()
export function project(extra = {}, { ignore = true } = {}) {
  const files = { '.gitignore': ignore ? '/.agent/.local/\n' : 'node_modules/\n', 'src/Shipping.cs': source, 'app.config': '<add key="FreeLimit" value="8000" />\n', 'docs/spec.md': 'free from 5000\n', ...extra }, key = JSON.stringify(files)
  // A repository that is asked for once needs no copy.
  if (Object.keys(extra).length && !specimens.has(key)) { specimens.set(key, null); return build(files) }
  if (!specimens.get(key)) specimens.set(key, build(files))
  return copyOf(specimens.get(key))
}
export const runWith = ({ script, ...extra }, root, ...args) => new Promise(done => execFile(process.execPath, [script ? join(scripts, script) : entry(args), ...args, '--root', root], { cwd: place, env: { ...env, ...extra }, encoding: 'utf8', windowsHide: true, maxBuffer: 64 * 1024 * 1024 },
  (error, stdout, stderr) => done({ code: error ? error.code : 0, out: stdout, err: stderr })))
export const run = (root, ...args) => runWith({}, root, ...args)
export async function ok(root, ...args) { const r = await run(root, ...args); assert.equal(r.code, 0, args.join(' ') + '\n' + r.err + r.out); return r.out }
export async function fails(pattern, root, ...args) { const r = await run(root, ...args); assert.equal(r.code, 1, r.out); assert.match(r.err, /^ERROR\n/); assert.match(r.err, pattern); return r.err }

let serial = 0
export async function open(root, ...options) {
  const out = await ok(root, 'start', '--topic', 't', ...options)
  const task = /^task (\S+)$/m.exec(out)[1]
  const dir = join(root, '.agent/.local/work', task)
  const write = notes => { const name = `workspace/n${++serial}.json`; put(dir, name, typeof notes === 'string' ? notes : JSON.stringify(notes)); return name }
  return {
    task, dir, out,
    add: notes => ok(root, 'add', '--task', task, '--notes', write(notes)), reject: (pattern, notes) => fails(pattern, root, 'add', '--task', task, '--notes', write(notes)),
    do: (operation, ...args) => ok(root, operation, '--task', task, ...args), refuse: (pattern, operation, ...args) => fails(pattern, root, operation, '--task', task, ...args),
    ledger: () => JSON.parse(readFileSync(join(dir, 'investigation.json'), 'utf8')), read: path => readFileSync(join(dir, path), 'utf8')
  }
}
// The folder of a task reached another machine, where nothing is remembered of what it has hidden.
export const handOn = t => rmSync(join(t.dir, '..', '.fingerprints', t.task + '.json'))
export const q = { id: 'Q1', type: 'explain', text: 'When is shipping free?' }
export const fee = { id: 'E1', path: 'src/Shipping.cs', lines: '4-6', expect: 'FreeLimit', fact: 'members pay nothing' }
export const base = { title: 'Shipping', request: 'Find the rule', questions: [{ ...q, answer: 'C1' }], evidence: [fee], claims: [{ id: 'C1', q: 'Q1', text: 'Members always ship free', supports: ['E1'] }] }
export const result = (brief, target, verdict, extra) => ({ brief, target, verdict, tried: ['looked for another path'], opened: ['src/Shipping.cs:1-8'], ...extra })
