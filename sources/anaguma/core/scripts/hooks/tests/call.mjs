// フックの共通処理を、入口を通さずに続けて呼ぶ台。綴りの判定（lexical.mjs）を、python の段（guard.py）と同じ入力で突き合わせるのに使う。
//   node call.mjs     標準入力は { system, calls: [[名前, 引数...], ...] }、標準出力は結果の配列（どちらも JSON）
//   system            場所の綴りの規則（windows・darwin・posix）。無ければ、動いている OS の規則
import { readFileSync } from 'node:fs'
import { delimiter } from 'node:path'
import { swap } from './swap.mjs'

const { system, calls } = JSON.parse(readFileSync(0, 'utf8'))
swap({ system })
const { askOk, commandOk, folderKey, fromBytes, hasAgent, headOf, isWhole, looseSessionOf, projectKey, quickOk, sessionOf, toBytes, toolOf } = await import('../lexical.mjs')
const { cleanPath, exposed, nativeItems, normalize, pathMarked, under } = await import('../places.mjs')
const { waitFor } = await import('../python.mjs')
const { targetOf } = await import('../records.mjs')
const allow = JSON.parse(readFileSync(new URL('../../../references/safety/window-allowlist.json', import.meta.url), 'utf8'))

// 入力の文字列を、守りが見る形にする。whole を渡すと、全体が先頭に収まったかを替える
function callOf(text, whole) {
  const raw = Buffer.from(text), head = headOf(raw)
  return { head, whole: whole ?? isWhole(raw), agent: hasAgent(head), tool: toolOf(head) }
}
const operations = {
  normalize,
  under,
  exposed,
  waitFor,
  // python の段に渡す PATH。items は項目の並び、directories は作業ディレクトリとプロジェクト、targets は診断の対象の場所
  cleanPath(items, home, directories, targets) {
    process.env.PATH = items.join(delimiter)
    cleanPath(home, directories, targets)
    return process.env.PATH.split(delimiter)
  },
  // PATH の印を付けるか。ランチャーを通していないので、除かれた項目は無い
  pathMarked: (items, home, directories) => pathMarked(items, home, directories, nativeItems(items)),
  // 診断区間の印の対象の場所。無ければ空、綴りを読めなければ null
  target: text => { const value = targetOf(toBytes(text)); return value === undefined ? null : fromBytes(value) },
  size: text => { const raw = Buffer.from(text); return [isWhole(raw), headOf(raw).length] },
  tool: text => callOf(text).tool,
  session: text => sessionOf(callOf(text).head),
  looseSession: text => looseSessionOf(callOf(text).head),
  folderKey: text => fromBytes(folderKey(callOf(text).head)),
  projectKey: text => fromBytes(projectKey(callOf(text).head)),
  agent: text => callOf(text).agent,
  // 高速許可の道具を、その場で通すか
  quick: (text, whole) => quickOk(allow, callOf(text, whole)),
  ask: text => { const call = callOf(text); return call.tool === 'AskUserQuestion' && askOk(call) },
  // 診断区間を終える命令（close）と、封印した実行を終える命令（end）を、この段だけで通すか
  close: (text, root, run, whole) => commandOk(allow, callOf(text, whole), { form: allow.close_form.re, run, root: toBytes(root) }),
  end: (text, root, run) => commandOk(allow, callOf(text), { form: allow.bb_forms.find(({ id }) => id === 'B31').re, run, root: toBytes(root) })
}
process.stdout.write(JSON.stringify(calls.map(([name, ...values]) => operations[name](...values))))
