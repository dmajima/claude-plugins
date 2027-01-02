// 共通処理の結果。結果の形（Schema の hook-result）には短い詳細しか入らないので、入口が出す文は、結果と対にして別に持つ。
const said = new WeakMap()

// text は、守りが止める理由（モデルに返る）か、利用者への知らせ。notes は、標準エラー出力に残す行（ホストは誰にも見せない）。
export function answer(feature, status, code, text = '', notes = []) {
  const result = { formatVersion: 1, feature, status, reasons: code ? [{ code, count: 1 }] : [], count: 1, skills: [], detail: [] }
  said.set(result, { text, notes })
  return result
}
export const message = result => said.get(result) ?? { text: '', notes: [] }
