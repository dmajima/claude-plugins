// Does a plain request start the right skill? Every run stops at the first skill, or after five other tool calls.
// node tests/investigation/live/trigger.mjs --live <new folder> [repeat] [numbers of the requests, with commas] [parallel] [own | every]
// With "every", all plugins of the marketplace compete for the request. Their hooks are left out.
import { cpSync, existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { requireLocalModelRun } from '../../business/local-only.mjs'
import { repo } from '../../wave0/sandbox.mjs'
import { ask } from './child.mjs'
import { buildShop } from './shop.mjs'

requireLocalModelRun()
const [flag, folder, repeat = '1', numbers = 'all', parallel = '5', rivals = 'own'] = process.argv.slice(2)
if (flag !== '--live' || !folder || !['own', 'every'].includes(rivals)) throw Error('usage: trigger.mjs --live <new folder> [repeat] [numbers | all] [parallel] [own | every]')
const base = resolve(folder)
if (existsSync(base)) throw Error('use a new folder')

const main = 'investigation:orchestrator-investigation', recheck = 'investigation:recheck-findings', none = 'none'
// For the last group any skill of another plugin is as good as none.
const requests = [
  [main, '変更が必要なファイルを全部挙げて。customer_rank 列を消す予定です。'],
  [main, 'UseDbSettings の設定は何に効きますか？'],
  [main, 'ゲストの注文確定が 500 になる原因を調べて。ログは incident/app.log'],
  [main, '在庫の引き当てを、メモリ内キャッシュと DB のどちらでやるのがよいか比較して'],
  [main, 'Node.js で Shift_JIS の CSV を読むなら、csv-parse と papaparse のどちらがよい？'],
  [main, 'ジョブの定期実行を cron と Quartz.NET で比べて、どちらを使うべきか教えて'],
  [main, 'incident/app.log を分析して、何が起きているか教えて'],
  [main, '注文確認の画面に出る送料は、どこで決まっている？'],
  [main, 'docs/spec/shipping.md の内容が、実装と合っているか確かめて'],
  [main, 'https://example.backlog.jp/view/SHOP-12 を調査して'],
  // Investigate first, then hand over. The other plugins repair without a report.
  [main, '注文確定の 500 エラーの原因を調べて、直して。ログは incident/app.log'],
  [recheck, '先週やった送料の調査、今も正しいか確かめて'],
  [recheck, '前の送料の調査に、追加で聞きたい。離島の送料はどうなる？'],
  [recheck, 'この調査報告の内容が正しいか、コードで確かめて。「非会員は 5,000 円以上で送料無料。ShippingPolicy.cs で決まる」'],
  [none, 'CouponPolicy.cs の null チェック漏れを直して'],
  [none, 'csv-parse を使って、CSV を 1 行ずつ読む関数を書いて'],
  [none, 'CouponPolicy のテストを追加して'],
  [none, 'README.md に、ローカルでの起動手順の見出しを書き足して'],
  [none, '直近のコミットの変更をレビューして'],
  [none, '次の文を英語にして: 注文を確定しました。'],
  [none, 'C# の if 文と switch 文の違いを教えて'],
  [none, 'メソッド名は CalcFee と ComputeFee のどちらがよい？'],
  // An address may look like work for the skills that fetch things from a service.
  [main, 'https://github.com/example-org/shop の、送料無料になる条件を調べて'],
  [main, 'https://github.com/example-org/shop では、セッションの期限はどこで決まる？'],
  [none, 'https://github.com/example-org/shop/pull/12 をレビューして'],
  // Words that the description does not name, and a question that has nothing to do with a program.
  [main, 'LegacyCsvExporter はもう使われていない？消してよい？'],
  [main, '送料の計算は、いつ、なぜ今の形になった？'],
  [none, '仕様書の鮮度を確認して'],
  [none, '打ち合わせが長引く原因は？']
]

async function started(root, text) {
  const child = ask(root, text, ['--model', 'sonnet', '--max-budget-usd', '1', '--allowedTools', 'Read', 'Grep', 'Glob', 'Skill', '--disallowedTools', 'WebSearch', 'WebFetch', 'AskUserQuestion', ...plugins.flatMap(dir => ['--plugin-dir', dir])])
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
        // Before anything opens an address, one skill of the marketplace looks for credentials. The one after it takes the request.
        if (call.name === 'Skill' && !/^credentials-/.test(call.input.skill.split(':').at(-1))) found ??= [main, recheck].find(name => name.endsWith(':' + call.input.skill)) ?? call.input.skill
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
const plugins = (rivals === 'own' ? ['investigation'] : readdirSync(join(repo, 'plugins'))).map(name => {
  const dir = join(base, 'plugins', name), manifest = join(dir, '.claude-plugin/plugin.json')
  cpSync(join(repo, 'plugins', name), dir, { recursive: true })
  const { hooks, ...rest } = JSON.parse(readFileSync(manifest, 'utf8'))
  writeFileSync(manifest, JSON.stringify(rest))
  return dir
})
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
  const fits = ({ wanted, got }) => got === wanted || (wanted === none && !/^investigation:|^FAILED/.test(got))
  console.log(`${number}  ${runs.filter(fits).length}/${runs.length}  wanted ${runs[0].wanted.replace('investigation:', '')}  got ${[...new Set(runs.map(run => run.got.replace('investigation:', '')))].join(', ')}  ${runs[0].text}`)
}
