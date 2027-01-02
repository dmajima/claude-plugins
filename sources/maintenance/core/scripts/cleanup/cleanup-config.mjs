// An explicit, project-local policy for cleanup previews. No implicit settings discovery.
import { createHash, randomUUID } from 'node:crypto'
import { existsSync, lstatSync, readFileSync, realpathSync, renameSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { fileURLToPath } from 'node:url'
import { openProject, refuseNested } from '../_shared/work/repository.mjs'
import { openStore } from '../_shared/work/storage.mjs'
import { repositoryAbove } from '../lib/git.mjs'
import { locked } from '../lib/lock.mjs'

function check(value) { if (!value) throw Error('Invalid project, policy or arguments') }
const defaults = { days: 30, 'keep-recent': 0, 'active-session-minutes': 5 }
const keys = Object.keys(defaults)
const folder = '.agent/.local' // 案件のルートからの相対
const store = `${folder}/cleanup-config.json`

function validate(policy) {
  check(Object.keys(policy).length === keys.length)
  for (const k of keys) check(Number.isInteger(policy[k]) && policy[k] >= 0 && policy[k] <= 99999999)
  check(policy['active-session-minutes'] >= 5)
  return policy
}

function location(root) {
  let path = root
  for (const part of ['', ...store.split('/')]) {
    path = join(path, part)
    const s = lstatSync(path, { throwIfNoEntry: false })
    if (part === 'cleanup-config.json' && !s) return { path, policy: defaults }
    check(s && !s.isSymbolicLink() && realpathSync.native(path) === path)
    if (part === 'cleanup-config.json') {
      check(s.isFile() && s.nlink === 1 && s.size < 2048)
      return { path, policy: validate(JSON.parse(readFileSync(path, 'utf8'))) }
    }
    check(s.isDirectory())
  }
}

export function configure(argv) {
  const settings = Object.fromEntries(keys.map(k => ['set-' + k, { type: 'string' }]))
  const { values: a, tokens } = parseArgs({ args: argv, tokens: true, options: {
    root: { type: 'string' }, show: { type: 'boolean' }, reset: { type: 'boolean' }, apply: { type: 'string' },
    gitignore: { type: 'string' }, ...settings
  } })
  check(a.root && tokens.length === Object.keys(a).length)
  check(a.gitignore === undefined || ['add', 'skip'].includes(a.gitignore))
  const root = resolve(a.root)
  // ルートであること、経路のリンク、入れ子のリポジトリ、追跡済みのファイルで止める条件は、作業 ID の手順と同じ。
  // 除外の設定に入っていないだけなら止めず、ignored で返す。置くのは閾値の数値だけで、利用者に尋ねるのは Skill の側。
  // Git の外には、追跡も除外の設定も無いので、途中に別のリポジトリが無いことだけを、同じ部品で確かめて続ける。
  const project = repositoryAbove(root) === undefined ? null : openProject(root, 'work')
  if (!project) {
    check(realpathSync.native(root) === root)
    for (const part of ['.agent', folder, `${folder}/work`]) refuseNested(openStore(root), part)
  }
  const ignored = () => project && project.ignored(`${folder}/`, store)
  const { path, policy } = location(root)
  const changes = keys.filter(k => 'set-' + k in a)
  check([a.show, a.reset, changes.length].filter(Boolean).length === 1)
  if (a.show) {
    check(a.apply === undefined && a.gitignore === undefined)
    return { policy, ignored: ignored() }
  }
  const next = a.reset ? defaults : { ...policy }
  for (const k of changes) {
    check(/^(0|[1-9]\d{0,7})$/.test(a['set-' + k]))
    next[k] = Number(a['set-' + k])
  }
  validate(next)
  const digest = createHash('sha256').update(JSON.stringify([path, policy, next])).digest('hex')
  const append = apply => project && a.gitignore === 'add' ? project.addIgnoreLine(apply) : null
  if (a.apply === undefined) {
    return { dryRun: true, policy, next, digest, ignored: ignored(), gitignoreAppend: append(false) }
  }
  check(digest === a.apply)
  return locked(path + '.lock', store + '.lock', () => {
    check(JSON.stringify(location(root).policy) === JSON.stringify(policy))
    const gitignoreAppend = append(true)
    const temp = path + '.' + randomUUID() + '.tmp'
    writeFileSync(temp, JSON.stringify(next, null, 2) + '\n', { flag: 'wx', mode: 0o600 })
    renameSync(temp, path)
    return { dryRun: false, policy: next, ignored: ignored(), gitignoreAppend }
  })
}

// 置き場所がリンクを通ると、起こされたときの綴りと、このファイルの実際のパスが違う。
if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try { console.log(JSON.stringify(configure(process.argv.slice(2)))) }
  catch (error) {
    // 理由コードは、共有の検査のものなら作業 ID と進捗の手順の 5 節で、LOCKED なら整理の手順で引ける。
    console.error(error.reason ? `${error.reason}: ${error.message}` : 'Check project, threshold values and preview digest.')
    process.exitCode = 1
  }
}
