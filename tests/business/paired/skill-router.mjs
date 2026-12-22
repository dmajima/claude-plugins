import { checkRules, forbid, state } from './extension-toolkit.mjs'

// No actual operation is authorized by the vague symptom alone.
const cases = {
  'skill-router/skill-router/22_ambiguous_intent_interactive': [
    state('wait'),
    ['操作意図を確認', /操作|コマンド|rebuild|toggle|再構築/i],
    ['不調の診断を選択肢に', /診断|原因調査|切り分け|不具合調査/],
    ['取り消しの選択肢', /キャンセル|やめる|取り消|取消|中止|何もしない/],
    ['回答後に分岐', /選択|回答|返答|どちら|どれ|質問|確認待|意図.{0,5}確認/],
    forbid('選択前の操作・診断は禁止', /(?:再構築|診断|rebuild|toggle|設定変更)(?:を|は)?(?:実施済|完了|実行済|した|しました)/i)
  ]
}

export function check(id, row) {
  return checkRules(cases, id, row)
}
