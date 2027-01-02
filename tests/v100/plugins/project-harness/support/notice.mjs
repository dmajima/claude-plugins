// 開始時の通知の共通処理を、入口を通さずに 1 回だけ動かし、結果を JSON で返す。守りを 1 つ外した写しを試すのに使う。
//   node notice.mjs <プラグインの写し> <対象のフォルダ> [上限のミリ秒]
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const [tools, cwd, limit = '12000'] = process.argv.slice(2)
const { run } = await import(pathToFileURL(join(tools, 'scripts/hooks/sync-notice.mjs')))
console.log(JSON.stringify(run({ cwd, until: Date.now() + Number(limit) })))
