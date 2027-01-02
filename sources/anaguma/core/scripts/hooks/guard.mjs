// 診断区間と封印の守り（window-guard）と、診断区間の中の質問への回答の記録（answer-record）。
//
// window-guard は、自分のセッションの記録で決める。記録の種類と規則は ../../references/safety/window.md、書式は ../records-compat.md。
//   診断区間の印がある   高速許可の道具と、診断区間を終える命令は、ここで通す。ほかは guard.py が判定する
//   封印がある           読むだけの道具・質問・封印した実行を終える命令だけを通す
//   どちらも無い         古い記録を片づけて通す。/clear の直後のサブエージェントの呼び出しと、自己確認の命令だけを止める
// 判定できなければ止める。止めるときの文には、許可する命令の形と、封印の外し方を書かない。
import { appendFileSync, mkdtempSync, readFileSync, rmdirSync } from 'node:fs'
import { HookFailure, originalPath } from '../_shared/launch/entry.mjs'
import { askOk, commandOk, folderKey, fromBytes, hasAgent, headOf, isWhole, projectKey, quickOk, sameKey, sessionOf, toBytes, toolOf } from './lexical.mjs'
import { cleanPath, exposed, pathMarked } from './places.mjs'
import { pythonOf, runGuard, scriptFlaw } from './python.mjs'
import { area, baseOf, deadlineOf, exists, fields, handoff, homeOf, isFile, isFolder, isRecent, isStale, look, now, PLUGIN, read, records, remove, targetOf, tidy } from './records.mjs'
import { answer } from './result.mjs'

export { message } from './result.mjs'

const allowed = () => JSON.parse(readFileSync(new URL('../../references/safety/window-allowlist.json', import.meta.url), 'utf8'))
const newSession = '新しいセッションで作業してください（CLI は Claude Code を起動し直し、Claude Desktop は新しい会話を始めます）'

const pass = (notes = []) => ({ status: 'allow', notes })
const deny = (code, ...lines) => ({ status: 'deny', code, lines })
const outside = why => pass([`${PLUGIN}: ${why}。診断区間の外として扱います`])
// 診断区間の中で、判定に失敗した。送信を止めたい利用者のために、停止ファイルの場所を添える（モデルに届くので、ホームからの綴りで示す）。
const failed = ({ session }, why, lines = []) => deny('WINDOW_FAILED', ...lines,
  `${PLUGIN}: 診断区間の中なので止めました（${why}）。診断区間の中で使えるのは bb.sh 経由だけです（対象の文言による誤動作の可能性があります。診断を続けられないときは、理由を示して止まります）`,
  `送信を止めたいときだけ、停止ファイルを作ってください（作ると、消すまで次の診断を始められません）: ホームの ${area}/control/STOP（このセッションだけなら ホームの ${area}/control/${session}/STOP）`)

// 呼び出しを、入力の綴りと記録の場所から組み立てる。綴りで読んだ値が、JSON として読んだ値と違えば使わない。
function callOf(input, host) {
  const head = headOf(host.raw)
  const session = sessionOf(head)
  const home = homeOf(), base = baseOf(home)
  const tool = toolOf(head)
  return {
    head, whole: isWhole(host.raw), agent: hasAgent(head) || input.agent !== undefined, tool: tool === input.tool ? tool : '',
    session: session === input.session && !session.startsWith('.') ? session : '', read: session, // . で始まる名前は、記録の走査に掛からない
    home, base, folder: `${base}/control/${session}`, directories: [input.cwd, host.project].filter(Boolean), root: toBytes(host.root ?? ''), input, host, started: Date.now()
  }
}

// python の段が締め切りに届いた事実を、判定の記録に残す。
function logLate({ folder, head, whole, tool, input, started }, code) {
  const file = `${folder}/hook.jsonl`
  if (!isFolder(folder) || (exists(file) && !isFile(file))) return
  const known = whole && head.split('"tool_use_id"', 3).length === 2 && /^[A-Za-z0-9_-]{1,256}$/.test(input.call ?? '')
  const line = { at: new Date(now() * 1000).toISOString(), code, command_sha256: null, decision: code.split('.')[0], elapsed_ms: Date.now() - started, schema: 'bb.hook/1', tool: tool || '?', tool_use_id: known ? input.call : null }
  try { appendFileSync(file, JSON.stringify(line) + '\n') } catch { /* 記録できなくても、判定は変えない */ }
}
// guard.py の段。targets は、python に渡す PATH から除く、診断の対象の場所。
function judged(call, python, phase, targets, late) {
  const { home, directories, session, host, input } = call
  cleanPath(home, directories, targets.map(fromBytes))
  // 作業ディレクトリが分からなければ、PATH を確かめられないので、印を付ける。
  const flags = host.flags + (phase === 'canary' && (!host.placed || pathMarked(originalPath(), home, directories)) ? 'R' : '')
  const outcome = runGuard(python, { phase, session, flags: phase === 'answer' ? '' : flags, raw: host.raw, root: host.root, home, until: input.until })
  if (outcome.late) logLate(call, late)
  return outcome
}

