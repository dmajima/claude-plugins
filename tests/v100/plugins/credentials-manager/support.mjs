// credentials-manager の試験で使う、架空の値と、配布物の中の部品の読み込み。ここには期待値を置かない。
// 本物の認証情報、端末の資格情報ストア、利用者の credentials.json には触れない。
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { distributionOf } from '../../support/fire.mjs'

export const name = 'credentials-manager'
export const plugin = distributionOf(name, 'claude')
export const part = path => import(pathToFileURL(join(plugin, path)).href)

// 秘密値の形をした架空の値。文字をつないで作る。値そのものを、試験の名前や、失敗したときの説明に出さない。
export const shaped = (head, char, length) => head.join('') + char.repeat(length)
export const fake = {
  model: shaped(['s', 'k-'], 'x', 24),
  github: shaped(['gh', 'p_'], 'z', 24),
  bearer: 'Bearer ' + 'y'.repeat(24),
  basic: 'Basic ' + Buffer.from('demo-user:not-a-real-password').toString('base64'),
  pem: (kind = 'RSA ', tail = '') => `-----BEGIN ${kind}` + `PRIVATE KEY${tail}-----`
}

const check = await part('scripts/hooks/tool-check.mjs')
const prompts = await part('scripts/hooks/prompt-check.mjs')
// 道具の入力（judge）と利用者の入力（ask）を、配布物の判定に渡す。返すのは、知らせる理由コード。知らせなければ null。
export function judge(tool, input) {
  const { status, reasons: [reason] } = check.run({ tool, input })
  assert.equal(status, reason ? 'finding' : 'ok', tool)
  return reason?.code ?? null
}
export function ask(prompt) {
  const { status, reasons: [{ code }] } = prompts.run({ prompt })
  assert.equal(status, code === 'NOT_FOUND' ? 'skipped' : 'context')
  return code === 'NOT_FOUND' ? null : code
}
// 失敗したときの説明に、架空の鍵を出さない。
export const veiled = value => (typeof value === 'string' ? value : JSON.stringify(value)).slice(0, 90).replace(/[A-Za-z0-9_-]{20,}/g, '…')
