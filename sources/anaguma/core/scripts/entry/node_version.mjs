// bb.sh が診断の開始の前に、フックと同じランチャーから起こす（bb_node_ok）。フックが働く環境かを 2 行で表示するだけ。
//   1 行目   フックが使う Node.js の版
//   2 行目   bb.sh のホーム（Windows は USERPROFILE、ほかは HOME）が、フックが記録を探すホーム（OS のアカウント）と同じ場所なら same、
//            違えば other、アカウントのホームを確かめられなければ unknown
import { realpathSync } from 'node:fs'
import { accountHome } from '../_shared/launch/entry.mjs'

function compared() {
  let account
  try { account = accountHome() } catch { return 'unknown' }
  const own = process.env[process.platform === 'win32' ? 'USERPROFILE' : 'HOME'] ?? ''
  // 実体で比べる。リンクや大文字小文字の綴りの違いは、同じ場所とみなす。
  try { return realpathSync.native(own) === account ? 'same' : 'other' } catch { return 'other' }
}
process.stdout.write(`${process.version}\n${compared()}\n`)
