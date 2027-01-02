// Re-install only already enabled plugin IDs via the native CLI. Never remove a plugin.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, lstatSync, realpathSync } from 'node:fs'
import { join, relative, resolve, sep } from 'node:path'
import { parseArgs } from 'node:util'
import { fileURLToPath } from 'node:url'
import { homedir } from 'node:os'
import { area, openProject, refuseNested } from '../../../../scripts/_shared/work/repository.mjs'
import { git, repositoryAbove } from '../../../../scripts/lib/git.mjs'

function check(value) {
  if (!value) throw Error('Invalid scope, selection or inventory')
}

const valid = key => typeof key === 'string' && /^[a-zA-Z0-9]([a-zA-Z0-9._-]{0,62}[a-zA-Z0-9])?$/.test(key)
// Windows は、場所を書かない命令を、作業ディレクトリから先に探す。開いた案件に置かれた codex.exe を動かさないよう、それを止める。
// 作業ディレクトリは変えない。案件の設定で無効にしたプラグインを、codex が有効と答えるようになるため。
process.env.NoDefaultCurrentDirectoryInExePath = '1'
const cli = (...args) => JSON.parse(execFileSync('codex', ['plugin', ...args, '--json'], {
  encoding: 'utf8', timeout: 60000, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 16 * 1024 * 1024
}))

// 設定フォルダに、git add で入るものがあるか、これから入り得るか。フォルダの答えだけでは、<フォルダ>/* と書いて中の一部だけ
// 取り消した除外を見落とす。まだ無いことのある認証情報・セッションの記録は、名前で尋ねる。今あるものは、道具が増やすものも
// 見落とさないよう、名前を決めずに数える。フォルダの中の .gitignore だけは、除外されていなくてよい。
const guarded = ['', 'auth.json', '.credentials.json', 'history.jsonl', 'sessions/x.jsonl']
const exposes = (root, profile, ignored) => !ignored(...guarded.map(name => `${profile}/${name}`)) ||
  git(root, 'ls-files', '--others', '--exclude-standard', '-z', '--', profile).split('\0').some(path => path && path !== `${profile}/.gitignore`)

// 案件の中に分けて置いた設定フォルダは、認証情報（auth.json）とセッションの記録を持ち得る。追跡済みのファイル・リンク・入れ子の
// リポジトリに加えて、除外の設定に入っていないだけでも止める。確かめて続ける形にはしない。
function confineProfile(root, home) {
  const folders = relative(join(resolve(root), area), home).split(sep).filter(Boolean)
  const profile = [area, ...folders].join('/')
  const { files, ignored } = openProject(root, 'plugins')
  for (let depth = 1; depth <= folders.length; depth++) refuseNested(files, [area, ...folders.slice(0, depth)].join('/'))
  if (exposes(resolve(root), profile, ignored)) {
    throw Object.assign(Error('案件の中の設定フォルダに、Git の除外の設定に入っていないものがある。認証情報を持ち得るので、続けない'), { reason: 'NOT_IGNORED' })
  }
}

// 設定フォルダが、Git の管理下にある作業領域の中なら、確かめるときのルート。作業領域の中でないか、Git の外なら undefined。
// リポジトリのルートでない場所の作業領域には、除外の設定（/.agent/.local/）が届かない。その場所を返し、共有の検査に
// NOT_GIT_ROOT で止めさせる。
function projectOf(home) {
  const names = home.split(sep)
  const [outer, inner] = area.split('/')
  const same = (name, known) => (process.platform === 'win32' ? name?.toLowerCase() : name) === known
  const at = names.findLastIndex((name, i) => same(name, outer) && same(names[i + 1], inner))
  if (at < 0) return undefined
  const nearest = resolve(names.slice(0, at).join(sep) + sep)
  const top = repositoryAbove(nearest)
  return top !== undefined && relative(join(top, area), home).startsWith('..') ? nearest : top
}
const actual = path => { try { return realpathSync.native(path) } catch { return path } }

