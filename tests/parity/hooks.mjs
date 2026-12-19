// Replay native payloads through the commands selected by the actual adapters.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const shell = process.argv[2] || 'bash'
const home = sandbox('native-events-')
const cwd = join(home, '案件 A')
const env = { HOME: home, USERPROFILE: home, PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
  TMP: home, TEMP: home, TMPDIR: home, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }
for (const dir of ['.agent', 'specs/screens', 'mocks']) mkdirSync(join(cwd, dir), { recursive: true })
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], { cwd, env })
git('init', '-q', '-b', 'main')
const put = (file, value) => writeFileSync(join(cwd, file), value)
const read = path => JSON.parse(readFileSync(path, 'utf8'))
function trigger(name, host, event, payload = {}, expected = 0) {
  const root = join(repo, 'plugins', name)
  const json = read(join(root, '.' + host + '-plugin/plugin.json'))
  const groups = read(join(root, json.hooks)).hooks[event]
  const match = groups.filter(g => !g.matcher || new RegExp(g.matcher).test(payload.tool_name))
  assert.equal(match.length, 1)
  const command = match[0].hooks[0].command
  const file = command.match(/\/(references\/scripts\/hooks\/\w+\.sh)"/)[1]
  const result = spawnSync(shell, [join(root, file).replaceAll('\\', '/')], { cwd, encoding: 'utf8',
    env: { ...env, [host === 'codex' ? 'PLUGIN_ROOT' : 'CLAUDE_PLUGIN_ROOT']: root },
    timeout: 25000, input: JSON.stringify({ cwd, hook_event_name: event, ...payload }) })
  assert.equal(result.status, expected, result.stderr || String(result.error))
  assert.doesNotMatch(result.stdout + result.stderr, /SAMPLEONLY/)
  return result.stdout.trim()
}
const patch = command => ({ tool_name: 'apply_patch', tool_input: { command }, tool_response: { success: true } })
const start = trigger('credentials-manager', 'codex', 'SessionStart')
assert.match(JSON.parse(start).hookSpecificOutput.additionalContext, /credentials-reader/)
const prompt = trigger('credentials-manager', 'codex', 'UserPromptSubmit', { prompt: 'Bearer ' + 'SAMPLEONLY'.repeat(3) })
assert.equal(JSON.parse(prompt).hookSpecificOutput.hookEventName, 'UserPromptSubmit')
const routing = trigger('extension-toolkit', 'codex', 'PreToolUse',
  patch('*** Begin Patch\n*** Update File: plugins/demo/skills/play/SKILL.md\n+SAMPLEONLY\n*** End Patch'))
assert.match(JSON.parse(routing).hookSpecificOutput.additionalContext, /skill-toolkit/)
const resources = trigger('extension-toolkit', 'codex', 'PreToolUse',
  patch('*** Begin Patch\n*** Update File: plugins/convert-doc/assets/css/template.css\n*** Update File: plugins/meeting-minutes/evals/case-03_command_no_args.md\n*** End Patch'))
for (const skill of ['plugin-toolkit', 'skill-toolkit']) {
  assert.ok(JSON.parse(resources).hookSpecificOutput.additionalContext.includes(skill))
}
const bridge = (host, event, data, code) => trigger('design-bridge', host, event, data, code)
const change = patch('*** Begin Patch\n*** Update File: specs/screens/A.md\n+SAMPLEONLY\n*** Add File: mocks/A.html\n+x\n*** End Patch')
const report = join(cwd, '.agent/.local/plugins/design-bridge/pending.tsv')
bridge('codex', 'PostToolUse', change)
assert.ok(!existsSync(report))
put('.agent/design-bridge.json', '{}')
bridge('codex', 'PostToolUse', change)
assert.ok(!existsSync(report))
put('.gitignore', '/.agent/.local/\n')
bridge('codex', 'PostToolUse', { ...change, tool_response: { success: false } })
assert.ok(!existsSync(report))
bridge('codex', 'PostToolUse', change)
const pending = () => readFileSync(report, 'utf8').trim().split(/\r?\n/).sort()
assert.deepEqual(pending(), ['mock\tmocks/A.html', 'spec\tspecs/screens/A.md'])
bridge('codex', 'PostToolUse', patch([
  '*** Begin Patch', '*** Update File: ./specs/./screens/A.md', '*** Move to: ./specs/screens/C.md',
  '*** Delete File: ./mocks/././A.html', '*** Add File: ./mocks/C.html', '+x',
  '*** Delete File: ./mocks/../mocks/rejected.html', '*** End Patch'
].join('\n')))
assert.deepEqual(pending(), [
  'mock\tmocks/A.html', 'mock\tmocks/A.html', 'mock\tmocks/C.html',
  'spec\tspecs/screens/A.md', 'spec\tspecs/screens/A.md', 'spec\tspecs/screens/C.md'
])
bridge('claude', 'Stop', {}, 2)
bridge('claude', 'PostToolUse', { tool_name: 'Edit', tool_input: { file_path: cwd + '/./mocks/./B.html' } })
const privatePath = 'mocks/sk-' + 'SAMPLEONLY'.repeat(4) + '.html'
const beforePrivate = readFileSync(report,'utf8')
put('.agent/.local/plugins/design-bridge/pending.tsv',beforePrivate+'mock\t'+privatePath+'\nspec\tspecs/案内.md\n')
const notice = JSON.parse(bridge('codex', 'Stop', {}))
assert.equal(notice.decision, 'block')
assert.ok(notice.reason.includes('表示できない名前のファイルが 2 件'))
assert.doesNotMatch(notice.reason,/案内\.md/)
const statusFile = join(repo,'plugins/design-bridge/references/scripts/hooks/pending_status.sh').replaceAll('\\','/')
const list = (host,status=0) => {
  const r = spawnSync(shell,[statusFile,host],{cwd,env,encoding:'utf8',timeout:25000})
  assert.equal(r.status,status,r.stderr)
  assert.doesNotMatch(r.stdout + r.stderr,/SAMPLEONLY|案内\.md|INVALID_ROW/)
  if (status) assert.equal(r.stdout,'')
  return r.stdout
}
const snapshot = readFileSync(report,'utf8')
const summary = list('codex')
assert.ok(summary.includes('名前非表示 2') && summary.includes('mocks/B.html'))
assert.equal(list('claude'),summary)
assert.equal(readFileSync(report,'utf8'),snapshot)
put('.agent/.local/plugins/design-bridge/pending.tsv',snapshot+'INVALID_ROW\n')
list('codex',1)
list('claude',1)
const countPath = join(cwd,'.agent/.local/plugins/design-bridge/block-count')
const beforeCount = readFileSync(countPath,'utf8')
for (const row of ['INVALID_ROW','other\tspecs/A.md','mock\t../unknown','spec\tC:/unsafe']) {
  put('.agent/.local/plugins/design-bridge/pending.tsv', row+'\n')
  for (const host of ['claude','codex']) {
    list(host,1)
    assert.equal(bridge(host,'Stop',{}),'')
    assert.equal(readFileSync(countPath,'utf8'),beforeCount)
  }
}
put('.agent/.local/plugins/design-bridge/pending.tsv',beforePrivate)
for (const text of ['mocks/B.html','specs/screens/A.md','送信許可ではありません']) assert.ok(notice.reason.includes(text))
assert.equal(bridge('codex', 'Stop', {stop_hook_active:true}), '')
assert.ok(pending().includes('mock\tmocks/B.html'))
put('.agent/design-bridge.json', JSON.stringify({ watch: [
  { dir: '././views/./mocks/', ext: 'html' },
  { dir: 'custom-mocks', ext: 'html', kind: 'spec' },
  { dir: 'mocks', ext: 'html' }
] }))
bridge('codex', 'PostToolUse', patch('*** Begin Patch\n*** Update File: ./views/mocks/D.html\n*** Update File: mocks/E.html\n*** End Patch'))
bridge('claude', 'PostToolUse', { tool_name: 'Edit', tool_input: { file_path: cwd + '/custom-mocks/F.html' } })
for (const line of ['mock\tviews/mocks/D.html', 'mock\tmocks/E.html', 'spec\tcustom-mocks/F.html']) {
  assert.ok(pending().includes(line), line)
}
put('.agent/design-bridge.json', '{}')
const inside = '.agent/.local/plugins/design-bridge/dismissed'
mkdirSync(join(cwd, inside))
put(inside + '/keep', 'preserve')
bridge('codex', 'PostToolUse', change)
assert.ok(existsSync(join(cwd, inside, 'keep')))
bridge('codex', 'Stop', { stop_hook_active: true })
assert.ok(!existsSync(join(cwd, '.claude')) && !existsSync(join(home, '.claude')))
const clearFile = join(repo,'plugins/design-bridge/references/scripts/hooks/clear_pending.sh').replaceAll('\\','/')
for (const [old,other] of [['claude','codex'],['codex','claude']]) {
  const dir = join(home,'recreate-'+old)
  mkdirSync(join(dir,'.agent'),{recursive:true})
  writeFileSync(join(dir,'.agent/design-bridge.json'),'{}')
  writeFileSync(join(dir,'.gitignore'),'/.agent/.local/\n')
  execFileSync('git',['init','-q'],{cwd:dir,env})
  const path = join(dir,'.agent/.local/plugins/design-bridge/pending.tsv')
  const clear = (host,args,code=0)=>{
    const r = spawnSync(shell,[clearFile,'--host',host,...args],{cwd:dir,env,encoding:'utf8',timeout:25000})
    assert.equal(r.status,code,r.stderr)
    return r.stdout.trim()
  }
  const edit = host => bridge(host,'PostToolUse',{cwd:dir,...(host==='codex' ?
    patch('*** Begin Patch\n*** Update File: mocks/Same.html\n+sample\n*** End Patch') :
    {tool_name:'Edit',tool_input:{file_path:dir+'/mocks/Same.html'}})})
  edit(old)
  const rows = readFileSync(path,'utf8')
  assert.equal(rows,'mock\tmocks/Same.html\n')
  const prior = clear(old,['--snapshot'])
  assert.equal(prior,clear(other,['--snapshot']))
  clear(other,['--expected',prior,'--all'])
  edit(other)
  assert.equal(readFileSync(path,'utf8'),rows)
  const current = clear(other,['--snapshot'])
  assert.notEqual(prior,current)
  clear(old,['--expected',prior,'--all'],2)
  assert.equal(readFileSync(path,'utf8'),rows)
  clear(other,['--expected',current,'--path','mocks/Same.html'])
  assert.ok(!existsSync(path))
}
console.log('PASS native credential notice, toolkit routing and bidirectional design hooks')
