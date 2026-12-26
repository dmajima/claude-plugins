// SKILL.md を Agent Skills 仕様で読む。名前は、設計書 3 章のとおり ASCII に限る。
import { parseYaml, untypedKey } from './yaml.mjs'

const fields = ['name', 'description', 'license', 'compatibility', 'metadata', 'allowed-tools']
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value)
// 長さは文字（符号位置）で数える。絵文字も 1 文字になる。
const count = text => Array.from(text).length

function split(text) {
  const lines = text.split(/(?<=\r\n|\n|\r(?!\n))/)
  const mark = /^---[ \t]*(?:\r\n|\n|\r|$)/
  if (!mark.test(lines[0])) return { problem: 'frontmatter が無い。1 行目に --- を書く' }
  const end = lines.findIndex((line, index) => index > 0 && mark.test(line))
  if (end < 0) return { problem: 'frontmatter が --- で閉じていない' }
  return { header: lines.slice(1, end).join(''), body: lines.slice(end + 1).join('') }
}

// issues の pointer は、frontmatter の中の場所。
export function readSkill(text, directoryName) {
  const issues = []
  const add = (level, code, pointer, message) => { issues.push({ level, code, pointer, message }) }
  const { problem, header, body } = split(text)
  if (problem) {
    add('error', 'skill-frontmatter-invalid', '', problem)
    return { issues }
  }
  let frontmatter
  try { frontmatter = parseYaml(header) } catch (error) {
    add('error', 'skill-frontmatter-invalid', '', `frontmatter を YAML として読めない（${error.message}）`)
    return { issues }
  }
  if (!isObject(frontmatter)) {
    add('error', 'skill-frontmatter-invalid', '', 'frontmatter が「キー: 値」の対応でない')
    return { issues }
  }

  const { name, description, license, compatibility, metadata } = frontmatter
  const has = field => Object.hasOwn(frontmatter, field)
  if (typeof name !== 'string' || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name) || name.length > 64) {
    add('error', 'skill-name-invalid', '/name', 'name は 1〜64 文字の小文字の英数字とハイフンにする。両端のハイフンと、続くハイフンは使えない')
  } else if (name !== directoryName) add('error', 'skill-name-mismatch', '/name', 'name が親ディレクトリ名と違う')
  if (typeof description !== 'string' || !description.trim() || count(description) > 1024) {
    add('error', 'skill-description-invalid', '/description', 'description は 1〜1024 文字の文字列にする')
  }
  if (has('license') && typeof license !== 'string') add('error', 'skill-license-invalid', '/license', 'license は文字列にする')
  if (has('compatibility') && (typeof compatibility !== 'string' || !compatibility.trim() || count(compatibility) > 500)) {
    add('error', 'skill-compatibility-invalid', '/compatibility', 'compatibility は 1〜500 文字の文字列にする')
  }
  if (has('metadata') && (!isObject(metadata) || metadata[untypedKey] || Object.values(metadata).some(value => typeof value !== 'string'))) {
    add('error', 'skill-metadata-invalid', '/metadata', 'metadata は文字列どうしの対応にする。数値や真偽値は引用符で囲む')
  }
  // 実験的な項目で、対応は実装ごとに違ってよいとされている。形の違いで Skill を除かずに、報告だけする。
  if (has('allowed-tools') && typeof frontmatter['allowed-tools'] !== 'string') {
    add('warning', 'skill-allowed-tools-form', '/allowed-tools', 'allowed-tools が、仕様の形（空白区切りの文字列）でない')
  }
  for (const field of Object.keys(frontmatter)) {
    if (!fields.includes(field)) add('warning', 'skill-unknown-field', '/' + field, 'Agent Skills 仕様に無い項目')
  }
  return { issues, frontmatter, body }
}
