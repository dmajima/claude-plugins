// 作業用の Python 環境を作る・消す前に、置き場が正しい作業フォルダであることを確かめる。
// 対象のプロジェクトを、プラグインの導入先から推測しない。
// 同じ内容を sources/_shared/venv/ と extension-toolkit の scripts/setup/ に置く。直すときは両方を直す。
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const scripts = dirname(fileURLToPath(import.meta.url))
// 使うプラグインの名前と依存の一覧は、このスクリプトを含む配布物のルートから求める。
const [home, plugin] = (() => {
  for (let dir = scripts; dir !== dirname(dir); dir = dirname(dir)) for (const file of ['plugin.json', '.claude-plugin/plugin.json']) {
    if (!existsSync(join(dir, file))) continue
    const { name } = JSON.parse(readFileSync(join(dir, file), 'utf8'))
    if (typeof name === 'string' && /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(name)) return [dir, name]
  }
  return [scripts, null]
})()
// Windows は、起こす側の作業ディレクトリの実行ファイルを PATH より先に探す。開いたリポジトリを作業ディレクトリにしない。
process.env.NoDefaultCurrentDirectoryInExePath = '1'

// 呼び出し元が環境変数で渡した Git の設定のうち、信頼するリポジトリの指定（safe.directory）だけを引き継ぐ。隔離したアカウントで
// 命令を動かすホスト（Codex の Windows など）は、所有者の違うリポジトリを、この形で使えるようにする。ほかの設定は、命令を動かしたり、
// 除外の答えを変えたりできるので、引き継がない。
function trustedRepositories(given) {
  const count = /^\d{1,3}$/.test(given.GIT_CONFIG_COUNT ?? '') ? Number(given.GIT_CONFIG_COUNT) : 0
  const values = Array.from({ length: count }, (_, i) => [given[`GIT_CONFIG_KEY_${i}`], given[`GIT_CONFIG_VALUE_${i}`]])
    .filter(([key, value]) => key?.toLowerCase() === 'safe.directory' && value !== undefined)
  return values.length ? Object.fromEntries([['GIT_CONFIG_COUNT', String(values.length)],
    ...values.flatMap(([key, value], i) => [[`GIT_CONFIG_KEY_${i}`, key], [`GIT_CONFIG_VALUE_${i}`, value]])]) : {}
}

// 作業 ID は yyyyMMdd_nn_作業内容。暦に無い日付と、00 の番号は受けない。
function taskId(name) {
  const [, year, month, day] = /^(\d{4})(\d{2})(\d{2})_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.exec(name) ?? []
  if (!year || name.endsWith('.') || name !== name.normalize('NFC')) return false
  const date = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day)))
  return date.getUTCMonth() === Number(month) - 1 && date.getUTCDate() === Number(day)
}

// 作業 ID を採れないリポジトリで、work.mjs の folder が作るフォルダ。記録（progress.md）は無い。
const unrecorded = name => /^no-id-[a-z0-9]+$/.test(name)

// 委譲されたプラグインの環境（<作業先>/workspace/<プラグイン名>/workspace）か。
const isScoped = workspace => basename(dirname(workspace)) === plugin && basename(resolve(workspace, '../..')) === 'workspace'
// 作業先から環境までの、途中のフォルダ。まだ無くてよいが、あればリンクでないこと。
const placesOf = (workspace, top) => [...(isScoped(workspace) ? [join(top, 'workspace'), dirname(workspace)] : []), workspace, join(workspace, '.venv')]

