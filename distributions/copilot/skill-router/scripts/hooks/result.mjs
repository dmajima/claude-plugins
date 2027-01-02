// フックの共通処理の結果の形。モデルに渡すのは context だけで、パス・入力の文・Python の出した文は、どの項目にも入れない。
//
// 理由コード
//   DISABLED                自動推薦を止める印がある
//   PLACE_UNKNOWN           保存先を決められない（設定フォルダの値が絶対パスでない、途中にリンクがある）
//   PLACE_REFUSED           保存先を使わない（追跡済みのファイルがある、Git に確かめられない）。router-status の reason で分かる
//   PYTHON_MISSING          環境を作るための Python が無い
//   PYTHON_OLD              Python はあるが、3.11 より古い
//   RUNTIME_MISSING         環境がまだ無い（次の開始のときに作る）
//   RUNTIME_FAILED          環境を作れなかった
//   NO_RECOMMENDATION       勧めるスキルが無い。理由は、記録（route_decisions.jsonl）に残る
//   INDEX_FAILED、ROUTE_FAILED   Python の側が途中で失敗した
//   TIME_LIMIT              締め切りを過ぎた
import { HookFailure } from '../_shared/launch/entry.mjs'

const outside = ['DISABLED', 'PLACE_UNKNOWN', 'PLACE_REFUSED', 'PYTHON_MISSING', 'PYTHON_OLD', 'RUNTIME_MISSING', 'NO_RECOMMENDATION']

export const answer = (feature, status, code, more) => ({ formatVersion: 1, feature, status, reasons: code ? [{ code, count: 1 }] : [], count: code ? 1 : 0, skills: [], detail: [], ...more })
// 理由コードから、対象外（skipped）か失敗（error）かを決める。
export const stopped = (feature, code) => answer(feature, outside.includes(code) ? 'skipped' : 'error', code)

// 例外を、理由コードつきの結果に直す。どんな失敗でも、実行は止めない。
export function attempt(feature, work) {
  try { return work() } catch (error) { return stopped(feature, error instanceof HookFailure ? error.code : 'CHECK_FAILED') }
}
