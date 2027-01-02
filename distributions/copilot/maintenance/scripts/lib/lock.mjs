// 保存と適用の排他。空のフォルダを作れた処理だけが進む。
import { mkdirSync, rmdirSync } from 'node:fs'

// name は、利用者に示すロックの場所（端末のパスは含めない）。前の処理が途中で終わると残るので、それと分かる理由で止める。
// 残ったものを、ここでは消さない。動いている処理が無いことは、利用者にしか確かめられない。
export function locked(path, name, action) {
  try { mkdirSync(path) } catch (error) {
    if (error.code !== 'EEXIST') throw error
    throw Object.assign(Error(`ほかの処理が動いているか、途中で終わった処理のロック（${name}）が残っている`), { reason: 'LOCKED' })
  }
  try { return action() } finally { rmdirSync(path) }
}
