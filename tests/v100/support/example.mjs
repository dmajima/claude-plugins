// 検証用の example（tests/fixtures/example）を、一時のリポジトリに置く。元の検体には書かない。
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { assertPassed, cli, commit, copyFiles, editJson, git, has, initialize, repository, write } from './repo.mjs'

const fixture = join(repository, 'tests/fixtures/example')
export const core = (name = 'example') => `sources/${name}/core`
export const targetsFile = (name = 'example') => `sources/${name}/targets.json`
export const adapter = (target, name = 'example') => `client-adapters/${target}/${name}`
export const output = (target, name = 'example') => `distributions/${target}/${name}`
export const ledgerFile = (name = 'example') => `docs/releases/${name}.json`
export const mapFile = (name = 'example') => `docs/maps/${name}.json`

// 別の名前で置くときは、パス・JSON の名前・本文の呼び名を合わせて変える。
export function placeExample(root, name = 'example') {
  const renamed = (path, data) => {
    const next = path.replace(/(^|\/)example(?=\/)/, `$1${name}`)
    if (name === 'example' || !/\.(md|json|mjs)$/.test(path)) return [next, data]
    const text = data.toString('utf8').replace(/"name": "example"/g, `"name": "${name}"`).replace(/\bexample(?=[:@])/g, name)
    return [next, Buffer.from(text)]
  }
  copyFiles(join(fixture, 'sources'), join(root, 'sources'), renamed)
  copyFiles(join(fixture, 'client-adapters'), join(root, 'client-adapters'), renamed)
  // 検体の MCP サーバーと検査の部品は別の担当が書く。まだ無いときだけ、最小の代わりを置く。
  const scripts = `${core(name)}/scripts`
  if (!has(root, `${scripts}/serve.mjs`)) write(root, `${scripts}/serve.mjs`, "process.stdin.resume()\n")
  if (!has(root, `${scripts}/lib/checks.mjs`)) write(root, `${scripts}/lib/checks.mjs`, "export const inspectTree = () => ({ status: 'ok', count: 0, findings: [] })\n")
}

export function placeShared(root, item = 'launch') {
  const from = join(repository, 'sources/_shared', item)
  if (!existsSync(from)) throw Error(`共有の正本が無い: ${item}`)
  copyFiles(from, join(root, 'sources/_shared', item), (path, data) => [/(^|\/)(tests?\/|[^/]+\.test\.mjs$)/.test(path) ? null : path, data])
}

// 正本だけを持つリポジトリ。main に 1 件のコミットがある。
export async function sourceRepository(root) {
  initialize(root)
  write(root, 'README.md', '# 検体のマーケットプレイス\n')
  placeShared(root)
  placeExample(root)
  commit(root)
}

export const pendingReason = '試験のための承認待ち'

// 配布物・対応表・台帳を持ち、検査に合格するリポジトリ。main にコミットし、作業用の枝に移る。
export async function builtRepository(root) {
  await sourceRepository(root)
  await release(root, 'example')
}

export async function release(root, name) {
  assertPassed(await cli(root, ['build', '--name', name, '--apply']), '検体の生成')
  assertPassed(await cli(root, ['record', '--name', name, '--type', 'pending', '--from-validate', '--reason', pendingReason, '--at', '2026-12-26', '--apply']), '検体の承認待ち')
  // ルートの README の、対応する版と制限の表も、正本に合わせておく。
  assertPassed(await cli(root, ['sync-readme', '--name', name, '--target', 'portable', '--apply']), '検体の README')
  commit(root, `${name} の配布物`)
  if (git(root, 'branch', '--show-current') === 'main') git(root, 'checkout', '-q', '-b', 'work')
}

export const setVersion = (root, version, name = 'example') => editJson(root, `${core(name)}/plugin.json`, data => { data.version = version })
export const events = (root, name = 'example') => JSON.parse(git(root, 'show', `HEAD:${ledgerFile(name)}`)).events

// --- 足す Skill ----------------------------------------------------------------------------------------------

export const skillText = ({ name, description = '検体の Skill。試験のときに使う。', extra = [], body = '# 検体\n\n本文。\n' }) =>
  ['---', `name: ${name}`, `description: ${description}`, ...extra, '---', '', body].join('\n')

// Skill を 1 つ足し、指定した分類で targets.json に載せる。既定は全ての配布先で必須。
export function placeSkill(root, skill, options = {}, classes = {}, name = 'example') {
  const { folder = skill, files = {}, listed = true, ...rest } = options
  write(root, `${core(name)}/skills/${folder}/SKILL.md`, options.text ?? skillText({ name: skill, ...rest }))
  write(root, `${core(name)}/skills/${folder}/README.md`, `# ${folder}\n`)
  for (const [path, content] of Object.entries(files)) write(root, `${core(name)}/skills/${folder}/${path}`, content)
  if (!listed) return
  editJson(root, targetsFile(name), data => {
    data.skills.push(folder)
    for (const [target, entry] of Object.entries(data.targets)) {
      const group = classes[target] ?? 'required'
      if (group === 'unsupported') entry.unsupported = { ...entry.unsupported, [`skill:${folder}`]: '試験のため' }
      else entry[group] = [...(entry[group] ?? []), `skill:${folder}`]
    }
  })
}
