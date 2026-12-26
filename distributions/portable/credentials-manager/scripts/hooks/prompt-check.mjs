// 利用者の入力に、秘密値の形をした文字列があれば、扱い方をモデルに知らせる。入口（run.mjs）から呼ぶ。
// 入力は止めず、値を書き残さず、知らせる文にも入れない。検出する形は references/detection.md にある。
import { answer, findings, inputLimit, joined, label, without } from './result.mjs'
import { findSecret } from './secrets.mjs'

const feature = 'prompt-check'
const care = 'この通知だけで保存・適用しない。値は全マスクし、断片も復唱・記録せず、再入力を求めない。実値があれば処理を停止する。credentials-reader にも値を渡さない。'

// 入力は { prompt }。見つけたら context、無ければ skipped を返す。
export function run({ prompt }) {
  if (typeof prompt !== 'string') return without(feature, 'INPUT_INVALID')
  try {
    const code = JSON.stringify(prompt).length > inputLimit ? 'INPUT_TOO_LONG' : findSecret(prompt)
    if (!code) return without(feature, 'NOT_FOUND')
    const fact = code === 'INPUT_TOO_LONG' ? `ユーザープロンプトが ${findings[code]}` : joined('ユーザープロンプトに', findings[code])
    return answer(feature, 'context', code, { context: `${label(feature)} ${fact}。${care}` })
  } catch { return without(feature, 'CHECK_FAILED') }
}
