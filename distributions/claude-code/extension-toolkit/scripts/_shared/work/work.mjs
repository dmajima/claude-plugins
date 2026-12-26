// 作業 ID の採番、進捗の読み書き、残ったロックの解除、プラグインごとの設定の保存。依存なし。Node.js 24 以上と Git が要る。
//
//   node work.mjs start   --topic <作業内容> --goal <目的> [--owner <名前>] [--gitignore add|skip] [--apply]
//   node work.mjs resume  --task <作業 ID>
//   node work.mjs update  --task <作業 ID> --sha <SHA-256> --status <状態> --done <完了したこと> --next <次の作業>
//                         [--artifact <相対パス>] [--owner <名前>] [--gitignore add|skip] [--apply]
//   node work.mjs unlock  --target <作業 ID か yyyyMMdd_nn> --confirmed [--apply]
//   node work.mjs settings get --plugin <名前> --file <名前.json> [--scope project|user]
//   node work.mjs settings put --plugin <名前> --file <名前.json> [--scope project|user] [--sha <SHA-256 か none>]
//                         [--owner <名前>] [--gitignore add|skip] [--apply]          （JSON は標準入力から渡す）
//
// どの操作も --root <Git のルート> を取り、省けば、作業ディレクトリのルートを使う。書き込む操作は、--apply が無ければ
// プレビューだけを返す。結果は標準出力の 1 行の JSON で、終了コードは、成功が 0、それ以外が 1。
// 引数・結果の項目・理由コードの一覧は README.md にある。
import { parseArgs } from 'node:util'
import { states } from './progress.mjs'
import { Refusal, check, toJson } from './report.mjs'
import { getSettings, putSettings } from './settings.mjs'
import { resume, start, unlock, update } from './tasks.mjs'

const clock = () => new Date()

// 引数の値の決まり。test に合わない値は USAGE で止める。
const text = { test: value => value !== '', form: '空にしない' }
const line = { test: value => value.trim() && !/[\p{Cc}\p{Zl}\p{Zp}]|\]\(/u.test(value.trim()), form: '改行・制御文字・]( を含まない 1 行にする',
  read: value => value.trim() }
const name = { ...line, test: value => line.test(value) && [...value].length <= 200, form: '200 文字までの 1 行にする' }
const oneOf = (...list) => ({ test: value => list.includes(value), form: `${list.join('・')} のどれかにする` })
const hash = { test: value => /^[a-f0-9]{64}$/.test(value), form: '読んだときの SHA-256（16 進の小文字 64 桁）にする' }
const flag = { type: 'boolean' }
const must = rule => ({ ...rule, must: true })

const place = { plugin: must(text), file: must(text), scope: oneOf('project', 'user') }
const saving = { owner: name, gitignore: oneOf('add', 'skip'), apply: flag }
const operations = {
  start: { run: start, takes: { topic: must(text), goal: must(line), ...saving } },
  resume: { run: resume, takes: { task: must(text) } },
  update: { run: update, takes: { task: must(text), sha: must(hash), status: must(oneOf(...states)), done: must(line),
    next: must(line), artifact: text, ...saving } },
  unlock: { run: unlock, takes: { target: text, plugin: text, file: text, scope: place.scope, confirmed: flag, apply: flag } },
  'settings get': { run: getSettings, takes: place },
  'settings put': { run: putSettings, takes: { ...place, ...saving,
    sha: { test: value => value === 'none' || hash.test(value), form: '読んだときの SHA-256 か none にする' } } }
}

function optionsFor(operation, args) {
  const takes = { root: text, ...operation.takes }
  let values
  try {
    const options = Object.fromEntries(Object.entries(takes).map(([key, { type = 'string' }]) => [key, { type }]))
    values = parseArgs({ args, options }).values
  } catch (error) {
    throw new Refusal('USAGE', `知らない引数か、値の無い引数がある。- で始まる値は --名前=値 と書く（${error.message}）`)
  }
  for (const [key, { type, must: needed, test, form, read = value => value }] of Object.entries(takes)) {
    check(values[key] !== undefined || !needed, 'USAGE', `--${key} が要る`)
    if (type || values[key] === undefined) continue
    check(test(values[key]), 'USAGE', `--${key} は、${form}`)
    values[key] = read(values[key])
  }
  return values
}

async function main(args) {
  check(Number(process.versions.node.split('.')[0]) >= 24, 'NODE_TOO_OLD', process.version)
  const words = args[0] === 'settings' ? 2 : 1
  const key = args.slice(0, words).join(' ')
  check(Object.hasOwn(operations, key), 'USAGE', `操作は ${Object.keys(operations).join('・')} のどれかにする`)
  const options = optionsFor(operations[key], args.slice(words))
  if (key === 'unlock') {
    const settings = [options.plugin, options.file].filter(value => value !== undefined).length
    check(options.target === undefined ? settings === 2 : !settings && options.scope === undefined, 'USAGE',
      '--target か、--plugin と --file の組の、どちらかで指定する')
  }
  return operations[key].run(options, clock)
}

let output
try {
  output = toJson({ ok: true, ...await main(process.argv.slice(2)) })
} catch (error) {
  const known = error instanceof Refusal ? error : new Refusal(error.syscall ? 'IO_FAILED' : 'INTERNAL', error.message)
  output = toJson({ ok: false, reason: known.reason, message: known.message, ...known.facts })
  process.exitCode = 1
}
process.stdout.write(output + '\n')
