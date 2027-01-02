// 対象の Git リポジトリ。Git の呼び出しは、全てこのファイルを通す。
import { spawnSync } from 'node:child_process'
import { lstatSync, realpathSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Refusal, check } from './report.mjs'
import { digest, isInnerPath, openStore } from './storage.mjs'

export const area = '.agent/.local'
const ignoreLine = '/.agent/.local/'
// 索引にあると、領域の中のファイルになり得る名前。綴り（大文字と小文字）の違う名前は、区別しない場所では同じディレクトリに
// なる。Windows では、短い名前（.agent なら AGENT~1）で追跡したファイルも、領域の中に取り出される。.agent そのものが
// 索引にあれば、サブモジュールかリンクである。
const inArea = /^\.agent$|^(?:\.agent|ag[^/]*~\d+)\/(?:\.local|lo[^/]*~\d+)(?:\/|$)/i
const windows = process.platform === 'win32'
const timeLimit = 30_000

// Windows は、場所を書かない命令の名前を、PATH より先に作業ディレクトリから探す。それを止め、git の作業ディレクトリも
// このファイルの場所にして、案件は -C で渡す。案件に置かれた git.exe を、代わりに動かさないため。
const here = dirname(fileURLToPath(import.meta.url))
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

// git に渡す環境。GIT_ で始まる変数は、別の作業ツリーや索引を指せるので、呼び出し元の分を外す。部分的な複製に足りないものを、
// 案件の設定が決める取得先（命令のこともある）へ取りに行かせない。誤りの行を見分けるので、文は英語で受け取る。
export const gitEnvironment = () => ({ ...Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name))),
  ...trustedRepositories(process.env), LC_ALL: 'C', GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' })
const environment = gitEnvironment()

function gitAt(directory) {
  const ask = (args, input) => {
    // fsmonitor は、案件の設定が決める命令を動かせる。
    const { error, signal, status, stdout, stderr } = spawnSync('git',
      ['--no-optional-locks', '-C', directory, '-c', 'core.fsmonitor=false', ...args],
      { cwd: here, env: environment, encoding: 'utf8', windowsHide: true, input, stdio: [input ? 'pipe' : 'ignore', 'pipe', 'pipe'],
        timeout: timeLimit, killSignal: 'SIGKILL', maxBuffer: 16 * 1024 * 1024 })
    // git が入力を読み終える前に失敗すると、こちらの書き込みも失敗する（EPIPE。Windows では EOF）。理由は git の言い分のほうにあるので、
    // 終了コードで判定させる。答えを返しているのに（0 か 1）読み残していたら、足りない答えかもしれないので、失敗とする。
    const unread = ['EPIPE', 'EOF'].includes(error?.code) && status > 1
    const failure = unread ? null : error?.code ?? signal
    check(!failure, 'GIT_FAILED', { ENOENT: 'git が見つからない', ETIMEDOUT: '時間切れ' }[failure] ?? failure)
    // 索引や木を読み切れないと、git は誤りを書き、足りない一覧を返したまま 0 で終わることがある。答えとして扱わない。
    const complaint = status < 2 && /^(?:error|fatal|BUG): .*/m.exec(stderr)?.[0]
    check(!complaint, 'GIT_FAILED', complaint)
    return { status, text: stdout.replace(/\r?\n$/, ''), error: stderr.trim().split(/\r?\n/)[0] || `終了コード ${status}` }
  }
  const git = (...args) => ask(args)
  // 標準入力で渡した行ごとに答える問い合わせ。
  git.feed = (lines, ...args) => ask(args, lines.join('\n') + '\n')
  return git
}

// 途中に別のリポジトリがあると、追跡済みかどうかを、対象のリポジトリの索引では確かめられない。
export const refuseNested = (files, folder) => check(!files.stat(`${folder}/.git`), 'NESTED_REPOSITORY', folder)

function actual(path) {
  try { return realpathSync.native(path) } catch { throw new Refusal('NOT_GIT_ROOT', `${path} が無い`) }
}

