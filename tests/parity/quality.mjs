import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'
import { readProgress } from '../../plugins/project-harness/references/scripts/progress-anchor.mjs'

const root = join(repo, 'plugins')
const read = (...parts) => readFileSync(join(root, ...parts), 'utf8')
const test = 'deep-test'
const review = 'deep-code-review'
const connector = 'connector'
const harness = 'project-harness'
const modes = read(review, 'skills/code-review/SKILL.md')
for (const mode of ['quick', 'standard']) {
  assert.ok(modes.includes('mode=' + mode) && modes.includes('/deep-code-review:code-review-' + mode))
  assert.ok(read(review, 'skills/code-review/references/flow/mode-selection.md').includes('mode=' + mode))
}
assert.match(modes, /再質問せず/)
assert.match(modes, /相互委譲しない/)
assert.doesNotMatch(modes, /PR レビュー要求は .*委譲する/)
const update = read(harness, 'commands/update.md')
const delegated = read(harness, 'skills/harness-update/references/procedures.md')
const missing = read(harness, 'skills/harness-update/evals/case-21_state_missing_body_exists.md')
for (const text of [missing, update, delegated]) {
  assert.match(text, /自動初期化を停止/)
  assert.match(text, /復元.*全量監査を提案/)
  assert.match(text, /非対話.*(?:中断|処置しない)/)
  assert.doesNotMatch(text, /HEAD での state 初期化を提案/)
}
for (const text of [missing, update]) assert.match(text, /別途承認.*確認済み SHA を記録/)
assert.match(read(review, 'adapters/claude-commands/clear-worktree.md'), /^argument-hint: "<作業 ID>"$/m)
assert.match(read(review, 'skills/code-review/SKILL.md'), /template\/state\/state-template\.yaml/)
assert.match(read(review, 'skills/code-review/references/template/state/state-template.yaml'), /progress\.md/)
console.log('PASS missing baseline case 21, command, delegated recovery and task-bound state template')
for (const [name, count] of [[connector, 9], [test, 15], [review, 10]]) {
  const skills = readdirSync(join(root, name, 'skills'), { withFileTypes: true }).filter(f => f.isDirectory())
  assert.equal(skills.length, count)
  for (const skill of skills) {
    const body = read(name, 'skills', skill.name, 'SKILL.md')
    assert.doesNotMatch(body, /Claude Code 専用|Codex では接続せず|CLAUDE_(SKILL|PLUGIN)|AskUserQuestion/)
    if (!skill.name.startsWith('local-')) assert.match(body, /references\/(service|execution)-context\.md/)
  }
  const context = read(name, 'references', name === connector ? 'service-context.md' : 'execution-context.md')
  const commands = name === review ? 'adapters/claude-commands' : 'commands'
  for (const cmd of readdirSync(join(root, name, commands)).filter(f => f.endsWith('.md'))) {
    const operation = cmd.slice(0, -3)
    if (name !== connector) {
      assert.ok(context.includes(':' + operation + '`'), operation)
      continue
    }
    const text = read(name, commands, cmd)
    const service = text.match(/"connector:([\w-]+)"/)?.[1]
    const hint = text.match(/^argument-hint: (.+)$/m)?.[1]
    assert.ok(context.includes('| `' + operation + '` | `$connector:' + service + '` | `' + hint + '` |'), operation)
    const result = JSON.parse(execFileSync(process.execPath, [
      join(root, name, 'references/scripts/local-preflight.mjs'), operation
    ], { encoding: 'utf8' }))
    assert.equal(result.service, service)
    assert.equal(result.authorized, false)
    assert.equal(result.executed, false)
  }
}
const mcp = read(test, 'references/playwright-mcp.md')
assert.match(mcp, /claude mcp add playwright -s local --/)
assert.match(mcp, /codex mcp add playwright --/)
assert.doesNotMatch(mcp, /codex mcp add .*?-s local/)
assert.match(read(review, 'skills/pr-review/SKILL.md'), /clear-worktree/)
assert.match(read(review, 'references/command-common-behavior.md'), /deep-code-review:pr-review/)
const tree = join(root, review, 'references/scripts/worktree/review-tree.mjs')
const work = join(root, 'project-harness', 'references/scripts/work.mjs')
const reader = 'references/scripts/progress-anchor.mjs'
assert.equal(read('project-harness', reader), read(review, reader))
const short = Buffer.from('対象　main / 基準コミット abcdef0')
const oid = 'abcdef0' + '1'.repeat(33)
for (const value of ['', oid + '\n' + oid.replace(/1$/, '2'), '0'.repeat(40)]) {
  assert.throws(() => readProgress(short, root, 'main', () => value), /ambiguous/)
}
assert.throws(() => readProgress(short, root, 'main', cmd => cmd === 'rev-parse' ? oid : 'tree'), /commit/)
assert.throws(() => readProgress(short, root, 'main', cmd => {
  if (cmd === 'rev-parse') return oid
  if (cmd === 'cat-file') return 'commit'
  throw Error('not ancestor')
}), /not ancestor/)
const store = join(root, connector, 'references/scripts/credentials/store.mjs')
const cleanEnv = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)))
const invoke = (script, args, env = {}, ok = false, input = '') => {
  const isolated = { ...cleanEnv, CONNECTOR_STORE: '', REVIEW_TASK_ID: '', REVIEW_HEAD: '', REVIEW_LIST_SHA: '', ...env }
  const result = spawnSync(process.execPath, [script, ...args], { input, encoding: 'utf8', env: isolated })
  assert.equal(result.status, ok ? 0 : 1, result.stderr)
  assert.doesNotMatch(result.stdout + result.stderr, /test-private-/)
  return result.stdout.trim()
}
invoke(tree, ['list', repo])
invoke(store, ['lookup', '--domain', 'example.invalid'])
console.log('PASS 34 skills, 23 command routes, host-specific MCP, no implicit store or review task')

