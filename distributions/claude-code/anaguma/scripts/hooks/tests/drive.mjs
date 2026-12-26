// フックの試験の起動の台。本番の入口（hooks/run.mjs）をそのまま動かし、ホームだけを、試験の一時の場所に替える（swap.mjs）。
//   DRIVE_HOME=<ホーム> node drive.mjs <種類> <機能 ID>      標準入力はフックの入力
//   DRIVE_HOME    ホーム。ランチャーの代わりに、登録（hooks/hooks.json）の目印をこの下で見て、1 つも無ければ何もせずに 0 で終える
//   DRIVE_LIMIT   入口が自分で終える上限（ミリ秒）。時間切れの試験で短くする
//   DRIVE_SHIFT   共通処理に渡す締め切りをずらす秒数（swap.mjs の shift）
//   DRIVE_NOW     入口と共通処理が見る今の時刻（エポック秒。進まない）。guard.py の時計は替えない
//   DRIVE_FILES   共通処理のファイルの読み書きへの割り込み（JSON。swap.mjs の weave）
// ランチャーを通すときは、この台を入口として、目印を付けずに起こす（ランチャーは、目印を本物のホームで探す）。
import { lstatSync, readdirSync, readFileSync } from 'node:fs'
import { delimiter } from 'node:path'
import { swap } from './swap.mjs'

const { DRIVE_HOME: home, DRIVE_LIMIT: limit, DRIVE_SHIFT: shift, DRIVE_NOW: now, DRIVE_FILES: files } = process.env
const [kind, feature] = process.argv.slice(2)
if (!home) {
  process.stderr.write('環境変数 DRIVE_HOME（試験の一時のホーム）が要る\n')
  process.exit(99)
}

// 見えない場所があれば、目印が無いとは言わない（ランチャーと同じ）。
let hidden = false
const attempt = (work, other) => {
  try { return work() } catch (error) {
    hidden ||= !['ENOENT', 'ENOTDIR'].includes(error.code)
    return other
  }
}
function found(folder, [step, ...rest]) {
  const pattern = new RegExp(`^${step.replaceAll('.', '\\.').replaceAll('*', '.*')}$`)
  const names = step.includes('*') ? attempt(() => readdirSync(folder), []).filter(name => !name.startsWith('.') && pattern.test(name)) : [step]
  return names.some(name => rest.length ? found(`${folder}/${name}`, rest) : attempt(() => Boolean(lstatSync(`${folder}/${name}`)), false))
}
const { hooks } = JSON.parse(readFileSync(new URL('../../../hooks/hooks.json', import.meta.url), 'utf8'))
const { command } = Object.values(hooks).flat().flatMap(group => group.hooks).find(hook => hook.command.includes(` ${feature} `))
const markers = [...command.matchAll(/"(\.claude\/[^"]+)"/g)].map(([, path]) => path.split('/'))
if (!markers.some(steps => found(home, steps))) {
  if (!hidden) process.exit(0)
  process.stderr.write(`[${feature}] ${kind === 'guard' ? 'blocked' : 'not checked'}: MARKER_UNREADABLE\n`)
  process.exit(kind === 'guard' ? 2 : 0)
}

// ランチャーを通さないときの、絞る前の PATH
process.env.LAUNCH_ORIGINAL_PATH ??= (process.env.PATH ?? '').split(delimiter).join('\n')
if (now) Date.now = () => Number(now) * 1000
swap({ home, limit, shift, files: files && JSON.parse(files) })
await import(new URL('../../../hooks/run.mjs', import.meta.url))
