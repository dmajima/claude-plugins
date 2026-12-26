// パスワードやログイン状態が入り得る物の見分け。共有用のアーカイブに入れない。実走の結果の伏せ字も、同じ形を使う。
// scripts/common/private_files.py と同じ規則にする（変えるときは両方を直す。試験が、同じ検体で一致を確かめる）。
import { lstatSync, readFileSync } from 'node:fs'
import { extname } from 'node:path'

// これより大きい記録は、中身を確かめられないので、入り得る物とみなす。
const sizeLimit = 32 * 1024 * 1024
// 動画に写った値は見分けられない。利用者が渡し、本人が確かめた録画だけは、呼び出し側が除く。
export const recording = '動画'
const byName = {
  '.trace': 'トレース', '.network': 'トレース', '.har': '通信の記録',
  '.webm': recording, '.mp4': recording, '.mov': recording, '.mkv': recording, '.avi': recording
}
const texts = ['.txt', '.log', '.md', '.json', '.xml', '.html', '.htm', '.yaml', '.yml', '.csv']

// Playwright の操作の記録と画面の構造は、入力欄に入れた値をそのまま含む。JSON の中では引用符の前に \ が付き、詳しい記録（DEBUG）
// では間に色の指定が入る。
// 1 つ目の群は値の前。伏せ字にした値には合わない。
export const typedValues = [
  /((?:-|pw:api)(?:\s|(?:\x1b|\\u001b)?\[[\d;]*m)+(?:fill|elementHandle\.type)\(\\?")(?![^"\n]*\*{4})(?:[^"\\]|\\[^"])+/,
  /(\btextbox \\?"[^"\n]*(?:pass|パスワード|暗証|secret|token|トークン)[^"\n]*"(?: \[[^\]\n]*\])*: (?:\\?")?)(?!\S*\*{4})[^\s\\"]+/i
]

function kindOf(extension, data) {
  if (data.subarray(0, 4).toString('latin1') === 'PK\x03\x04') {
    const names = data.toString('latin1')
    return /\.(?:trace|network)/.test(names) ? 'トレース' : names.includes('report.jsonl') ? '実行の記録' : null
  }
  if (!texts.includes(extension)) return null
  const text = data.toString('utf8')
  if (text.includes('playwrightReportBase64')) return 'HTML レポート'
  if (/^\s*\{\s*"cookies"\s*:\s*\[/.test(text) && /"origins"\s*:/.test(text)) return 'ログイン状態'
  return typedValues.some(shape => shape.test(text)) ? '入力した値を含む記録' : null
}

// 入り得る物なら、その種類。そうでなければ null。
export function privateKind(path) {
  const extension = extname(path).toLowerCase()
  if (byName[extension]) return byName[extension]
  if (extension !== '.zip' && !texts.includes(extension)) return null
  if (lstatSync(path).size > sizeLimit) return '大きすぎて確かめられない記録'
  return kindOf(extension, readFileSync(path))
}