if (process.argv.includes('--integration')) {
  const dir = sandbox('quality-')
  const env = { HOME: dir, USERPROFILE: dir, XDG_CONFIG_HOME: join(dir, 'config'),
    GIT_CONFIG_GLOBAL: join(dir, 'empty-config'), GIT_CONFIG_NOSYSTEM: '1',
    GIT_ALLOW_PROTOCOL: 'file', GIT_TERMINAL_PROMPT: '0' }
  const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=/dev/null', ...args],
    { cwd: dir, env: { ...cleanEnv, ...env }, encoding: 'utf8' }).trim()
  git('init', '-q', '-b', 'main')
  writeFileSync(join(dir, '.gitignore'), '/.agent/.local/\n')
  git('add', '--', '.gitignore')
  git('-c', 'user.name=fixture', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'fixture')
  git('remote', 'add', 'origin', dir)
  git('branch', 'sample/topic')
  const head = git('rev-parse', 'HEAD')
  const id = '20261214_01_試験'
  const task = join(dir, '.agent/.local/work', id)
  mkdirSync(task, { recursive: true })
  const opts = { ...env, REVIEW_TASK_ID: id, REVIEW_HEAD: head }
  const current = '- 対象ブランチ／基準コミット　main / ' + head + '\n'
  const legacy = '\uFEFF対象　main / 基準コミット ' + head + '\r\n'
  const checkPair = (metadata, ok) => {
    writeFileSync(join(task, 'progress.md'), metadata)
    const result = invoke(work, ['resume', '--root', dir, '--task', id], opts, ok)
    invoke(tree, ['list', dir], opts, ok)
    assert.equal(readFileSync(join(task, 'progress.md'), 'utf8'), metadata)
    if (ok) assert.equal(JSON.parse(result).contents, metadata)
  }
  writeFileSync(join(task, '資料(1).md'), 'sample')
  for (const text of [current, legacy]) {
    checkPair(text + '[成果物](資料(1).md#結果)', true)
    checkPair(text.replace(head, head.slice(0, 7)) + '[成果物](資料%281%29.md)', true)
    checkPair(text + current.replace('main', 'other'), false)
    checkPair(text.replace('main', 'other'), false)
  }
  for (const suffix of [current, '対象　main / 基準コミット 不明', '[資料](missing.md)',
    '[資料](資料(1).md', '[資料](../outside)']) checkPair(current + suffix, false)
  checkPair(legacy.replace(head, head.slice(0, 7)), true)
  invoke(tree, ['list', dir, '--apply'], opts)
  invoke(tree, ['setup', dir, '--all'], opts)
  invoke(tree, ['teardown', dir, '--all'], opts)
  assert.ok(!existsSync(join(task, 'workspace')))
  console.log('PASS standalone task readers agree on current, legacy, short SHA, branch conflicts and links')
  const args = ['setup', dir, 'sample/topic']
  invoke(tree, args, { ...opts, REVIEW_HEAD: '0'.repeat(40) })
  const checkout = invoke(tree, args, opts, true)
  writeFileSync(join(task, 'progress.md'), current)
  assert.equal(invoke(tree, args, opts, true), checkout)
  const list = invoke(tree, ['list', dir], opts, true)
  assert.ok(list.includes('sample/topic\t'))
  const remove = ['teardown', dir, '--all', '--apply']
  invoke(tree, remove, opts)
  opts.REVIEW_LIST_SHA = createHash('sha256').update(list).digest('hex')
  const extra = join(checkout, 'new.txt')
  writeFileSync(extra, 'preserve')
  invoke(tree, remove, opts)
  assert.equal(readFileSync(extra, 'utf8'), 'preserve')
  unlinkSync(extra)
  invoke(tree, remove, opts, true)
  assert.ok(!existsSync(checkout))
  const file = join(task, 'credentials.json')
  opts.CONNECTOR_STORE = file
  const item = { domains: ['example.invalid'], value: 'test-private-one' }
  writeFileSync(file, JSON.stringify({ credentials: { a: item, b: item } }), { mode: 0o600 })
  const lookup = ['lookup', '--domain', 'example.invalid']
  // An empty placeholder is not a repository, but must not hide the real Git boundary above.
  const marker = join(task, '.git')
  mkdirSync(marker)
  assert.equal(invoke(store, [...lookup, '--entry', 'a'], opts, true), 'available')
  writeFileSync(join(marker, 'HEAD'), 'invalid')
  invoke(store, [...lookup, '--entry', 'a'], opts)
  unlinkSync(join(marker, 'HEAD'))
  git('add','-f','--',file)
  invoke(store, [...lookup, '--entry', 'a'], opts)
  invoke(store, [...lookup, '--entry', 'a'], {...opts,GIT_INDEX_FILE:join(dir,'alternate-index')})
  git('restore','--staged','--',file)
  invoke(store, lookup, opts)
  assert.equal(invoke(store, [...lookup, '--entry', 'a'], opts, true), 'available')
  invoke(store, ['lookup', '--domain', 'wrong.invalid', '--entry', 'a'], opts)
  const updated = JSON.stringify({ ...item, value: 'test-private-two' })
  invoke(store, ['save', '--apply', 'new'], opts, false, updated)
  invoke(store, ['save', 'a'], opts, false, updated)
  const original=readFileSync(file)
  const alternate={...opts,GIT_INDEX_FILE:join(dir,'alternate-index')}
  execFileSync('git',['-c','core.hooksPath=/dev/null','add','-f','--',file],{cwd:dir,env:{...cleanEnv,...alternate}})
  assert.equal(git('ls-files','--',file),'')
  invoke(store, [...lookup, '--entry', 'a'], alternate)
  invoke(store, ['save','--apply','a'], alternate, false, updated)
  assert.deepEqual(readFileSync(file),original)
  assert.equal(invoke(store, [...lookup, '--entry', 'a'], {...opts,GIT_INDEX_FILE:join(dir,'.git','index')},true),'available')
  const names=()=>readdirSync(task).sort()
  const before=names()
  writeFileSync(join(dir,'.gitignore'), '!*\ncredentials.json\n')
  invoke(store, ['save', '--apply', 'a'], opts, false, updated)
  assert.deepEqual(readFileSync(file),original)
  assert.deepEqual(names(),before)
  const observeOpen = "import fs from 'node:fs';import {syncBuiltinESMExports} from 'node:module';" +
    "const open=fs.openSync;fs.openSync=(path,...args)=>{if(String(path).startsWith(process.env.CONNECTOR_STORE+'.'))" +
    "console.error('opened temporary');return open(path,...args)};syncBuiltinESMExports();console.error('observer ready')"
  const refused=spawnSync(process.execPath,['--import','data:text/javascript,'+encodeURIComponent(observeOpen),store,'save','--apply','a'],
    {env:{...cleanEnv,...opts},encoding:'utf8',input:updated})
  assert.equal(refused.status,1)
  assert.match(refused.stderr,/observer ready/)
  assert.doesNotMatch(refused.stderr,/opened temporary/)
  writeFileSync(join(dir,'.gitignore'), '/.agent/.local/\n')
  // Simulate a failed temporary write in this one child process, after exclusive creation.
  const hook = "import fs from 'node:fs';import {syncBuiltinESMExports} from 'node:module';" +
    "const write=fs.writeFileSync;fs.writeFileSync=(target,...args)=>{if(typeof target==='number'){" +
    "write(target,'partial');console.error('simulated short write');throw Error('fixture')}return write(target,...args)};syncBuiltinESMExports()"
  const failure=spawnSync(process.execPath,['--import','data:text/javascript,'+encodeURIComponent(hook),store,'save','--apply','a'],
    {env:{...cleanEnv,...opts},encoding:'utf8',input:updated})
  assert.equal(failure.status,1)
  assert.match(failure.stderr,/simulated short write/)
  assert.deepEqual(readFileSync(file),original)
  assert.deepEqual(names(),before)
  invoke(store, ['save', '--apply', 'a'], opts, true, updated)
  assert.equal(JSON.parse(readFileSync(file)).credentials.a.value, 'test-private-two')
  console.log('PASS synthetic PR checkout, dirty/stale removal guards and explicit synthetic store')
}
