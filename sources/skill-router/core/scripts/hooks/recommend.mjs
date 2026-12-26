// 利用者の入力に合うスキルがあれば、その名前と起動の書き方を、モデルに渡す文にする。採点は routing/route.py が行う。
// 入口（run.mjs）から呼ぶ。環境はここでは作らない。無ければ何も足さず、次の開始に任せる。
import { closeSync, constants, fstatSync, lstatSync, openSync, writeSync } from 'node:fs'
import { join } from 'node:path'
import { hasLink, isDisabled, repositoryRoot } from '../lib/places.mjs'
import { embeddingPython, openRouter, refused, runPython, runtimePython } from '../lib/python.mjs'
import { answer, attempt, stopped } from './result.mjs'

const feature = 'recommend'
const label = `[skill-router:${feature}] `
const logLimit = 1024 * 1024

// Python が途中で落ちたことだけを、終了コードで残す。入力も、Python の出した文も書かない。
// 開いたリポジトリの中には書かない。既にあるファイルは、通常のファイルで、ほかの名前から見えないときだけ足す。
function note({ base, home }, code) {
  if (!base || !lstatSync(base, { throwIfNoEntry: false })?.isDirectory() || hasLink(join(base, 'error.log')) || repositoryRoot(base, home)) return
  const text = `[route_prompt] failed rc=${code}\n`
  let file
  try {
    file = openSync(join(base, 'error.log'), constants.O_WRONLY | constants.O_APPEND | constants.O_CREAT | (constants.O_NOFOLLOW ?? 0), 0o600)
    const { nlink, size } = fstatSync(file)
    if (fstatSync(file).isFile() && nlink === 1 && size + text.length <= logLimit) writeSync(file, text)
  } catch { /* 記録できなくても、入力は通す */ } finally { if (file !== undefined) closeSync(file) }
}

// 入力は { cwd, prompt, session, until }。given は、ホストの環境変数から取った保存先の指定（lib/places.mjs の findPlaces）。
export const run = ({ cwd, prompt, session, until }, given) => attempt(feature, () => {
  const router = openRouter(given, [cwd, given.project], until)
  if (isDisabled(router)) return stopped(feature, 'DISABLED')
  const python = embeddingPython(router) ?? runtimePython(router)
  if (!python) return stopped(feature, router.venvBase ? 'RUNTIME_MISSING' : 'PLACE_UNKNOWN')

  let result
  try { result = runPython(router, python, 'routing/route.py', [], { input: JSON.stringify({ prompt, session_id: session }) }) } catch (error) {
    note(router, error.code ?? 'unknown')
    throw error
  }
  if (result.status === refused) return stopped(feature, 'PLACE_REFUSED')
  if (result.status !== 0) {
    note(router, result.status ?? result.error?.code ?? result.signal)
    return stopped(feature, 'ROUTE_FAILED')
  }
  if (!result.stdout.trim()) return stopped(feature, 'NO_RECOMMENDATION')
  let found
  try { found = JSON.parse(result.stdout) } catch { return stopped(feature, 'ROUTE_FAILED') }
  if (typeof found?.context !== 'string' || !found.context.startsWith(label) || !Array.isArray(found.skills)) return stopped(feature, 'ROUTE_FAILED')
  const skills = found.skills.map(name => String(name).split(':').at(-1)).filter(name => /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(name) && name.length <= 64)
  return answer(feature, 'context', null, { count: found.skills.length, skills: [...new Set(skills)], context: found.context })
})