// Git の外で、利用者が指定したフォルダを作業先にする場合の確かめ。作業 ID と進捗は無い。
function verifyOutside(workspace, stop) {
  const folder = isScoped(workspace) ? resolve(workspace, '../../..') : dirname(workspace)
  if (basename(workspace) !== 'workspace') stop('<指定したフォルダ>/workspace でない')
  if (dirname(folder) === folder) stop('ドライブかファイルシステムの直下は使わない。場所の変数が空になっていないかを確かめる')
  const given = lstatSync(folder, { throwIfNoEntry: false })
  if (!given) stop('指定したフォルダが無い')
  if (given.isSymbolicLink() || realpathSync.native(folder) !== folder) stop('リンクか別の綴りを通っている')
  if (!given.isDirectory()) stop('指定したものがフォルダでない')
  // 作業先そのものと、途中のフォルダも見る。どれかがリポジトリなら、外ではない。
  for (let dir = workspace; ; dir = dirname(dir)) {
    if (lstatSync(join(dir, '.git'), { throwIfNoEntry: false })) stop('Git の管理下にある。work.mjs の folder が作ったフォルダ（no-id-…）なら、--outside-git を外す。ほかは、作業 ID を採るか、Git の管理下にないフォルダを使う')
    if (dirname(dir) === dir) break
  }
  const venv = join(workspace, '.venv')
  for (const path of placesOf(workspace, folder)) {
    const info = lstatSync(path, { throwIfNoEntry: false })
    if (info && (!info.isDirectory() || info.isSymbolicLink() || realpathSync.native(path) !== path)) stop('途中にリンクか、ディレクトリでないものがある')
  }
  if (existsSync(venv) && !existsSync(join(venv, 'pyvenv.cfg'))) stop('.venv が Python の環境でない')
  return { ignored: null }
}