// 封印のモード。診断を終えた後も動くサブエージェントの呼び出しは、道具によらず止める。
function sealed(call, allow) {
  const { whole, agent, tool, session, folder, root } = call
  const text = read(`${folder}/seal.json`)
  const run = text.includes(`"session_id":"${session}"`) ? fields.run(text) : undefined
  const form = allow.bb_forms.find(({ id }) => id === 'B31').re // 封印した実行を終える命令
  const usable = whole && !agent && (tool === 'AskUserQuestion' ? askOk(call)
    : quickOk(allow, call) || progressOk(allow, call) || commandOk(allow, call, { form, run, root }))
  return usable ? pass() : deny('SEALED', `${PLUGIN}: 診断の後のセッションのため止めました（封印）`, newSession)
}
// 画面の計画を示す道具。同じ名前の別の道具を通さないよう、Desktop の Code の面だけで通す。
const progressOk = (allow, { tool, host }) => allow.progress_tools.includes(tool) && allow.progress_entrypoints.includes(host.entrypoint)

const windowFields = { python: 'python', pyvenv_cfg: 'config', pyvenv_cfg_sha256: 'digest', created_epoch: 'created', expires_epoch: 'expires' }
// 診断区間の印から読めない欄。読めれば undefined。
function flawOf(text) {
  if (!text) return '診断区間の印が読めません'
  const missing = Object.keys(windowFields).find(name => fields[windowFields[name]](text) === undefined)
  return missing && `診断区間の印の欄（${missing}）が欠けています`
}

// 診断区間の中。記録のフォルダに書けなければ、判定の記録も残せないので止める。
function inside(call, allow) {
  const { whole, agent, folder, home, directories, root } = call
  const quick = quickOk(allow, call) || progressOk(allow, call)
  if (quick && whole && !agent) return pass()
  const text = read(`${folder}/window.json`)
  const ended = why => look(`${folder}/seal.json`) ? sealed(call, allow) : outside(why)
  const flaw = flawOf(text)
  if (flaw) return ended(flaw)
  const target = targetOf(text)
  if (target === undefined) return failed(call, '診断区間の印の対象の実体パスの綴りを読めません')
  if (exposed(home, directories)) return failed(call, 'ホームが作業ディレクトリの下にあるので、フックの判定の部品を起動しません')
  if (now() > deadlineOf(text)) return ended('診断区間の期限が切れています')
  if (quick || commandOk(allow, call, { form: allow.close_form.re, run: fields.run(text), root })) return pass()
  const python = pythonOf(text)
  if (!python) return failed(call, '記録した python を確かめられません（無い・pyvenv.cfg のハッシュの不一致）')
  const broken = scriptFlaw()
  if (broken) return failed(call, broken)
  if (!writable(folder)) return failed(call, '判定の一時ファイルを作れません')
  const { late, status, lines } = judged(call, python, 'window', [target], 'deny.deadline')
  if (late) return failed(call, 'フックの判定が時間内に終わりませんでした')
  if (status === 0) return pass(lines)
  return status === 2 && lines.length ? deny('WINDOW_DENIED', ...lines) : failed(call, `判定のスクリプト（guard.py）が失敗しました（終了コード ${status}）`, lines)
}
function writable(folder) {
  if (!isFolder(folder)) return false
  try { rmdirSync(mkdtempSync(`${folder}/.guard-tmp.`)) } catch { return false }
  return true
}

