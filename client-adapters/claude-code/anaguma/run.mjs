// Claude Code のフックの入口。配布物では hooks/run.mjs に置かれ、ランチャーが「run.mjs <種類> <機能 ID>」で起こす。
// ホストの入力を共通処理の入力に直し、結果をホストの形式で返す。
// 守り（window-guard）は、判定できなければ止める。ほかの 3 つは、どんな失敗でも 0 で終えて通す。理由は標準エラー出力に残す。
import { realpathSync, writeSync } from 'node:fs'
import { isAbsolute } from 'node:path'
import { fileURLToPath } from 'node:url'

const [kind, feature] = process.argv.slice(2)
const load = path => import(new URL('../scripts/' + path, import.meta.url))
// limitMs は、登録した打ち切りの秒数より短くする。guard.py を起こす段は、これより 3 秒早く締め切る（python.mjs）。
const features = {
  'window-guard': { load: () => load('hooks/guard.mjs'), event: 'PreToolUse', limitMs: 23000 },
  'answer-record': { load: () => load('hooks/guard.mjs'), event: 'PostToolUse', limitMs: 23000 },
  'session-end': { load: () => load('hooks/seal.mjs'), event: 'SessionEnd', limitMs: 7000 },
  'session-start': { load: () => load('hooks/seal.mjs'), event: 'SessionStart', limitMs: 7000 }
}
const { load: part, event = '', limitMs = 1000 } = features[feature] ?? {}

// 共通処理は、入力の綴り（鍵の重なりなど）も見る。serve は JSON として読んだ値だけを渡すので、読む途中のバイト列を控える。
// 始まりと終わりは、JSON として読めない入力でも、綴りで読めるところで封印を扱う（封印を失わない側）。serve には、空の入力として渡す。
const lenient = event.startsWith('Session')
const parts = []
const readable = data => {
  try { const value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data)); return value !== null && typeof value === 'object' && !Array.isArray(value) } catch { return false }
}
const read = process.stdin[Symbol.asyncIterator]
process.stdin[Symbol.asyncIterator] = async function* () {
  for await (const data of read.call(this)) { parts.push(data); if (!lenient) yield data }
  const whole = Buffer.concat(parts)
  if (lenient) yield readable(whole) ? whole : Buffer.from('{}')
}

const place = path => typeof path === 'string' && isAbsolute(path) ? path : undefined
const short = value => typeof value === 'string' && value.length <= 256 && /^[^\0-\x1f]+$/.test(value) ? value : undefined
const text = value => typeof value === 'string' ? value : undefined
const word = value => text(value) || '?'
const kept = value => Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined))
const project = place(process.env.CLAUDE_PROJECT_DIR)

// 共通処理の入力。無い項目は省く。cwd が使えなければ、プロジェクトか、このプロセスの場所を入れる。
function requested(given, until) {
  const { cwd, session_id: session, transcript_path: transcript, tool_name: tool, tool_input: input = null, tool_response: response = null, tool_use_id: call, agent_id: id, agent_type: type } = given
  const fields = {
    PreToolUse: { tool, input, call: short(call), mode: short(given.permission_mode), agent: 'agent_id' in given ? kept({ id: text(id), type: text(type) }) : undefined },
    PostToolUse: { tool, input, response, call: short(call), transcript: place(transcript) },
    SessionEnd: { reason: word(given.reason), transcript: place(transcript) },
    SessionStart: { source: word(given.source), transcript: place(transcript) }
  }[event]
  return kept({ formatVersion: 1, feature, event, cwd: place(cwd) ?? project ?? process.cwd(), until, session: short(session), ...fields })
}

// 契約の入力に入らないもの。環境変数は、開いたプロジェクトの設定で上書きできるので、共通処理が形と場所を確かめる。
function hostOf(given) {
  const { CLAUDE_PLUGIN_ROOT: named, CLAUDE_CODE_ENTRYPOINT: entrypoint, CLAUDE_CONFIG_DIR: config } = process.env
  const real = path => { try { return realpathSync.native(path) } catch { return undefined } }
  // 命令の綴りと突き合わせる、プラグインの場所。この入口の場所と同じときだけ使う。
  const root = place(named) && real(named) === real(fileURLToPath(new URL('..', import.meta.url))) ? named : undefined
  // bash の起動を変える変数があった印。診断を始める前の自己確認の記録に残す。値は読まない。
  const flags = ['BASH_ENV', 'ENV'].filter(name => name in process.env).map(name => name[0]).join('')
  // ランチャーが作業ディレクトリを変えるので、ホストのものは入力からしか分からない。
  return { raw: Buffer.concat(parts), placed: place(given.cwd) !== undefined, project, root, entrypoint, config, flags }
}

try {
  const { HookFailure, serve } = await load('_shared/launch/entry.mjs')
  await serve({
    kind, feature, limitMs,
    // 共通処理は、上限の見張りが動いてから読み込む。
    async handler(given, until) {
      if (!lenient && ((given.hook_event_name ?? event) !== event || !text(given.tool_name))) throw new HookFailure('INPUT_INVALID')
      const { run, message } = await part()
      const result = run(requested(given, until), hostOf(given))
      const { text: said, notes } = message(result), code = result.reasons[0]?.code
      // 注記は誰にも届かないので、書けなくても続ける。
      for (const line of notes) try { writeSync(2, line + '\n') } catch { break }
      if (result.status === 'error') throw new HookFailure(code)
      if (result.status === 'deny') return { block: said }
      return result.status === 'skipped' ? { skip: code } : said && JSON.stringify({ systemMessage: said }) + '\n'
    }
  })
} catch {
  process.stderr.write(`[${feature}] ${kind === 'lifecycle' ? 'not checked' : 'blocked'}: ENTRY_LOAD\n`)
  process.exitCode = kind === 'lifecycle' ? 0 : 2
}
