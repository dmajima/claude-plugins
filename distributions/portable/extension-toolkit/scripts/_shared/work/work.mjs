// 作業 ID の採番、進捗の読み書き、残ったロックの解除、プラグインごとの設定の保存。依存なし。Node.js 24 以上と Git が要る。
//
//   node work.mjs start   --topic <作業内容> --goal <目的> [--gitignore add|skip] [--owner <所有者> --apply]
//   node work.mjs list
//   node work.mjs resume  --task <作業 ID>
//   node work.mjs update  --task <作業 ID> --sha <SHA-256> --status <状態> --done <完了したこと> --next <次の作業>
//                         [--decision <決めたこと>] [--artifact <相対パス>] [--gitignore add|skip] [--owner <所有者> --apply]
//   node work.mjs unlock  --target <作業 ID か yyyyMMdd_nn> --confirmed [--apply]
//   node work.mjs folder  [--apply]
//   node work.mjs settings get --plugin <名前> --file <名前.json> [--scope project|user] [--schema <ファイル>]
//   node work.mjs settings put --plugin <名前> --file <名前.json> [--scope project|user] [--schema <ファイル>]
//                         --input <ファイル> [--sha <SHA-256 か none>] [--gitignore add|skip] [--owner <所有者> --apply]
//
// どの操作も --root <Git のルート> を取り、省けば、作業ディレクトリのルートを使う。書き込む操作は、--apply が無ければ
// プレビューだけを返す。結果は標準出力の 1 行の JSON で、終了コードは、成功が 0、それ以外が 1。
// 引数・結果の項目・理由コードの一覧は README.md にある。
import { parseArgs } from 'node:util'
import { states } from './progress.mjs'
import { Refusal, check, toJson } from './report.mjs'
import { getSettings, putSettings } from './settings.mjs'
import { folder, list, resume, start, unlock, update } from './tasks.mjs'

const clock = () => new Date()

// 引数の値の決まり。test に合わない値は USAGE で止める。説明に、値そのものは出さない。
const text = { test: value => value !== '', form: '空にしない' }
const upTo = limit => ({ test: value => value.trim() && [...value.trim()].length <= limit && !/[\p{Cc}\p{Zl}\p{Zp}]|\]\(/u.test(value.trim()),
  form: `改行・制御文字・]( を含まない、${limit.toLocaleString('en')} 文字までの 1 行にする`, read: value => value.trim() })
const line = upTo(1000)
const oneOf = (...list) => ({ test: value => list.includes(value), form: `${list.join('・')} のどれかにする` })
const hash = { test: value => /^[a-f0-9]{64}$/.test(value), form: '読んだときの SHA-256（16 進の小文字 64 桁）にする' }
const flag = { type: 'boolean' }
const must = rule => ({ ...rule, must: true })

const place = { plugin: must(text), file: must(text), scope: oneOf('project', 'user'), schema: text }
const saving = { owner: upTo(200), gitignore: oneOf('add', 'skip'), apply: flag }
const operations = {
  start: { run: start, takes: { topic: must(text), goal: must(line), ...saving } },
  list: { run: list, takes: {} },
  resume: { run: resume, takes: { task: must(text) } },
  update: { run: update, takes: { task: must(text), sha: must(hash), status: must(oneOf(...states)), done: must(line),
    next: must(line), decision: line, artifact: text, ...saving } },
  unlock: { run: unlock, takes: { target: text, plugin: text, file: text, scope: place.scope, confirmed: flag, apply: flag } },
  folder: { run: folder, takes: { apply: flag } },
  'settings get': { run: getSettings, takes: place },
  'settings put': { run: putSettings, takes: { ...place, ...saving, input: text,
    sha: { test: value => value === 'none' || hash.test(value), form: '読んだときの SHA-256 か none にする' } } }
}

function optionsFor(operation, args) {
  const takes = { root: text, ...operation.takes }
  let values
  try {
    const options = Object.fromEntries(Object.entries(takes).map(([key, { type = 'string' }]) => [key, { type }]))
    values = parseArgs({ args, options }).values
  } catch (error) {
    // error の文には、渡された値が入ることがある。
    const [option] = /--[a-z-]{1,20}(?=[' ])/.exec(error.message) ?? []
    throw new Refusal('USAGE', {
      ERR_PARSE_ARGS_UNKNOWN_OPTION: `この操作に無い引数がある${option ? `: ${option}` : ''}`,
      ERR_PARSE_ARGS_UNEXPECTED_POSITIONAL: '引数の名前の付いていない値がある。空白を含む値は、引用符で囲む'
    }[error.code] ?? `値の無い引数がある${option ? `: ${option}` : ''}。- で始まる値は --名前=値 と書く`)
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
  // ロックを取る操作では、残ったときに誰のものかを確かめられるよう、所有者を必ず書かせる。
  check(!options.apply || options.owner !== undefined || !Object.hasOwn(operations[key].takes, 'owner'), 'OWNER_REQUIRED',
    'ホストと、セッションの短い名前を : でつなぐ（例: claude-code:3f2a）。個人の名前やメールアドレスは書かない')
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
