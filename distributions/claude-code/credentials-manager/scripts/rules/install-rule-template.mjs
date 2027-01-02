// 認証情報の取り扱いの規則のひな形を、Claude Code の規則の置き場へ、まだ無いときだけ置く。
// 利用者が、置く先を決めて頼んだときにだけ動かす。フックからは動かさない。
//   node install-rule-template.mjs --apply user
//   node install-rule-template.mjs --apply project [--project <プロジェクトのルート>]
// プロジェクトのルートは、既にあるフォルダだけ。相対で書くと、動かした場所から決まる。
// 置く先は、user が設定ディレクトリ（CLAUDE_CONFIG_DIR、無ければホームの .claude）、project がプロジェクトの .claude の、どちらも rules/security/。
import { constants, copyFileSync, lstatSync, mkdirSync } from 'node:fs'
import { dirname, isAbsolute, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const name = 'credentials-management.md'
const template = fileURLToPath(new URL(`../../references/templates/rules/security/${name}`, import.meta.url))
const usage = '使い方: node install-rule-template.mjs --apply user\n        node install-rule-template.mjs --apply project [--project <プロジェクトのルート>]'

const kindOf = path => lstatSync(path, { throwIfNoEntry: false })
const isLink = path => kindOf(path)?.isSymbolicLink() ?? false

class Stop extends Error {
  constructor(message, exitCode = 1) { super(message); this.exitCode = exitCode }
}

function settingsOf([apply, scope, option, given, ...rest]) {
  const place = scope === 'project' && option === '--project' && given ? given : undefined
  if (apply !== '--apply' || !['user', 'project'].includes(scope) || rest.length || (option !== undefined && !place)) throw new Stop(usage, 2)
  const { CLAUDE_CONFIG_DIR: config, CLAUDE_PROJECT_DIR: project, USERPROFILE: profile, HOME: home } = process.env
  const base = scope === 'user' ? config || profile || home : place ? resolve(place) : project
  if (!base) throw new Stop(scope === 'user' ? '設定ディレクトリの場所が分かりません。CLAUDE_CONFIG_DIR で指定してください。' : 'プロジェクトの場所が分かりません。--project <プロジェクトのルート> で指定してください。')
  if (!isAbsolute(base) || base.split(/[\\/]/).includes('..')) throw Error('場所の書き方')
  if (scope === 'project' && isLink(base)) throw new Stop(`プロジェクトの場所がリンクです。リンクの先の、実際の場所を指定してください: ${base}`)
  // 書き間違えた場所に、新しいフォルダを作らない。
  if (scope === 'project' && !kindOf(base)?.isDirectory()) throw new Stop(`プロジェクトのフォルダが無いか、フォルダではありません: ${base}`)
  return [scope, scope === 'user' && config ? base : join(base, '.claude')]
}

function install(folder) {
  const target = join(folder, name)
  // 上の階層のどれかがリンクなら、指定と違う場所に書くことになる。
  for (let path = folder; dirname(path) !== path; path = dirname(path)) if (isLink(path)) throw Error('リンクを通る')
  if (isLink(target) || !kindOf(template)?.isFile()) throw Error('リンクか、ひな形が無い')
  if (kindOf(target)) return [target, false]
  mkdirSync(folder, { recursive: true })
  copyFileSync(template, target, constants.COPYFILE_EXCL)
  return [target, true]
}

try {
  const [scope, settings] = settingsOf(process.argv.slice(2))
  const [target, written] = install(join(settings, 'rules', 'security'))
  console.log(written ? `${scope} 向けに、ルール ${name} を ${target} に配置しました。保管先と操作の明示が必要です。通知だけで認証情報を探索・保存・適用しないでください。` : `既にあるので、変えていません: ${target}`)
} catch (error) {
  console.error(error instanceof Stop ? error.message : 'ルールを配置できませんでした。配置先と権限を確認してください。')
  process.exitCode = error.exitCode ?? 1
}