// unit は、この操作が使う領域（work か plugins）。確かめるのはその経路だけで、領域の全体は調べない。
export function openProject(given, unit) {
  const asked = resolve(given ?? process.cwd())
  const real = actual(asked)
  const spell = path => (windows ? path.toLowerCase() : path)
  check(given === undefined || spell(real) === spell(asked), 'LINKED_PATH', `--root には実際のパス（${real}）を渡す`)
  const top = gitAt(real)('rev-parse', '--show-toplevel')
  check(top.status === 0, 'NOT_GIT_ROOT', top.error)
  const root = actual(top.text)
  check(given === undefined || root === real, 'NOT_GIT_ROOT', `ルートは ${root}`)
  // 案件の設定（core.worktree）は、作業ツリーを別の場所に向けられる。
  check(lstatSync(join(root, '.git'), { throwIfNoEntry: false }), 'NOT_GIT_ROOT', `${root} に .git が無い`)

  const files = openStore(root)
  for (const folder of ['.agent', area, `${area}/${unit}`]) refuseNested(files, folder)
  // 追跡済みのファイルは、受け取ったリポジトリに第三者が入れたものかもしれない。名前も第三者が決めたものなので、出さない。
  const git = gitAt(root)
  const patterns = [':(icase).agent', ':(icase)ag*~*']
  const index = git('ls-files', '-z', '--', ...patterns)
  check(index.status === 0, 'GIT_FAILED', index.error)
  const tracked = index.text.split('\0').filter(name => inArea.test(name)).length
  check(!tracked, 'TRACKED_FILES', `${tracked} 件。git ls-files -- '${patterns.join("' '")}' で確かめる`)

  // 渡した場所の全てが、除外の設定に入っているか。一部だけ除外を取り消した案件があるので、書くフォルダ（末尾に /）と、その中に書く
  // ファイルの両方を渡す。フォルダだけだと「<フォルダ>/*」と書いて中の一部を取り消した案件を、ファイルだけだとそのファイルだけを
  // 除外した案件を、見落とす。
  function ignored(...places) {
    check(places.length && places.every(place => place && isInnerPath(place.replace(/\/$/, ''))), 'USAGE', 'これから書く場所を、リポジトリからの相対パスで渡す')
    const { status, text, error } = git('check-ignore', '--no-index', '--', ...places)
    check(status === 0 || status === 1, 'GIT_FAILED', error)
    // 除外されている場所だけを、1 行ずつ返す。
    return status === 0 && text.split('\n').length === places.length
  }

  function position() {
    const head = git('rev-parse', '--verify', '-q', 'HEAD')
    check(head.status !== 1, 'NO_COMMIT')
    check(head.status === 0, 'GIT_FAILED', head.error)
    const branch = git('branch', '--show-current')
    check(branch.status === 0, 'GIT_FAILED', branch.error)
    check(branch.text, 'DETACHED_HEAD')
    return { branch: branch.text, head: head.text }
  }

  // 基準コミットの確かめ。省略形でも、ただ 1 つのコミットに決まり、HEAD かその祖先であること。渡した書き方から、完全な SHA へ
  // の対応を返し、合わないものは入れない。作業がいくつあっても、git の呼び出しは 2 回で済む。
  function ancestors(prefixes) {
    const known = new Map()
    if (!prefixes.length) return known
    const types = git.feed(prefixes, 'cat-file', '--batch-check')
    check(types.status === 0, 'GIT_FAILED', types.error)
    for (const [i, line] of types.text.split('\n').entries()) {
      const [, commit] = /^([a-f0-9]{40}|[a-f0-9]{64}) commit \d+$/.exec(line) ?? []
      if (commit?.startsWith(prefixes[i])) known.set(prefixes[i], commit)
    }
    if (!known.size) return known
    // HEAD から届くコミットは出ない。
    const others = git.feed([...known.values(), '^HEAD'], 'rev-list', '--stdin')
    check(others.status === 0, 'GIT_FAILED', others.error)
    const outside = new Set(others.text.split('\n'))
    return new Map([...known].filter(([, commit]) => !outside.has(commit)))
  }

  // ルートの .gitignore に足す行。同じ行が既にあれば null。apply が偽なら、足さずに答えだけを返す。
  // 足した結果は誰が書いても同じなので、ロックは取らない。書く直前に変わっていたら、読み直す。
  function addIgnoreLine(apply) {
    for (let tries = 1; tries <= 5; tries++) {
      const old = files.read('.gitignore')
      const next = withIgnoreLine(old)
      if (!next) return null
      if (!apply || files.replace('.gitignore', digest(old), next)) return ignoreLine
    }
    throw new Refusal('GITIGNORE_FAILED', '書く前に変わることが続いた')
  }

  return { files, ignored, position, ancestors, addIgnoreLine }
}

// 既存の改行コード・BOM・末尾の改行の有無を保って、1 行を足す。文字コードが分からなくても壊さないよう、バイトのまま扱う。
function withIgnoreLine(old) {
  const text = old?.toString('latin1') ?? ''
  check(!text.includes('\0'), 'GITIGNORE_FAILED', '文字コードが UTF-16 など、git の読めないものになっている')
  const body = text.replace(/^\xef\xbb\xbf/, '')
  const same = line => line.startsWith(ignoreLine) && /^ *\r?$/.test(line.slice(ignoreLine.length))
  if (body.split('\n').some(same)) return null
  const end = /\r\n[^\n]*$/.test(body) ? '\r\n' : '\n'
  return Buffer.from(text + (!body || body.endsWith('\n') ? ignoreLine + end : end + ignoreLine), 'latin1')
}
