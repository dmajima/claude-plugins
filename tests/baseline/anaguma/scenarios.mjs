// 旧構成の anaguma の基準に使う、合成の検体と入力。診断の記録（制御面）は、差し替えたホームの下に置く。
// Python の段が要る場面では、環境変数 V100_PLUGIN_PYTHON の python を、診断で使う python として記録する。無ければ、その場面は採れない。
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, utimesSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'

export const session = '5b82308b-4773-4dea-9424-e47e5e450d22'
export const other = '9c2a1f00-0000-4000-8000-000000000001'
export const run = 'r20261123T010203Z-1a2b3c4d'
export const nonce = '0123456789abcdef0123456789abcdef'
const otherRun = 'r20261123T010204Z-5e6f7a8b'

const windows = process.platform === 'win32'
const slash = path => windows ? path.replaceAll('\\', '/') : path
const sha256 = data => createHash('sha256').update(data).digest('hex')
const seconds = () => Math.floor(Date.now() / 1000)
const iso = epoch => new Date(epoch * 1000).toISOString()

// 同梱の命令の入口。旧構成と新構成で、置き場が違う。
export const entryOf = plugin => slash(['scripts/entry/bb.sh', 'references/scripts/entry/bb.sh'].map(path => join(plugin, path)).find(existsSync))

// 記録を書く部品。書式は bb.sh・guard.py・フックが書くものと同じ（1 行、鍵は辞書順、空白なし）。
export function recordsOf({ home, plugin }) {
  const base = join(home, '.claude/.local/plugins/anaguma')
  const put = (path, text) => { const file = join(base, path); mkdirSync(dirname(file), { recursive: true }); writeFileSync(file, text); return file }
  const line = (path, value) => put(path, JSON.stringify(value) + '\n')
  const work = slash(join(base, 'work', run))
  const python = () => {
    const file = put(`work/${run}/pyvenv.cfg`, 'home = sample\n')
    return { cfg: slash(file), digest: sha256(readFileSync(file)), python: slash(process.env.V100_PLUGIN_PYTHON ?? join(base, 'python-missing')) }
  }
  return {
    base, work, put,
    window(sid = session, { left = 1000, target = null } = {}) {
      const { cfg, digest, python: path } = python(), now = seconds()
      for (const name of ['inbox', 'workspace']) mkdirSync(join(base, 'work', run, name), { recursive: true })
      return line(`control/${sid}/window.json`, {
        attended: { reason: null, value: 'interactive' }, capability: { agent_context: 'main', canary_at: iso(now), deny_effective: true, permission_mode: 'default' },
        created_epoch: Math.min(now, now + left) - 10, data_root: null, entry: entryOf(plugin), expires_epoch: now + left, mode: 'retest', plugin_version: '0.1.0',
        python: path, pyvenv_cfg: cfg, pyvenv_cfg_sha256: digest, run_id: run, schema: 'bb.window/1', session_id: sid, target_realpath: target,
        work: { inbox: `${work}/inbox`, root: work, workspace: `${work}/workspace` }
      })
    },
    seal(sid = session, { place = `control/${sid}/seal.json`, from, age = 0 } = {}) {
      const at = seconds() - age
      const file = line(place, { ...(from && { carried_from: from }), created_at: iso(at), run_id: run, schema: 'bb.seal/1', session_id: sid })
      utimesSync(file, at, at)
      return file
    },
    pending({ left = 1000 } = {}) {
      const { cfg, digest, python: path } = python(), now = seconds()
      line(`work/${run}/venv.json`, { pyvenv_cfg: cfg, pyvenv_cfg_sha256: digest, python: path, run_id: run, schema: 'bb.venv/1' })
      return line(`pending/${sha256(nonce)}.json`, { entry: entryOf(plugin), expires_at: iso(now + left), issued_at: iso(now - 10), nonce_sha256: sha256(nonce), run_id: run, schema: 'bb.pending/1' })
    },
    ended(sid, { age = 0, folder = '?', project = '?' } = {}) {
      return line(`clear-handoff/ended/${sid}.json`, { cwd_key: folder, epoch: seconds() - age, project_key: project, run_id: run, schema: 'bb.clear-ended/1', session_id: sid })
    }
  }
}

// 名前が検体の置き場から決まる記録（プラグインの場所の SHA-256）は、状態の一覧から外す。
export const state = path => !path.includes('/canary-seen/')

export const repositories = { plain({ git, put }) { git('init', '-q', '-b', 'main'); put('README.md', '本文\n'); git('add', '.'); git('commit', '-qm', '初版') } }