// 正しい作業フォルダなら { ignored, kept } を返す。ignored は、.agent/.local/ が Git の除外の設定に入っているか。Git の外では null。kept は、
// .gitignore を変えずに続けると決まっているか（記録の無いフォルダ）。
function verify(input, outside = false) {
  const stop = reason => { throw Error(`作業フォルダとして使えない: ${reason}`) }
  if (/(^|[\\/])\.\.([\\/]|$)/.test(input)) stop('.. を含む')
  const workspace = resolve(input)
  if (outside) return verifyOutside(workspace, stop)
  // 委譲されたプラグインは、同じ作業の workspace/<プラグイン名>/workspace に、自分の環境を持てる。
  const task = isScoped(workspace) ? resolve(workspace, '../../..') : dirname(workspace)
  const root = resolve(task, '../../../..')
  if (basename(workspace) !== 'workspace' || dirname(task) !== join(root, '.agent/.local/work') || !(taskId(basename(task)) || unrecorded(basename(task)))) stop('.agent/.local/work/<作業 ID>/workspace でない。Git の管理下にないフォルダを使うときは、--outside-git を付ける')
  if (!existsSync(task)) stop('作業フォルダが無い')
  if (realpathSync.native(task) !== task) stop('リンクか別の綴りを通っている')
  const regular = file => {
    const info = lstatSync(file, { throwIfNoEntry: false })
    return info?.isFile() && info.nlink === 1 && realpathSync.native(file) === file
  }
  if (!unrecorded(basename(task)) && !regular(join(task, 'progress.md'))) stop('progress.md が無いか、通常のファイルでない')
  const venv = join(workspace, '.venv')
  for (const path of placesOf(workspace, task)) {
    const info = lstatSync(path, { throwIfNoEntry: false })
    if (info && (!info.isDirectory() || info.isSymbolicLink() || realpathSync.native(path) !== path)) stop('途中にリンクか、ディレクトリでないものがある')
  }
  if (existsSync(venv) && !regular(join(venv, 'pyvenv.cfg'))) stop('.venv が Python の環境でない')

  // 足りないものを、案件の設定が決める取得先へ取りに行かせない。
  const env = { ...Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key))), ...trustedRepositories(process.env), LC_ALL: 'C', GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' }
  const git = (...args) => {
    const { error, status, stdout, stderr } = spawnSync('git', ['--no-optional-locks', '-C', root, '-c', 'core.fsmonitor=false', ...args], { cwd: scripts, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'], encoding: 'utf8', timeout: 30000 })
    if (error) throw error
    // 索引や木を読み切れないと、git は誤りを書き、足りない一覧を返したまま 0 で終わることがある。答えとして扱わない。
    const complaint = /^(?:error|fatal|BUG): .*/m.exec(stderr)?.[0]
    if (status || complaint) throw Object.assign(Error(`git ${args[0]} が失敗した: ${complaint ?? stderr.trim()}`), { status: complaint ? null : status })
    return stdout.trim()
  }
  for (let dir = root; ; dir = dirname(dir)) {
    if (lstatSync(join(dir, '.git'), { throwIfNoEntry: false })) {
      if (dir !== root || realpathSync.native(git('rev-parse', '--show-toplevel')) !== root) stop('Git のルートの直下でない')
      // 大小文字の違う名前と、Windows の短い名前（AGENT~1 など）は、同じディレクトリに取り出される。
      const tracked = git('ls-files', '-z', '--', ':(icase).agent', ':(icase)ag*~*').split('\0')
      if (tracked.some(name => /^\.agent$|^(?:\.agent|ag[^/]*~\d+)\/(?:\.local|lo[^/]*~\d+)(?:\/|$)/i.test(name))) stop('.agent/.local/ に、Git が追跡しているファイルがある')
      // 作業領域の一部だけ除外を取り消した案件があるので、作業フォルダと、これから書くファイルの両方を尋ねる。答えは、除外されている場所の一覧。
      const place = `.agent/.local/work/${basename(task)}/`
      const kept = unrecorded(basename(task))
      try { return { kept, ignored: git('check-ignore', '--no-index', '--', place, place + 'workspace/x').split('\n').length === 2 } } catch (error) {
        if (error.status !== 1) stop('Git の除外の設定を確かめられない') // 1 は「どれも除外されていない」、ほかは失敗
        return { kept, ignored: false }
      }
    }
    if (dirname(dir) === dir) return { ignored: null }
  }
}

const usage = `使い方: node check-workspace.mjs <workspace> [--outside-git]
        node check-workspace.mjs setup -WorkDir <workspace> [-RequirementsPath <file>] [-MinPythonVersion X.Y] [--install-existing | --no-packages] [--outside-git]
        node check-workspace.mjs teardown -WorkDir <workspace> [--apply] [--outside-git]`

function options(setup, args) {
  const names = { '-WorkDir': 'work', '--work-dir': 'work', ...(setup && { '-RequirementsPath': 'requirements', '--requirements-path': 'requirements', '-MinPythonVersion': 'minimum', '--min-python-version': 'minimum' }) }
  const flags = { ...(setup ? { '--install-existing': 'install', '--no-packages': 'bare' } : { '--apply': 'apply' }), '--outside-git': 'outside' }
  const order = setup ? ['work', 'requirements', 'minimum'] : ['work']
  const found = {}
  const wrong = () => { throw Object.assign(Error(usage), { exitCode: 2 }) }
  const set = (key, value) => { if (!value || value.startsWith('-') || found[key]) wrong(); found[key] = value }
  while (args.length) {
    const key = args.shift()
    if (names[key]) set(names[key], args.shift())
    else if (flags[key]) found[flags[key]] = true
    else set(order.find(name => !found[name]) ?? wrong(), key)
  }
  if (!found.work || (found.minimum && !/^\d+\.\d+(?:\.\d+)?$/.test(found.minimum)) || (found.bare && (found.install || found.requirements))) wrong()
  return found
}

function main([action, ...args]) {
  if (!['setup', 'teardown'].includes(action)) {
    const outside = args.length === 1 && args[0] === '--outside-git'
    if (!action || action.startsWith('-') || args.length && !outside) throw Object.assign(Error(usage), { exitCode: 2 })
    return report(verify(action, outside))
  }
  if (!plugin) throw Error('プラグインの名前が分からない。配布物の中のスクリプトを使う')
  const setup = action === 'setup'
  const given = options(setup, args)
  const state = verify(given.work, given.outside)
  const venv = resolve(given.work, '.venv')
  // 作ったプラグインの印。ほかのプラグインや利用者の環境を、書き換えたり消したりしない。
  const marker = join(venv, '.agent-venv-owner')
  const owner = JSON.stringify([plugin, venv])
  const owned = () => {
    const info = lstatSync(marker, { throwIfNoEntry: false })
    return info?.isFile() && info.nlink === 1 && realpathSync.native(marker) === marker && readFileSync(marker, 'utf8') === owner
  }
  const existing = existsSync(venv)
  if (!setup) {
    if (!existing) console.log(`環境は無い: ${venv}`)
    else if (!given.apply) console.log(`プレビュー。--apply を付けると消す: ${venv}`)
    else {
      if (!owned()) throw Error(`このプラグインが作った環境でないので、消さない: ${venv}`)
      rmSync(venv, { recursive: true })
      console.log(`消した: ${venv}`)
    }
    return report(state)
  }
  if (existing) {
    if (!owned()) throw Error(`このプラグインが作った環境でないので、使わない。workspace/${plugin}/workspace を指定する: ${venv}`)
    if (!given.install) {
      console.log(`既にある環境を残した。依存がそろっているかを確かめてから使う: ${venv}`)
      return report(state)
    }
  }
  const requirements = resolve(given.requirements ?? join(home, 'scripts/setup/requirements.txt'))
  // --no-packages は、標準ライブラリだけを使う作業のためのもの。取得先へ接続しない。
  if (!given.bare && !lstatSync(requirements, { throwIfNoEntry: false })?.isFile()) throw Error(`依存の一覧が無い: ${requirements}`)
  if (!given.bare && !/^\s*--hash=|\s--hash=/m.test(readFileSync(requirements, 'utf8'))) console.log(`注意: 依存の一覧に、内容を確かめるための SHA-256（--hash）が無い: ${requirements}`)
  const python = join(venv, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  const run = (command, ...argv) => execFileSync(command, argv, { cwd: scripts, stdio: 'inherit' })
  let launcher = python
  if (!existing) {
    const works = name => { try { execFileSync(name, ['--version'], { cwd: scripts, stdio: 'ignore' }); return true } catch { return false } }
    launcher = [...(process.platform === 'win32' ? [] : ['python3']), 'python'].find(works)
    if (!launcher) throw Error('Python が見つからない。入れるか、PATH に加えてから、やり直す')
  }
  if (given.minimum) {
    const found = execFileSync(launcher, ['-I', '-c', 'import sys;print("%d.%d.%d" % sys.version_info[:3])'], { cwd: scripts, encoding: 'utf8' }).trim()
    const [have, need] = [found, given.minimum].map(version => version.split('.').map(Number))
    const at = need.findIndex((part, i) => part !== have[i])
    if (at >= 0 && have[at] < need[at]) throw Error(`Python ${given.minimum} 以上が要る。見つかったのは ${found}（${launcher}）`)
  }
  if (!existing) {
    mkdirSync(dirname(venv), { recursive: true })
    // 場所を先に取る。同時に起こされた 2 つ目は、作りかけの環境に触らずに止まる。
    try { mkdirSync(venv) } catch (error) { throw error.code === 'EEXIST' ? Error('ほかの準備が進んでいる。終わってから、やり直す') : error }
    run(launcher, '-I', '-m', 'venv', venv)
    verify(given.work, given.outside)
    writeFileSync(marker, owner, { flag: 'wx' })
  }
  if (!given.bare) run(python, '-I', '-m', 'pip', 'install', '--disable-pip-version-check', '-r', requirements)
  console.log(`使える${given.bare ? '（依存は入れていない）' : ''}: ${python}`)
  return report(state)
}

// 除外の設定に入っていないだけなら止めない。尋ねるのは、呼び出した手順の側。
function report({ ignored, kept }) {
  const next = kept ? '変えずに続け、未追跡のファイルとして見えることを、利用者に伝える' : '.gitignore に /.agent/.local/ を足すかを、利用者に確かめる'
  if (ignored === false) console.log(`ignored: false（.agent/.local/ が Git の除外の設定に入っていない。${next}）`)
}

try { main(process.argv.slice(2)) } catch (error) {
  console.error(error.message)
  process.exitCode = error.exitCode ?? 1
}
