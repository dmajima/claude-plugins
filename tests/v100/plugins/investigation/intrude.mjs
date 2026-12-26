// 台帳のコマンドに --import で読み込ませる。INTRUDE が選ぶ時点で、ほかの担当かほかのプログラムが割り込んだことにする。時刻も決められる。コンマでつなぐと、重ねて起こす。
import fs from 'node:fs'
import { syncBuiltinESMExports } from 'node:module'

const { appendFileSync, mkdirSync, readFileSync, renameSync, unlinkSync, writeFileSync } = fs, draft = /progress\.md\.[0-9a-f-]+\.draft$/
const refuse = call => { throw Object.assign(Error(`EPERM: operation not permitted, ${call}`), { code: 'EPERM', syscall: call }) }
let first
const intrusions = {
  // 空いた番号を見てから予約するまでの間に、ほかの担当が、同じ番号の作業を作り終える。
  number() { fs.mkdirSync = (path, ...rest) => { if (!first && /_\d\d_\.lock$/.test(String(path))) { first = true; mkdirSync(String(path).replace(/\.lock$/, 'other')) } return mkdirSync(path, ...rest) } },
  // 進捗を読んでから置き換えるまでの間に、だれかが、ロックを取らずに 1 行を足す。
  row() { fs.writeFileSync = (path, ...rest) => { writeFileSync(path, ...rest); if (!first && draft.test(String(path))) { first = true; appendFileSync(String(path).replace(/\.[0-9a-f-]+\.draft$/, ''), '- 手で足した行\n') } } },
  // ほかのプログラムが progress.md を開いていて、INTRUDE_MS の間は置き換えられない（Windows での動き）。
  held() { fs.renameSync = (from, to) => { if (draft.test(String(from)) && Date.now() - (first ??= Date.now()) < Number(process.env.INTRUDE_MS)) refuse('rename'); return renameSync(from, to) } },
  // ほかのプログラムがロックの記録を開いていて、消せない。
  lock() { fs.unlinkSync = path => { if (/progress\.md\.lock[\\/]owner\.json$/.test(String(path))) refuse('unlink'); return unlinkSync(path) } },
  // 案件の資料を開けない。権限が無いか、ほかのプログラムが、だれにも読ませずに開いている。
  closed() { fs.readFileSync = (path, ...rest) => { if (/[\\/]\.agent[\\/]project\.md$/.test(String(path))) refuse('open'); return readFileSync(path, ...rest) } },
  // 番号を予約したところで、打ち切られる。後片付けは動かない。
  stopped() { fs.writeFileSync = (path, ...rest) => { writeFileSync(path, ...rest); if (/_\d\d_\.lock[\\/]owner\.json$/.test(String(path))) process.kill(process.pid, 'SIGKILL') } },
  // INTRUDE_AT の時刻に始まったことにする。
  clock() { const Real = Date, ahead = Real.parse(process.env.INTRUDE_AT) - Real.now(); globalThis.Date = class extends Real { constructor(...given) { super(...(given.length ? given : [Real.now() + ahead])) } static now() { return Real.now() + ahead } } }
}
for (const name of process.env.INTRUDE.split(',')) intrusions[name]()
syncBuiltinESMExports()