export function run(argv, command = cli) {
  const { values: args, tokens } = parseArgs({ args: argv, tokens: true, options: {
    target: { type: 'string' }, root: { type: 'string' }, apply: { type: 'string' },
    'dry-run': { type: 'boolean' }, marketplace: { type: 'string' }, plugin: { type: 'string' }
  } })
  check(tokens.length === new Set(tokens.map(t => t.name)).size)
  check(['all', 'current-project'].includes(args.target))
  check(!(args.apply && args['dry-run']) && (args.marketplace === undefined || valid(args.marketplace)))
  check(args.plugin === undefined || (valid(args.plugin) && valid(args.marketplace)))
  const home = resolve(process.env.CODEX_HOME || join(homedir(), '.codex'))
  if (args.target === 'current-project') {
    // A global installation cannot be narrowed to the current project by filtering IDs.
    check(args.root && process.env.CODEX_HOME && home.startsWith(join(resolve(args.root), area) + sep))
    confineProfile(args.root, home)
    check(lstatSync(home).isDirectory() && realpathSync.native(home) === home)
  } else {
    check(args.root === undefined)
    // 分けて置いた設定フォルダを指していれば、全体の更新でも同じ条件で確かめる。リンクなどの別名で指していても、行き先で確かめる。
    for (const place of new Set([home, actual(home)])) {
      const root = projectOf(place)
      if (root !== undefined) confineProfile(root, place)
    }
  }
  const market = command('marketplace', 'list').marketplaces
  check(Array.isArray(market) && market.every(m => valid(m.name)))
  const names = market.map(m => m.name).sort()
  check(new Set(names).size === names.length && (!args.marketplace || names.includes(args.marketplace)))
  const options = args.marketplace ? ['--marketplace', args.marketplace] : []
  const inventory = () => command('list', ...options).installed
  const entries = inventory()
  check(Array.isArray(entries))
  const plugins = [], skipped = [], sources = []
  for (const p of entries) {
    const m = p.marketplaceName
    check(valid(p.name) && valid(m) && p.pluginId === p.name + '@' + m)
    if ((args.marketplace && m !== args.marketplace) || (args.plugin && p.name !== args.plugin)) continue
    if (p.enabled !== true || p.installed !== true || !names.includes(m)) { skipped.push(p.pluginId); continue }
    check(typeof p.version === 'string' && /^[\w.+-]{1,100}$/.test(p.version))
    plugins.push({ id: p.pluginId, version: p.version })
    sources.push([m, p.marketplaceSource])
  }
  check(!args.plugin || plugins.length === 1)
  const deadline = Date.now() + 30 * 60_000
  const upgrade = args.target === 'all' && !args.plugin ? (args.marketplace ? [args.marketplace] : names) : []
  const plan = { target: args.target, upgrade, plugins, skipped }
  const digest = createHash('sha256').update(JSON.stringify([home, market, sources, plan])).digest('hex')
  if (args.apply === undefined) return { ...plan, digest, dryRun: true }
  check(args.apply === digest)
  const failed = new Map(), result = []
  // Native upgrade only refreshes Git marketplaces. Never modify a local marketplace checkout.
  for (const m of upgrade) {
    if (Date.now() >= deadline) { result.push({ id: m, status: 'Skipped' }); continue }
    if (sources.some(([key, s]) => key === m && s?.sourceType === 'local')) {
      result.push({ id: m, status: 'Local' })
      continue
    }
    try {
      command('marketplace', 'upgrade', m)
      result.push({ id: m, status: 'Refreshed' })
    } catch {
      failed.set(m, 3)
      result.push({ id: m, status: 'Failed' })
    }
  }
  for (const { id } of plugins) {
    const m = id.split('@')[1]
    if (Date.now() >= deadline || (failed.get(m) || 0) >= 3) { result.push({ id, status: 'Skipped' }); continue }
    try {
      check(inventory().some(p => p.pluginId === id && p.installed === true && p.enabled === true))
      const installed = command('add', id)
      check(installed.pluginId === id && typeof installed.version === 'string' && /^[\w.+-]{1,100}$/.test(installed.version))
      const after = inventory().find(p => p.pluginId === id)
      check(after?.enabled && after.version === installed.version)
      result.push({ id, status: 'Verified', version: installed.version })
    } catch {
      failed.set(m, (failed.get(m) || 0) + 1)
      result.push({ id, status: 'Failed' })
    }
  }
  return { ...plan, dryRun: false, result }
}

// 置き場所がリンクを通ると、起こされたときの綴りと、このファイルの実際のパスが違う。
if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try {
    const report = run(process.argv.slice(2))
    console.log(JSON.stringify(report))
    if (report.result?.some(r => r.status === 'Failed')) process.exitCode = 2
  } catch (error) {
    // 理由コードは、作業 ID と進捗の手順の 5 節と、ホスト別の補足で引ける。CLI の出力は出さない。
    console.error(error.reason ? `${error.reason}: ${error.message}` : 'Check the installed Codex CLI, project profile, target or preview digest.')
    process.exitCode = 1
  }
}