// 旧構成の登録は "$BASH" で bash を起こす。Windows の Claude Code は Git Bash から起こすので、$BASH はその bash の綴りになる。
// Linux の Claude Code は /bin/sh から起こすので、dash では $BASH が空で、登録の行が動かない（README）。動いたときの判定を採るために、
// 採取の道具では、bash の綴りを環境で渡す。
const env = { CLAUDE_CODE_ENTRYPOINT: 'cli', ...(!windows && { BASH: '/bin/bash' }) }
let entry = '', work = ''
const command = rest => `bash "${entry}" ${rest}`
// 1 つの場面。記録は prepare で置き、入力は道具・理由・始まり方から作る。
const scene = (id, prepare, fields, more = {}) => ({
  id, host: 'claude', repository: 'plain', ...more, env: { ...env, ...more.env },
  prepare(places) {
    entry = entryOf(places.plugin)
    const records = recordsOf(places)
    work = records.work
    prepare(records, places)
  },
  input: cwd => ({ session_id: session, transcript_path: join(cwd, '..', 'projects', 'sample', `${session}.jsonl`), cwd, permission_mode: 'default', ...(typeof fields === 'function' ? fields(cwd) : fields) })
})
const call = (name, input, more = {}) => cwd => ({ hook_event_name: 'PreToolUse', tool_name: name, tool_input: typeof input === 'function' ? input(cwd) : input, tool_use_id: 'toolu_sample', ...more })
const bash = (text, more) => call('Bash', () => ({ command: typeof text === 'function' ? text() : text, description: '確認' }), more)
const end = (reason, more) => ({ hook_event_name: 'SessionEnd', reason, ...more })
const start = (source, more) => ({ hook_event_name: 'SessionStart', source, ...more })
const nothing = () => {}
const agent = { agent_id: 'a329dd7b878100ed6', agent_type: 'anaguma:static-reviewer' }
const question = { questions: [{ question: '診断の範囲を確かめます', header: '範囲', options: [{ label: 'はい', description: '進める' }, { label: 'いいえ', description: '止める' }], multiSelect: false }] }
const long = '長'.repeat(1500)

const own = records => records.window()
const sealed = records => records.seal()
const pending = records => records.pending()

