// フックからの Git の呼び出しは、このモジュールだけで行う。読むだけで、作業ツリー・索引・参照を変えない。
//
// リポジトリの設定は、第三者が書いたものかもしれない。設定にある命令を起こさず、ネットワークへも出ない。
// 対象は -C で渡し、作業ディレクトリはこのスクリプトの場所にする。Windows は、作業ディレクトリの実行ファイルを先に探す。
import { spawnSync } from 'node:child_process'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { accountHome, HookFailure, narrowPath } from '../_shared/launch/entry.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const outputLimit = 64 * 1024 * 1024
// 変わったパスの名前だけを出す。外部の差分とテキスト変換は使わない。
const namesOnly = ['--no-ext-diff', '--no-textconv', '--no-renames', '--name-only', '-z']

// GIT_ で始まる変数は、別のリポジトリや設定を指し得るので外す。利用者の設定は、OS のアカウントのホームから読む。
// HOME と XDG_CONFIG_HOME は、開いたリポジトリの設定で上書きできる。
function environment() {
  const kept = Object.entries(process.env).filter(([name]) => !/^(?:GIT_.*|XDG_CONFIG_HOME)$/i.test(name))
  let home = here // アカウントの情報が無ければ、Git の設定の無い場所にする
  try { home = accountHome() } catch { /* 上の値のまま */ }
  return { ...Object.fromEntries(kept), HOME: home, GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' }
}

// until は、Date.now() と同じ数え方の締め切り。
export function gitAt(root, until) {
  narrowPath([root])
  const env = environment()

  function run(args, { input = '', accept = [0] } = {}) {
    const left = until - Date.now()
    if (left <= 0) throw new HookFailure('TIME_LIMIT')
    const { status, stdout, error } = spawnSync('git', ['-C', root, '--no-optional-locks', '--literal-pathspecs', '-c', 'core.fsmonitor=false', ...args],
      { cwd: here, env, input, timeout: left, killSignal: 'SIGKILL', maxBuffer: outputLimit, windowsHide: true, stdio: ['pipe', 'pipe', 'ignore'] })
    if (error?.code === 'ENOENT') throw new HookFailure('GIT_MISSING')
    if (error?.code === 'ETIMEDOUT') throw new HookFailure('TIME_LIMIT')
    if (error || !accept.includes(status)) throw new HookFailure('GIT_FAILED')
    return { status, stdout }
  }
  const list = (args, options) => run(args, options).stdout.toString().split('\0').filter(Boolean)

  // 作業中の内容を比べるとき、Git は設定にある変換の命令（filter）を起こす。全て空で上書きする。
  // Git LFS のように変換を使うファイルは、時刻だけが違うときも、変わったと見えることがある。
  // -c は最初の = で名前を切る。名前に = を含むものは上書きできないので、そのリポジトリは調べない。
  function withoutFilters() {
    const keys = list(['config', '--null', '--name-only', '--get-regexp', '^filter\\.'], { accept: [0, 1] })
    const drivers = [...new Set(keys.map(key => key.slice(0, key.lastIndexOf('.'))))]
    if (drivers.some(driver => driver.includes('='))) throw new HookFailure('GIT_CONFIG_UNSAFE')
    return drivers.flatMap(driver => ['-c', `${driver}.clean=`, '-c', `${driver}.process=`, '-c', `${driver}.required=false`])
  }

  return {
    // 作業ツリーのルート。作業ツリーの中でなければ null。
    top() {
      const { status, stdout } = run(['rev-parse', '--show-toplevel'], { accept: [0, 128] })
      return status === 0 ? stdout.toString().replace(/\r?\n$/, '') : null
    },
    // names のうち、commit として読めるもの。
    commits(names) {
      const types = run(['cat-file', '--batch-check=%(objecttype)'], { input: names.join('\n') + '\n' }).stdout.toString().split('\n')
      return names.filter((_, i) => types[i] === 'commit')
    },
    // 変更のあるパス。どれも HEAD との差で、folders の下だけを見る。
    staged: folders => list(['diff-index', '--cached', ...namesOnly, 'HEAD', '--', ...folders]),
    unsaved: (folders, untracked) => list([...withoutFilters(), 'status', '--porcelain=v1', '-z', '--no-renames',
      `--untracked-files=${untracked ? 'all' : 'no'}`, '--ignore-submodules=dirty', '--', ...folders]).map(entry => entry.slice(3)),
    // base から分かれた後の commit で変わったパス。共通の祖先が無ければ null。
    since(base, folders) {
      const { status, stdout } = run(['merge-base', base, 'HEAD'], { accept: [0, 1] })
      if (status !== 0) return null
      return list(['diff-tree', '-r', ...namesOnly, stdout.toString().trim(), 'HEAD', '--', ...folders])
    },
    // names（<commit>:<パス> か :<パス>）の中身。その名前が無ければ null。
    contents(names) {
      if (!names.length) return []
      const { stdout } = run(['cat-file', '--batch=%(objecttype) %(objectsize)'], { input: names.join('\n') + '\n' })
      let at = 0
      return names.map(name => {
        const end = stdout.indexOf('\n', at)
        const [type, size] = stdout.toString('utf8', at, end).split(' ')
        at = end + 1
        if (type === 'blob') {
          const data = stdout.toString('utf8', at, at + Number(size))
          at += Number(size) + 1
          return data
        }
        // 部分的な clone では、名前はあるのに中身が手元に無いことがある。それを「無い」とは言わない。
        if (run(['rev-parse', '--quiet', '--verify', name], { accept: [0, 1] }).status === 0) throw new HookFailure('GIT_FAILED')
        return null
      })
    }
  }
}
