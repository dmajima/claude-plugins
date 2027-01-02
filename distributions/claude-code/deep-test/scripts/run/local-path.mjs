// 書く先と読む元の絶対パス。リンクや別名を通るものは受けない。まだ無い場所は、実在する祖先までを確かめる。
import { lstatSync, realpathSync } from 'node:fs'
import { dirname, resolve } from 'node:path'

export function requireValid(ok, message) {
  if (!ok) throw new Error(message)
}

export function localPath(input) {
  requireValid(input && !/[\x00-\x1f]|(?:^|[\\/])\.\.(?:$|[\\/])/.test(input), '不正なパスです')
  const path = resolve(input)
  let current = path
  while (!lstatSync(current, { throwIfNoEntry: false })) {
    requireValid(dirname(current) !== current, 'パスの起点が見つかりません')
    current = dirname(current)
  }
  requireValid(realpathSync.native(current) === current && !lstatSync(current).isSymbolicLink(),
    'リンクや別名を通るパスは指定できません')
  return path
}