export const events = [
  // 記録が無い
  scene('none-pre', nothing, bash('git status')), scene('none-post', nothing, { hook_event_name: 'PostToolUse', tool_name: 'AskUserQuestion', tool_input: question, tool_response: {} }),
  scene('none-end', nothing, end('other')), scene('none-start', nothing, start('startup')),
  // 自分の診断区間の中
  scene('window-read', own, call('Read', () => ({ file_path: `${work}/inbox/a.json` }))), scene('window-read-long', own, call('Read', () => ({ file_path: `${work}/inbox/a.json`, note: long }))),
  scene('window-read-network', own, call('Read', { file_path: '//server/share/a' })), scene('window-read-agent', own, call('Read', cwd => ({ file_path: join(cwd, 'README.md') }), agent)),
  scene('window-command', own, bash(() => command(`preflight run --run ${run}`))), scene('window-command-other-run', own, bash(() => command(`preflight run --run ${otherRun}`))),
  scene('window-bash', own, bash('git status')), scene('window-powershell', own, call('PowerShell', { command: 'Get-Date' })), scene('window-web', own, call('WebFetch', { url: 'https://example.com', prompt: 'x' })),
  scene('window-edit', own, call('Edit', cwd => ({ file_path: join(cwd, 'README.md'), old_string: 'a', new_string: 'b' }))), scene('window-mcp', own, call('mcp__server__read', {})),
  scene('window-write-inbox', own, call('Write', () => ({ file_path: `${work}/inbox/a.json`, content: '{}' }))), scene('window-write-project', own, call('Write', cwd => ({ file_path: join(cwd, 'a.json'), content: '{}' }))),
  scene('window-agent', own, call('Agent', { description: 'd', prompt: 'p', subagent_type: 'anaguma:static-reviewer' })), scene('window-agent-other', own, call('Agent', { description: 'd', prompt: 'p', subagent_type: 'general-purpose' })),
  scene('window-skill', own, call('Skill', { skill: 'anaguma:audit-static' })), scene('window-skill-other', own, call('Skill', { skill: 'other:skill' })),
  scene('window-progress-desktop', own, call('mcp__ccd_turn__update_plan', {}), { env: { CLAUDE_CODE_ENTRYPOINT: 'claude-desktop' } }), scene('window-progress-cli', own, call('mcp__ccd_turn__update_plan', {})),
  scene('window-close', own, bash(() => command(`window close --run ${run}`))), scene('window-close-other-run', own, bash(() => command(`window close --run ${otherRun}`))),
  scene('window-expired', records => records.window(session, { left: -10 }), bash('git status')),
  scene('window-expired-sealed', records => { records.window(session, { left: -10 }); records.seal() }, bash('git status')),
  // 質問と、その回答の記録
  scene('window-ask', own, call('AskUserQuestion', question), { home: 'ask' }), scene('window-ask-answered', own, call('AskUserQuestion', { ...question, answers: {} })),
  scene('window-answer', nothing, { hook_event_name: 'PostToolUse', tool_name: 'AskUserQuestion', tool_input: question, tool_response: { answers: { [question.questions[0].question]: 'はい' } }, tool_use_id: 'toolu_sample' }, { home: 'ask' }),
  scene('window-answer-unasked', own, { hook_event_name: 'PostToolUse', tool_name: 'AskUserQuestion', tool_input: question, tool_response: { answers: { [question.questions[0].question]: 'はい' } }, tool_use_id: 'toolu_other' }),
  // 自分の封印
  scene('sealed-read', sealed, call('Read', cwd => ({ file_path: join(cwd, 'README.md') }))), scene('sealed-read-long', sealed, call('Read', cwd => ({ file_path: join(cwd, 'README.md'), note: long }))),
  scene('sealed-read-agent', sealed, call('Read', cwd => ({ file_path: join(cwd, 'README.md') }), agent)), scene('sealed-ask', sealed, call('AskUserQuestion', question)),
  scene('sealed-bash', sealed, bash('git status')), scene('sealed-write', sealed, call('Write', cwd => ({ file_path: join(cwd, 'a.txt'), content: 'x' }))),
  scene('sealed-end', sealed, bash(() => command(`session end --run ${run}`))), scene('sealed-end-other-run', sealed, bash(() => command(`session end --run ${otherRun}`))),
  scene('sealed-broken', records => records.put(`control/${session}/seal.json`, '{'), bash('git status')),
  // ほかのセッションの記録だけ
  scene('other-window', records => records.window(other), bash('git status')), scene('other-seal', records => records.seal(other), bash('git status')),
  scene('other-window-expired', records => records.window(other, { left: -10 }), bash('git status')), scene('other-pending-expired', records => records.pending({ left: -10 }), bash('git status')),
  // セッションを決められない入力と、壊れた印
  scene('unknown-session', records => records.seal(other), bash('git status', { session_id: undefined })), scene('unknown-session-post', records => records.window(other), { session_id: undefined, hook_event_name: 'PostToolUse', tool_name: 'AskUserQuestion', tool_input: question, tool_response: {} }),
  scene('broken-window', records => records.put(`control/${session}/window.json`, '{'), bash('git status')),
  scene('broken-window-sealed', records => { records.put(`control/${session}/window.json`, '{'); records.seal() }, bash('git status')),
  // 診断を始める前の自己確認
  scene('canary-fire', pending, bash(() => command(`canary fire --run ${run} --nonce ${nonce}`))), scene('canary-other-run', pending, bash(() => command(`canary fire --run ${otherRun} --nonce ${nonce}`))),
  scene('canary-none', pending, bash('git status')),
  // /clear の持ち越し。前のセッションの終わり、新しいセッションの始まり、その後の呼び出しを、同じホームで続ける
  scene('clear-end', sealed, end('clear'), { home: 'clear' }), scene('clear-agent', nothing, bash('git status', { session_id: other, ...agent }), { home: 'clear' }),
  scene('clear-main', nothing, bash('git status', { session_id: other }), { home: 'clear' }), scene('clear-start', nothing, start('clear', { session_id: other }), { home: 'clear' }),
  scene('clear-sealed', nothing, bash('git status', { session_id: other }), { home: 'clear' }), scene('clear-successor-end', nothing, end('other', { session_id: other }), { home: 'clear' }),
  scene('clear-old', records => records.ended(other, { age: 200 }), bash('git status', agent)),
  // 終わりでの封印の移し、再開での掛け直し
  scene('end-seal', sealed, end('prompt_input_exit'), { home: 'resume' }), scene('resume-seal', nothing, start('resume'), { home: 'resume' }), scene('resume-bash', nothing, bash('git status'), { home: 'resume' }),
  scene('resume-end', nothing, end('other'), { home: 'resume' }), scene('startup-seal', nothing, start('startup'), { home: 'resume' }),
  scene('resume-blocked', records => { records.seal(session, { place: `sealed-ended/${session}.json` }); records.put('control', 'x') }, start('resume')),
  // 残った封印の知らせ
  scene('start-leftover', records => records.seal(other, { age: 40000 }), start('startup')), scene('start-leftover-recent', records => records.seal(other), start('startup'))
]
