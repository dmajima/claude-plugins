// 台帳のコマンドに --import で読み込ませる。INTRUDE が選ぶ時点で、ほかの担当かほかのプログラムが割り込んだことにする。時刻も決められる。
import fs from 'node:fs'
import { syncBuiltinESMExports } from 'node:module'

const { appendFileSync, mkdirSync, renameSync, unlinkSync, writeFileSync } = fs, draft = /progress\.md\.[0-9a-f-]+\.draft$/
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
  // INTRUDE_AT の時刻に始まったことにする。
  clock() { const Real = Date, ahead = Real.parse(process.env.INTRUDE_AT) - Real.now(); globalThis.Date = class extends Real { constructor(...given) { super(...(given.length ? given : [Real.now() + ahead])) } static now() { return Real.now() + ahead } } }
}
intrusions[process.env.INTRUDE]()
syncBuiltinESMExports()
