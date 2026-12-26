// リンクを含む検体を作る。範囲外には標識のファイルを置き、読まれず、書かれないことを確かめる。
import assert from 'node:assert/strict'
import { mkdirSync, renameSync, symlinkSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { assertUnchanged, at, has, snapshot, temporary, windows, write } from './repo.mjs'

export const marker = '範囲外の標識-7f3a91'

export function outside(t) {
  const root = temporary(t, 'v100-outside-')
  write(root, 'note.md', `${marker}\n`)
  write(root, 'nested/data.json', { marker })
  return { root, before: snapshot(root) }
}
export const assertUntouched = ({ root, before }, message) => assertUnchanged(before, snapshot(root), `範囲外が変わった: ${message}`)

// Windows では、権限の要らないジャンクションを使う。
export function linkDirectory(root, path, target) {
  mkdirSync(dirname(at(root, path)), { recursive: true })
  symlinkSync(target, at(root, path), windows ? 'junction' : 'dir')
}
// 通常のファイルへのリンク。Windows で権限が無ければ false。
export function linkFile(root, path, target) {
  mkdirSync(dirname(at(root, path)), { recursive: true })
  try { symlinkSync(target, at(root, path), 'file') } catch (error) {
    if (windows && error.code === 'EPERM') return false
    throw error
  }
  return true
}
// 中身を範囲外へ移し、同じ場所からリンクで見えるようにする。読めば正しい内容が見えるので、リンクそのものを見ないと気付けない。
export function moveOutside(root, path, target) {
  assert.ok(has(root, path), `試験の準備の誤り: ${path} が無い`)
  const place = join(target, 'moved')
  renameSync(at(root, path), place)
  symlinkSync(place, at(root, path), windows ? 'junction' : 'dir')
}
