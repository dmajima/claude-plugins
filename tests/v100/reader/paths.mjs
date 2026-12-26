// パスの封じ込め（規範本文 4.1）。基準には、リンクを解決した実体のパスを渡す。
import { lstatSync, readdirSync, realpathSync, statSync } from 'node:fs'
import { basename, dirname, join, relative, resolve, sep } from 'node:path'

export const inside = (base, path) => path === base || path.startsWith(base.endsWith(sep) ? base : base + sep)

// directory の直下の name を、実体の位置と種類で返す。path は、範囲の中へ解決できたときだけ付く。
// 名前は大小文字まで一致するものだけを見る。Windows でも、Linux と同じ結果にするためである。
// broken は、リンクの先が無いか、権限が無くて確かめられないもの。
export function locate(root, directory, name) {
  try {
    if (!readdirSync(directory).includes(name)) return { kind: 'absent' }
    const path = realpathSync.native(join(directory, name))
    if (!inside(root, path)) return { kind: 'outside' }
    const stats = statSync(path)
    return { kind: stats.isFile() ? 'file' : stats.isDirectory() ? 'directory' : 'other', path }
  } catch { return { kind: 'broken' } }
}

// 無ければ null。無いのか、見られないのかを分ける。
function entry(path) {
  try { return lstatSync(path) } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'ENOTDIR') return null
    throw error
  }
}

// 設定が指すパスを、基準の中の実体のパスに直す。外へ出るか、確かめられなければ null。
// 基準から順にたどり、外へ出た所で止まる。範囲外の中身には触れない。まだ無い部分は、字面のまま足す。
// 使う側は、返ったパスをそのまま使う（確かめた場所と、使う場所をそろえるため）。
export function contain(base, path) {
  const target = resolve(path)
  if (!inside(base, target)) return null
  const parts = relative(base, target).split(sep).filter(Boolean)
  let current = base
  try {
    for (const [index, part] of parts.entries()) {
      const next = join(current, part)
      if (!entry(next)) return join(current, ...parts.slice(index))
      current = realpathSync.native(next)
      if (!inside(base, current)) return null
    }
  } catch { return null }
  return current
}

// 基準の無いパスを、実在する所まで実体に直す。ドライブが無いなど、実在する所が 1 つも無ければ null。
export function realize(path) {
  let existing = resolve(path)
  const rest = []
  for (;;) {
    try { return join(realpathSync.native(existing), ...rest) } catch { /* まだ無いので、親を見る */ }
    if (dirname(existing) === existing) return null
    rest.unshift(basename(existing))
    existing = dirname(existing)
  }
}
