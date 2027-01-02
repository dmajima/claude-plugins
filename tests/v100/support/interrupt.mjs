// 適用の途中で起きることを、子プロセスの中で起こす。引数は <ルート> <筋書き> <割り込む位置>。
// 書く内容は、本物の build --apply と同じ計画（配布物と対応表の置き換え）を使う。
import childProcess from 'node:child_process'
import fs, { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { syncBuiltinESMExports } from 'node:module'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { foreign, native } from './repo.mjs'

const die = () => { process.kill(process.pid, 'SIGKILL'); Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 10000) }
// 書きかけのファイルを作った後、正しい名前に変える直前で終わらせる。N 回目の名前の変更で起こす。
const [, , , started, count] = process.argv
const hold = signal => {
  writeFileSync(`${signal}.ready`, '')
  for (let waited = 0; !existsSync(`${signal}.go`) && waited < 60000; waited += 20) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 20)
}
if (['kill-rename', 'kill-recover', 'hold-rename'].includes(started)) {
  const rename = fs.renameSync
  let left = Number(count)
  fs.renameSync = (...args) => { if (left-- === 0) started === 'hold-rename' ? hold(process.argv[5]) : die(); return rename(...args) }
  syncBuiltinESMExports()
}

// ロックの持ち主の始まりを、最初に調べる直前に、そのプロセスを終わらせる。調べる手段は、Windows では PowerShell、Linux では /proc。
// 終わった番号を別のプログラムがすぐに使うと、もう一度調べる。その番号のものは、もう持ち主ではないので、止めない。
let ended = false
if (started === 'end-owner') {
  const { pid } = JSON.parse(readFileSync(join(process.argv[2], '.agent/.local/plugins/extension-toolkit/apply/lock/owner.json'), 'utf8'))
  const end = () => {
    if (ended) return
    ended = true
    try {
      process.kill(pid, 'SIGKILL')
      for (let i = 0; i < 100; i++) { process.kill(pid, 0); Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 20) }
    } catch { /* 終わった */ }
  }
  const { execFileSync } = childProcess, { readFileSync: readFile } = fs
  childProcess.execFileSync = (file, ...rest) => { if (/powershell\.exe$/i.test(file)) end(); return execFileSync(file, ...rest) }
  fs.readFileSync = (path, ...rest) => { if (path === `/proc/${pid}/stat`) end(); return readFile(path, ...rest) }
  syncBuiltinESMExports()
}

// 持ち主の始まりを、最初の count 回だけ調べられなくする（調べている間に終わって、番号がまた使われたときと、調べる命令が動かないとき）。
if (started === 'blind-owner') {
  const { pid } = JSON.parse(readFileSync(join(process.argv[2], '.agent/.local/plugins/extension-toolkit/apply/lock/owner.json'), 'utf8')), { execFileSync } = childProcess, { readFileSync: readFile } = fs
  let left = Number(count)
  const blind = yes => { if (yes && left-- > 0) throw Error('調べられない') }
  childProcess.execFileSync = (file, ...rest) => { blind(/powershell\.exe$/i.test(file)); return execFileSync(file, ...rest) }
  fs.readFileSync = (path, ...rest) => { blind(path === `/proc/${pid}/stat`); return readFile(path, ...rest) }
  syncBuiltinESMExports()
}

const load = name => import(pathToFileURL(join(native, name)))
if (started === 'end-owner') {
  const { recover } = await load('apply.mjs')
  recover(process.argv[2], { apply: true })
  console.log(JSON.stringify({ ended }))
  process.exit(0)
}
if (started === 'blind-owner') {
  const { recover } = await load('apply.mjs')
  try { recover(process.argv[2], { apply: true }); console.log('ok') } catch (error) { console.log(error.code) }
  process.exit(0)
}
if (started === 'kill-recover') {
  const { recover } = await load('apply.mjs')
  recover(process.argv[2], { apply: true })
  process.exit(0)
}
const { applyChanges } = await load('apply.mjs')
const { build } = await load('validate.mjs')
const { placeOutputs } = await load('operations.mjs')
const { Report } = await load('reasons.mjs')

const [root, scenario, position = '0', signal] = process.argv.slice(2)
const place = path => join(root, ...path.split('/'))

const plan = placeOutputs(root, 'example', build(root, 'example', new Report()))
const changes = plan.list.filter(({ before, after }) => !(before && after && before.equals(after))).sort((a, b) => Buffer.compare(Buffer.from(a.path), Buffer.from(b.path)))
const stop = position === 'last' ? changes.length - 1 : position === 'middle' ? changes.length >> 1 : Number(position)
const edited = []
const edit = index => { writeFileSync(place(changes[index].path), foreign); edited.push(changes[index].path) }
// 割り込む人が書き換えるのは、置き換えか追加の対象だけにする（消す対象は、書いた後には無い）。
const written = () => changes.findIndex(({ after }) => after !== null)
const later = () => changes.findIndex(({ before, after }, i) => i > stop && before !== null && after !== null)

const scenes = {
  // まだ書いていないファイルを、ほかの人が直した
  ahead: () => edit(later()),
  // 書いた後のファイルも、ほかの人が直した
  behind: () => { edit(written()); edit(later()) },
  kill: () => { console.log(JSON.stringify({ paths: changes.map(({ path }) => path), stop })); die() },
  hold: () => hold(signal)
}
if (scenario === 'stale') edit(later())

try {
  const result = applyChanges(root, 'build', changes, { onStep: index => { if (index === stop) scenes[scenario]?.() } })
  console.log(JSON.stringify({ ok: true, written: result.written.length, edited }))
} catch (error) {
  console.log(JSON.stringify({ ok: false, code: error.code, message: error.message, edited, paths: changes.map(({ path }) => path), stop }))
  process.exitCode = 1
}
