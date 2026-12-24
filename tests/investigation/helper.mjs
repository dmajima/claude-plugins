// Disposable repositories and the published command. No network, no user configuration.
import assert from 'node:assert/strict'
import { execFile, execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { repo, sandbox as make } from '../wave0/sandbox.mjs'
export { repo }

// Hundreds of small repositories come together in one run. They are taken away again when all went well, and stay to be looked at after a failure.
const made = []
export const sandbox = prefix => { const dir = make(prefix); made.push(dir); return dir }
process.on('exit', code => { if (!code) for (const dir of made) try { rmSync(dir, { recursive: true, force: true }) } catch { /* another program may still hold a file */ } })

const scripts = join(repo, 'plugins/investigation/references/scripts')
// Whatever may need a server belongs to the entry that goes to the network.
const entry = args => join(scripts, args[0] === 'copy' || args.some(arg => /^--(?:from|previous)\b/.test(arg)) ? 'fetch.mjs' : 'ledger.mjs')
// The tests may themselves run in the cloud.
const clean = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(?:GIT_|CLAUDE_CODE_REMOTE$)/i.test(key)))
export const env = { ...clean, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(repo, '.agent/.local/none') }
export const put = (root, path, content) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), content) }
export const git = (root, ...args) => execFileSync('git', ['-c', 'core.autocrlf=false', '-c', 'user.name=Fixture Author', '-c', 'user.email=t@example.invalid', ...args], { cwd: root, env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim()
export const commit = (root, message) => { git(root, 'add', '-A'); git(root, 'commit', '-qm', message); return git(root, 'rev-parse', 'HEAD') }

export const source = 'class Shipping {\n  // free from 5000\n  decimal Fee(decimal total, bool member) {\n    var limit = config.Get("FreeLimit", 5000);\n    if (member) return 0;\n    return total >= limit ? 0 : 550;\n  }\n}\n'
export function project(extra = {}, { ignore = true } = {}) {
  const root = sandbox('inv-')
  git(root, 'init', '-q', '-b', 'main')
  put(root, '.gitignore', ignore ? '/.agent/.local/\n' : 'node_modules/\n')
  for (const [path, content] of Object.entries({ 'src/Shipping.cs': source, 'app.config': '<add key="FreeLimit" value="8000" />\n', 'docs/spec.md': 'free from 5000\n', ...extra })) put(root, path, content)
  commit(root, 'first')
  return root
}
export const runWith = ({ script, ...extra }, root, ...args) => new Promise(resolve => execFile(process.execPath, [script ? join(scripts, script) : entry(args), ...args, '--root', root], { cwd: repo, env: { ...env, ...extra }, encoding: 'utf8', windowsHide: true },
  (error, stdout, stderr) => resolve({ code: error ? error.code : 0, out: stdout, err: stderr })))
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

