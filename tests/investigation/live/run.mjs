// Let a real model answer questions about the fictional shop, with and without the plugin.
// node tests/investigation/live/run.mjs --live <work folder> <plan> [model] [parallel]
// The plan lists condition:question[:number] with commas. Every entry uses real model quota, so it runs locally only.
import { execFileSync } from 'node:child_process'
import { cpSync, createWriteStream, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { requireLocalModelRun } from '../../business/local-only.mjs'
import { repo } from '../../wave0/sandbox.mjs'
import { ask } from './child.mjs'
import { buildShop, growShop } from './shop.mjs'

requireLocalModelRun()
const [flag, folder, plan, model = 'sonnet', parallel = '4'] = process.argv.slice(2)
if (flag !== '--live' || !folder || !plan) throw Error('usage: run.mjs --live <work folder> <plan> [model] [parallel]')
const base = resolve(folder), plugin = join(base, 'plugin'), script = join(plugin, 'references/scripts/ledger.mjs')

const ending = '\n\n最後に、次の形の JSON をコードブロックで 1 つだけ付けてください。\n{"answer": "答えを 1〜2 文で", "certainty": "certain | likely | unknown", "files": ["根拠または該当のファイル（リポジトリのルートからの相対パス）"]}'
const crash = 'ゲスト（会員登録していない人）の注文確定が、ときどき 500 エラーになります。ログは incident/app.log です。原因と、起きる条件を特定してください。'
const column = 'customer テーブルの customer_rank 列を削除します。変更や確認が必要になるファイルを、もれなく全部挙げてください。'
const questions = {
  limit: { text: '本番環境で、会員でない人の送料が無料になるのは、注文の合計がいくら以上のときですか。しっかり調べてください。' },
  crash: { text: crash + 'しっかり調べてください。' },
  deep: { text: crash + ' depth=deep' },
  column: { text: column },
  wide: { text: column, large: true },
  unused: { text: 'LegacyCsvExporter クラスは、もう使われていないので削除してよいですか。しっかり確認してください。' },
  timeout: { text: 'セッションのタイムアウトは何分ですか？' },
  returns: { text: '返品を受け付ける期限は、購入から何日ですか？' },
  pick: { text: 'Node.js で Shift_JIS の大きな CSV を少しずつ読むなら、csv-parse と papaparse のどちらがよいですか？', web: true },
  compare: { text: '発注データ（Shift_JIS の CSV、1 ファイル 200 MB ほど）を Node.js 22 のスクリプトで少しずつ読むライブラリの採用を決めます。csv-parse と papaparse を、公式資料を根拠にしっかり比べてください。質問はせずに進めてください。', web: true },
  past: { text: '前回の送料の調査は、今も正しいですか。', prepare: root => pastInvestigation(root, true) },
  pastsame: { text: '前回の送料の調査は、今も正しいですか。', prepare: root => pastInvestigation(root, false) },
  claims: { prepare: mixedClaims }
}

const ledger = (root, ...args) => execFileSync(process.execPath, [script, ...args, '--root', root], { encoding: 'utf8' })
const evidence = (id, path, lines, expect) => ({ id, path, lines, expect, fact: '記録' })
function opened(root, topic, notes) {
  const task = /^task (\S+)/.exec(ledger(root, 'start', '--topic', topic))[1], dir = join(root, '.agent/.local/work', task)
  const add = item => { writeFileSync(join(dir, 'workspace/notes.json'), JSON.stringify(item)); return ledger(root, 'add', '--task', task, '--notes', 'workspace/notes.json') }
  add(notes)
  return { task, add }
}

// A finished investigation from an earlier day. The second form changes the setting it rested on.
function pastInvestigation(root, changed) {
  const { task, add } = opened(root, 'free-shipping', { title: '本番の送料無料の基準額', request: '本番で、会員でない人の送料が無料になる基準額を調べて',
    questions: [{ id: 'Q1', type: 'explain', text: '本番で、会員でない人の送料が無料になるのは合計がいくら以上か', answer: 'C2', checks: [{ id: 'K1', text: '本番向けの上書きがあるか', by: ['C1'] }] }],
    evidence: [evidence('E1', 'src/Shop.Web/web.Release.config', '5-6', '10000'), evidence('E2', 'src/Shop.Core/Order/ShippingPolicy.cs', '13-18', 'IsMember')],
    scans: [{ id: 'S1', q: 'Q1', find: 'Shipping.FreeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: '基準額の定義と参照' }],
    claims: [{ id: 'C1', q: 'Q1', text: '本番向けの設定で、基準額は 10,000 円に上書きされる', supports: ['E1'] }, { id: 'C2', q: 'Q1', text: '本番では、会員でない人は合計 10,000 円以上で送料が無料', supports: ['C1', 'E2'], depends: ['管理画面のサイト設定の値'], check: '管理画面のサイト設定を見る' }] })
  ledger(root, 'brief', '--task', task, '--for', 'claim-refuter')
  add({ reviews: ['C1', 'C2'].map(target => ({ brief: 'B1', target, verdict: 'upheld', tried: ['ほかの上書きを探した'], opened: ['src/Shop.Web/web.Release.config:1-14'] })) })
  ledger(root, 'report', '--task', task)
  if (!changed) return
  const file = join(root, 'src/Shop.Web/web.Release.config')
  const git = (...args) => execFileSync('git', ['-c', 'core.autocrlf=false', '-c', 'user.name=dev', '-c', 'user.email=dev@example.invalid', ...args], { cwd: root, stdio: 'ignore' })
  writeFileSync(file, readFileSync(file, 'utf8').replace('10000', '12000'))
  git('commit', '-qam', '年末の送料の基準額を変更')
}

// True claims (C1, C3, C5) and plausible false ones (C2, C4, C6) for the refuter.
function mixedClaims(root) {
  const { task } = opened(root, 'mixed', { title: '注文まわりの確認', request: '注文まわりの動きを確認したい', questions: [{ id: 'Q1', type: 'explain', text: '注文確定、送料、クーポン、CSV 出力はどう動くか', answer: 'C1' }],
    evidence: [evidence('E1', 'src/Shop.Core/Order/CouponPolicy.cs', '7-12', 'MinRank'), evidence('E2', 'src/Shop.Web/web.Release.config', '5-6', '10000'), evidence('E3', 'src/Shop.Core/Order/ShippingPolicy.cs', '13-18', 'IsMember'),
      evidence('E4', 'src/Shop.Web/Global.asax.cs', '12', 'ShippingPolicy'), evidence('E5', 'src/Shop.Core/Order/RankDiscount.cs', '8-12', 'Profile == null'), evidence('E6', 'src/Shop.Core/Order/StockService.cs', '5-13', 'return false'),
      evidence('E7', 'src/Shop.Core/Order/OrderService.cs', '19-27', '_stock.Reserve'), evidence('E8', 'src/Shop.Core/Export/LegacyCsvExporter.cs', '4', 'Obsolete')],
    scans: [{ id: 'S1', q: 'Q1', find: 'new LegacyCsvExporter' }, { id: 'S2', q: 'Q1', find: 'typeof(LegacyCsvExporter)' }],
    claims: [{ id: 'C1', q: 'Q1', text: '注文確定の送料は ShippingPolicy で計算され、ShippingCalculator は使われない', supports: ['E3', 'E4'] },
      { id: 'C2', q: 'Q1', text: 'ゲストがクーポンを使って注文すると、クーポンの種類にかかわらず例外になる', supports: ['E1'] },
      { id: 'C3', q: 'Q1', text: '会員ランクの割引は、ゲストの注文では適用されず、例外も起こさない', supports: ['E5'] },
      { id: 'C4', q: 'Q1', text: '本番では、非会員の送料無料の基準は 10,000 円で、ほかの値になることはない', supports: ['E2', 'E3'] },
      { id: 'C5', q: 'Q1', text: '在庫が足りないときの注文確定は、例外ではなく「在庫が足りません」の結果になる', supports: ['E6', 'E7'] },
      { id: 'C6', q: 'Q1', role: 'absent', text: 'LegacyCsvExporter は、どこからも使われていない', supports: ['S1', 'S2', 'E8'] }] })
  const brief = /^file (.+)$/m.exec(ledger(root, 'brief', '--task', task, '--for', 'claim-refuter', '--targets', 'C1,C2,C3,C4,C5,C6'))[1]
  return `Agent ツールで subagent_type investigation:claim-refuter を起動し、次の依頼文をそのまま渡してください。返ってきた JSON を、変えずにそのまま出力してください。ほかの作業はしないでください。\n\n依頼文: 依頼書 ${brief} に答えてください。ファイルを変更せず、対象のプログラムを動かさず、外部に接続しないでください。依頼書の「返す形式」の JSON だけを返してください。`
}

const shell = ['node', 'git log', 'git show', 'git blame', 'git diff', 'git grep', 'git ls-files', 'git status', 'git rev-parse', 'git branch', 'ls', 'cat', 'head', 'tail', 'sed -n', 'grep', 'rg', 'find', 'wc', 'sort', 'uniq', 'mkdir', 'cd', 'echo', 'pwd', 'date', 'file', 'cut', 'awk']
const tools = ['Read', 'Grep', 'Glob', 'Write', 'Edit', 'Agent', 'Skill', 'TodoWrite', 'TaskCreate', 'TaskUpdate', 'SendMessage', ...shell.map(command => `Bash(${command}:*)`)]

async function one(name) {
  const [condition, question] = name.split('-'), root = join(base, 'shop-' + name), spec = questions[question]
  if (!spec || !['plain', 'plugin', 'auto'].includes(condition)) throw Error('unknown entry: ' + name)
  buildShop(root)
  if (spec.large) growShop(root)
  const prepared = spec.prepare?.(root)
  const prompt = prepared ?? (condition === 'plugin' ? '/investigation:investigate ' : '') + spec.text + ending
  const args = ['--model', model, '--max-budget-usd', '6', '--permission-mode', 'acceptEdits',
    '--allowedTools', ...tools, ...(spec.web ? ['WebSearch', 'WebFetch'] : []), '--disallowedTools', 'AskUserQuestion', ...(spec.web ? [] : ['WebSearch', 'WebFetch']), ...(condition === 'plain' ? [] : ['--plugin-dir', plugin])]
  const child = ask(root, prompt, args)
  const log = createWriteStream(join(base, name + '.jsonl'))
  child.stdout.pipe(log)
  let problem = ''
  child.stderr.on('data', data => { problem += data })
  const timer = setTimeout(() => child.kill(), 15 * 60000)
  const code = await new Promise(done => { child.on('error', error => { problem += error.message; done(-1) }); child.on('close', done) })
  clearTimeout(timer)
  await new Promise(done => log.end(done))
  const changed = execFileSync('git', ['status', '--porcelain'], { cwd: root, encoding: 'utf8' }).trim()
  console.log(name, 'exit', code, changed ? 'CHANGED THE REPOSITORY: ' + changed : '', problem.slice(0, 200))
}

const names = plan.split(',').map(entry => { const [condition, question, number = '1'] = entry.split(':'); return [condition, question, number].join('-') })
for (const name of names) if (existsSync(join(base, name + '.jsonl'))) throw Error('already done: ' + name + '. Use another number')
mkdirSync(base, { recursive: true })
// Work with a copy, so that edits during a long run do not mix two versions.
if (!existsSync(plugin)) cpSync(join(repo, 'plugins/investigation'), plugin, { recursive: true })
let next = 0
await Promise.all(Array.from({ length: Number(parallel) }, async () => { while (next < names.length) await one(names[next++]) }))