// 診断区間か封印のあったセッションが /clear で終わった直後か。同じ作業フォルダか同じプロジェクトの、サブエージェントの呼び出しと、
// 印の有無を確かめられない長い入力だけを止める。読めない記録は結ぶ。古い記録は消す。time が無ければ、どの記録も直後とみなす。
function handedOver({ head, whole, agent, base }, time) {
  const folder = `${base}/clear-handoff/ended`
  const linked = !isFolder(`${base}/clear-handoff`) || !isFolder(folder)
  const own = { folder: folderKey(head), project: projectKey(head) }
  let hit = false
  for (const path of records(folder).map(name => `${folder}/${name}`)) {
    const record = handoff(path)
    if (linked || record.broken) hit ||= exists(path)
    else if (time !== undefined && isStale(record.epoch, time)) remove(path)
    else if (time === undefined || isRecent(record.epoch, time)) hit ||= sameKey(own.folder, record.folder) || sameKey(own.project, record.project)
  }
  return hit && (!whole || agent)
}

// 診断を始める前の自己確認。止めたことを guard.py が記録し、bb.sh が照合してから診断区間を始める。確かめられなければ、記録せずに通す。
// pending の記録は有無だけを見る（中身と種類は guard.py が確かめる）。
function canary(call, targets) {
  const { head, base } = call
  const run = / canary fire --run (r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}) --nonce /.exec(head)?.[1]
  if (!run || !records(`${base}/pending`).length) return pass()
  const text = read(`${base}/work/${run}/venv.json`)
  const python = fields.anyRun(text) === run ? pythonOf(text) : undefined
  if (!python || scriptFlaw()) return pass()
  const { late, status, lines } = judged(call, python, 'canary', targets, 'pass.deadline')
  if (late || status !== 2) return pass(lines)
  if (!lines.length) throw new HookFailure('CANARY_FAILED')
  return deny('CANARY', ...lines)
}

function guard(call) {
  const { session, folder, base, home, directories } = call
  if (!session) {
    return deny('SESSION_UNKNOWN', `${PLUGIN}: フックの入力から session_id を使えず、診断の記録（診断区間の印・封印・canary の待ち・/clear の持ち越しの記録）があるため止めました`, newSession)
  }
  if (look(`${folder}/window.json`)) return inside(call, allowed())
  if (look(`${folder}/seal.json`)) return sealed(call, allowed())
  // ここから先は、ほかのセッションの記録だけがある。
  const hidden = exposed(home, directories)
  const time = hidden ? undefined : now()
  const targets = hidden ? [] : tidy(base, time)
  if (handedOver(call, time)) return deny('CLEAR_HANDOFF', `${PLUGIN}: 同じ作業フォルダで、診断区間か封印のあったセッションが /clear で終わった直後のため止めました（/clear の持ち越し）`, newSession)
  return hidden ? pass() : canary(call, targets)
}

// AskUserQuestion の回答を、自分の診断区間の中のときだけ、guard.py に記録させる。道具は動いた後なので、止めない。
function record(call) {
  const { session, folder, home, directories } = call
  if (!session) return { ...outside(call.read ? 'session_id の形が診断区間の鍵に使えません' : 'フックの入力から session_id を取り出せません'), code: 'SESSION_UNKNOWN' }
  const text = read(`${folder}/window.json`)
  const target = targetOf(text)
  if (flawOf(text) || target === undefined || exposed(home, directories) || now() > deadlineOf(text)) return { code: 'WINDOW_MISSING', notes: [] }
  const python = pythonOf(text)
  if (!python || scriptFlaw()) return { code: 'PYTHON_UNCONFIRMED', notes: [] }
  const { late, lines } = judged(call, python, 'answer', [target], 'post.deadline')
  return late ? { code: 'TIME_LIMIT', notes: [] } : { notes: lines }
}

// host は、契約の入力に入らないもの。raw（入力のバイト列）・placed（入力に作業ディレクトリがあったか）・project・root（ホストが示すプラグインの場所）・
// entrypoint（ホストの面）・flags（起動した環境の印）。
export function run(input, host) {
  const { feature } = input
  process.umask(0o077)
  try {
    const call = callOf(input, host)
    if (feature === 'answer-record') {
      const { code, notes } = record(call)
      return answer(feature, code ? 'skipped' : 'ok', code, '', notes)
    }
    const { status, code, lines = [], notes = [] } = guard(call)
    return answer(feature, status, code, lines.join('\n'), notes)
  } catch (error) {
    return answer(feature, 'error', error instanceof HookFailure ? error.code : 'CHECK_FAILED')
  }
}
