// 編集するパスのうち、検査の対象に当たるものを数える。ファイルの中身も Git も見ない。
const watched = /(^|\/)(plugin\.json|SKILL\.md|mcp\.json)$/

export function advise({ paths }) {
  if (!Array.isArray(paths) || !paths.length) return { formatVersion: 1, feature: 'edit-advice', status: 'skipped', reasons: [{ code: 'NO_PATH', count: 1 }], count: 0, skills: [], detail: [] }
  const hits = paths.filter(path => watched.test(String(path).replaceAll('\\', '/')))
  if (!hits.length) return { formatVersion: 1, feature: 'edit-advice', status: 'ok', reasons: [], count: 0, skills: [], detail: [] }
  return { formatVersion: 1, feature: 'edit-advice', status: 'finding', reasons: [{ code: 'WATCHED_FILE', count: hits.length }], count: hits.length, skills: ['inspect'], detail: hits.slice(0, 10) }
}

// モデルに渡す文面。パスとファイル名は入れない。
export const message = ({ count, skills }) => `[example:edit-advice] 編集の対象に、配布前の検査の対象が含まれる（WATCHED_FILE ${count} 件）。対応するスキルは ${skills.join('、')}。`
