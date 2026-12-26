// 編集直前の案内。編集するパスから、対応するスキルと、正本の場所の知らせを選ぶ。
import { classify } from './paths.mjs'
import { shown } from './result.mjs'

export function editAdvice({ worktree, paths }) {
  const known = new Map()
  const items = paths.map(path => ({ path, ...classify(worktree, path, known) }))
    .filter(({ skills, notice }) => skills.length || notice)
    .map(({ path, kind, skills, notice }) => ({
      code: notice ?? (kind === 'catalog' ? 'CATALOG_EDIT' : 'SOURCE_EDIT'),
      skills,
      detail: shown(path)
    }))
  return items.length ? items : [{ code: 'NOT_TARGET' }]
}
