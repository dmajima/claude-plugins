// 作業ツリーの検査の本体。MCP サーバー（scripts/serve.mjs）と、Skill のスクリプト（skills/inspect/scripts/inspect.mjs）が使う。
// 読むだけで、書かない。リンクはたどらず、通常のファイルとディレクトリだけを認める。指定された場所の外を読まないためである。
// 理由コードの意味と対処は、skills/inspect/references/checks.md にある。
import { lstatSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

// Windows では、ドライブ文字から書いた絶対パスだけを受ける。\\ホスト\共有 を開くと、相手に認証情報が渡り得る。
const absolute = process.platform === 'win32' ? /^[A-Za-z]:[\\/]/ : /^\//
const manifestLimit = 1024 * 1024

// 名前は大小文字まで一致するものだけを見る。lstat は、リンクをファイルにもディレクトリにも数えない。
const find = (directory, name) => readdirSync(directory).includes(name) ? lstatSync(join(directory, name)) : null

function checkManifest(directory, add) {
  const entry = find(directory, 'plugin.json')
  if (!entry) return add('MANIFEST_MISSING', 'plugin.json')
  let manifest = null
  if (entry.isFile() && entry.size <= manifestLimit) {
    try { manifest = JSON.parse(readFileSync(join(directory, 'plugin.json'), 'utf8')) } catch { /* 下で報告する */ }
  }
  if (manifest === null || typeof manifest !== 'object' || Array.isArray(manifest)) return add('MANIFEST_INVALID', 'plugin.json')
  if (typeof manifest.version !== 'string' || !/^(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}$/.test(manifest.version)) add('VERSION_INVALID', 'plugin.json')
}

function checkSkills(directory, add) {
  const entry = find(directory, 'skills')
  if (!entry) return
  if (!entry.isDirectory()) return add('SKILL_FILE_MISSING', 'skills')
  const skills = join(directory, 'skills')
  for (const name of readdirSync(skills).sort()) {
    const child = lstatSync(join(skills, name))
    if (child.isFile()) continue
    if (!child.isDirectory() || !find(join(skills, name), 'SKILL.md')?.isFile()) add('SKILL_FILE_MISSING', `skills/${name}`)
  }
}

// { status, count, findings: [{ code, path }] } を返す。path は directory からの相対パスで、区切りは /。
// 調べられなかったときは status を error にし、理由を reason に入れる。
export function inspectTree(directory) {
  const failed = reason => ({ status: 'error', count: 0, findings: [], reason })
  if (typeof directory !== 'string' || !absolute.test(directory) || directory.includes('\0')) return failed('TARGET_INVALID')
  const findings = []
  const add = (code, path) => { findings.push({ code, path }) }
  try {
    checkManifest(directory, add)
    checkSkills(directory, add)
  } catch (error) {
    return failed(['ENOENT', 'ENOTDIR'].includes(error.code) ? 'TARGET_NOT_FOUND' : 'TARGET_UNREADABLE')
  }
  return { status: findings.length ? 'finding' : 'ok', count: findings.length, findings }
}
