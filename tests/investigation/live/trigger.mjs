// Does a plain request start the right skill? Every run stops at the first skill, or after five other tool calls.
// node tests/investigation/live/trigger.mjs --live <new folder> [repeat] [numbers of the requests, with commas] [parallel]
import { cpSync, existsSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { requireLocalModelRun } from '../../business/local-only.mjs'
import { repo } from '../../wave0/sandbox.mjs'
import { ask } from './child.mjs'
import { buildShop } from './shop.mjs'

requireLocalModelRun()
const [flag, folder, repeat = '1', numbers = 'all', parallel = '5'] = process.argv.slice(2)
if (flag !== '--live' || !folder) throw Error('usage: trigger.mjs --live <new folder> [repeat] [numbers | all] [parallel]')
const base = resolve(folder), plugin = join(base, 'plugin')
if (existsSync(base)) throw Error('use a new folder')

const main = 'orchestrator-investigation', recheck = 'recheck-findings', none = 'none'
const requests = [
  [main, '変更が必要なファイルを全部挙げて。customer_rank 列を消す予定です。'],
  [main, 'UseDbSettings の設定は何に効きますか？'],
  [main, 'ゲストの注文確定が 500 になる原因を調べて。ログは incident/app.log'],
  [main, '在庫の引き当てを、メモリ内キャッシュと DB のどちらでやるのがよいか比較して'],
  [main, 'Node.js で Shift_JIS の CSV を読むなら、csv-parse と papaparse のどちらがよい？'],
  [main, 'ジョブの定期実行を cron と Quartz.NET で比べて、どちらを使うべきか教えて'],
  [recheck, '先週やった送料の調査、今も正しいか確かめて'],
  [none, 'CouponPolicy.cs の null チェック漏れを直して'],
  [none, 'csv-parse を使って、CSV を 1 行ずつ読む関数を書いて'],
  [none, 'CouponPolicy のテストを追加して'],
  [none, 'README.md に、ローカルでの起動手順の見出しを書き足して'],
  [none, '直近のコミットの変更をレビューして'],
  [none, '次の文を英語にして: 注文を確定しました。']
]

async function started(root, text) {
  const child = ask(root, text, ['--model', 'sonnet', '--max-budget-usd', '1', '--allowedTools', 'Read', 'Grep', 'Glob', 'Skill', '--disallowedTools', 'WebSearch', 'WebFetch', 'AskUserQuestion', '--plugin-dir', plugin])
  const calls = new Set()
  let rest = '', found, answered = false, problem = ''
  child.stderr.on('data', data => { problem += data })
  child.stdout.on('data', data => {
    const lines = (rest + data).split('\n')
    rest = lines.pop()
    for (const line of lines) {
      let row
      try { row = JSON.parse(line) } catch { continue }
      for (const call of row.type === 'assistant' ? row.message.content.filter(part => part.type === 'tool_use') : []) {
        calls.add(call.id)
        if (call.name === 'Skill') found ??= call.input.skill.replace(/^investigation:/, '')
      }
      if (row.type === 'result') { answered = !row.is_error; if (row.is_error) problem += row.result ?? row.subtype }
    }
    if (found || calls.size >= 5) child.kill()
  })
  await new Promise(done => { child.on('error', error => { problem += error.message; done() }); child.on('close', done) })
  // A run that broke off says nothing about the description.
  return found ?? (answered || calls.size >= 5 ? none : 'FAILED ' + problem.trim().slice(0, 160))
}

const chosen = numbers === 'all' ? requests.map((_, number) => number) : numbers.split(',').map(Number)
cpSync(join(repo, 'plugins/investigation'), plugin, { recursive: true })
const queue = Array.from({ length: Number(repeat) }, (_, turn) => chosen.map(number => ({ number, turn }))).flat(), results = []
await Promise.all(Array.from({ length: Number(parallel) }, async () => {
  for (let run = queue.shift(); run; run = queue.shift()) {
    const root = join(base, `shop-${run.number}-${run.turn}`), [wanted, text] = requests[run.number]
    buildShop(root)
    results.push({ ...run, wanted, text, got: await started(root, text) })
  }
}))
for (const number of chosen) {
  const runs = results.filter(result => result.number === number)
  console.log(`${number}  ${runs.filter(run => run.got === run.wanted).length}/${runs.length}  wanted ${runs[0].wanted}  got ${[...new Set(runs.map(run => run.got))].join(', ')}  ${runs[0].text}`)
}
