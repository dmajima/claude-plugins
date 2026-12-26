// 編集するパスのうち、検査の対象に当たるものを数える。ファイルの中身も Git も見ない。
// 入力と結果の形は、助言の Schema（extension-toolkit の hook-input.schema.json と hook-result.schema.json）。
const watched = /(^|\/)(plugin\.json|SKILL\.md|mcp\.json)$/
const outcome = (status, more = {}) => ({ formatVersion: 1, feature: 'edit-advice', status, reasons: [], count: 0, skills: [], detail: [], ...more })

export function run({ paths }) {
  if (!paths.length) return outcome('skipped', { reasons: [{ code: 'NO_PATH', count: 1 }], count: 1 })
  const hits = paths.filter(path => watched.test(path))
  if (!hits.length) return outcome('ok')
  // 利用者にだけ見せる詳細は、10 件、1 件 200 文字までにする。
  return outcome('finding', { reasons: [{ code: 'WATCHED_FILE', count: hits.length }], count: hits.length, skills: ['inspect'], detail: hits.slice(0, 10).map(path => [...path].slice(0, 200).join('')) })
}

// モデルに渡す文面。パスとファイル名は入れない。
export const message = ({ count, skills }) => `[example:edit-advice] 編集の対象に、配布前の検査の対象が含まれる（WATCHED_FILE ${count} 件）。対応するスキルは ${skills.join('、')}。`
