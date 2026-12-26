// セッションの開始時に、最後の同期からの製品の変更が閾値に届いたかを調べ、届いていれば harness-update を勧める。
// 入口（run.mjs）から呼ぶ。同じ数え方の検査は、harness.mjs の check で手動でも動かせる。仕様は references/sync-spec.md の 3 節。
// 何も書かず、外部へ接続しない。状態のファイルと履歴は、第三者が書いたものとして扱う。
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { dirname, isAbsolute, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { accountHome, HookFailure, narrowPath, repositoryRanges } from '../_shared/launch/entry.mjs'
import { gitAt } from '../project-files.mjs'
import { reaches } from '../screens/drift.mjs'

const feature = 'sync-notice'
const stateLimit = 1024 * 1024
const defaultThreshold = 10

// モデルに渡す文。埋め込むのは、確かめた数だけ。
export const notice = threshold => `[project-harness:${feature}] .agent ハーネスの最終同期から ${threshold} コミット以上進行しています。` +
  '仕様・設計ドキュメントが実装と乖離している可能性があるため、project-harness の harness-update スキルの実行を推奨します。' +
  '通知頻度は .agent/references/.sync-state.json の threshold_commits で調整できます。'

// GIT_ で始まる変数は、別のリポジトリや設定を指し得るので外す。利用者の Git の設定は、OS のアカウントのホームから読む。
// HOME と XDG_CONFIG_HOME は、開いたプロジェクトの設定で上書きできる。
function cleanEnvironment(folder) {
  for (const name of Object.keys(process.env)) if (/^(?:GIT_.*|XDG_CONFIG_HOME)$/i.test(name)) delete process.env[name]
  try { process.env.HOME = accountHome() } catch { process.env.HOME = dirname(fileURLToPath(import.meta.url)) /* 設定の無い場所 */ }
  narrowPath([folder])
}

// 同期の状態のファイル。無ければ null。経路のリンクはたどらず、リンクの先の有無も見ない。
function stateFile(root) {
  const look = path => lstatSync(join(root, path), { throwIfNoEntry: false })
  if (!['.agent', '.agent/references'].every(path => look(path)?.isDirectory())) return null
  const info = look('.agent/references/.sync-state.json')
  return info?.isFile() ? { path: join(root, '.agent/references/.sync-state.json'), size: info.size } : null
}

// 同期の基準と閾値。ハーネスが無ければ null。閾値だけが不正なら、既定の値にする。
export function readState(root) {
  const file = stateFile(root)
  if (!file) return null
  let state
  try { if (file.size <= stateLimit) state = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(file.path))) } catch { /* 下で断る */ }
  const { last_synced_commit: baseline, threshold_commits: threshold } = state ?? {}
  if (typeof baseline !== 'string' || !/^[0-9a-f]{7,40}$/i.test(baseline)) throw new HookFailure('STATE_INVALID')
  return { baseline, threshold: Number.isInteger(threshold) && threshold >= 1 && threshold < 1e9 ? threshold : defaultThreshold }
}

const answer = (status, code, more) => ({ formatVersion: 1, feature, status, reasons: code ? [{ code, count: 1 }] : [], count: 1, skills: [], detail: [], ...more })

// 入力は { cwd, until }。足す文があれば context、無ければ skipped、途中の失敗は error を返す。
export function run({ cwd, until }) {
  try {
    if (typeof cwd !== 'string' || !isAbsolute(cwd)) throw new HookFailure('INPUT_INVALID')
    const [folder, nearest] = repositoryRanges(cwd)
    if (!nearest) return answer('skipped', 'WORKTREE_MISSING')
    // ハーネスの無い案件では、git を起こさない。git は案件の設定を読み、設定は、ほかの場所を読ませることができる。
    // .git がファイル（サブモジュールなど）なら外側にも案件があるが、git が読むのは内側の設定なので、内側だけを見る。
    if (!stateFile(nearest)) return answer('skipped', 'HARNESS_MISSING')
    cleanEnvironment(folder)
    const at = path => {
      const git = gitAt(path, until)
      return (...args) => {
        const { status, stdout, error } = git.ask('', ...args)
        if (error?.code === 'ENOENT') throw new HookFailure('GIT_MISSING')
        if (error) throw new HookFailure(error.code === 'ETIMEDOUT' ? 'TIME_LIMIT' : 'GIT_FAILED')
        return { status, text: stdout.replace(/\r?\n$/, '') }
      }
    }
    const top = at(folder)('rev-parse', '--show-toplevel')
    if (top.status !== 0 || !top.text) return answer('skipped', 'WORKTREE_MISSING')
    const root = realpathSync.native(top.text)
    const state = readState(root)
    if (!state) return answer('skipped', 'HARNESS_MISSING')
    // 祖先かどうかを見る。書き換えで切り離された古いコミットは、しばらく残っているので、有無だけでは分からない。
    if (at(root)('merge-base', '--is-ancestor', state.baseline, 'HEAD').status !== 0) return answer('skipped', 'BASE_UNREACHABLE')
    let reached
    try { reached = reaches(gitAt(root, until), state.baseline, 'HEAD', state.threshold) } catch (error) {
      throw new HookFailure(error.code === 'ETIMEDOUT' ? 'TIME_LIMIT' : 'COUNT_FAILED')
    }
    if (!reached) return answer('skipped', 'BELOW_THRESHOLD')
    return answer('context', null, { skills: ['harness-update'], context: notice(state.threshold) })
  } catch (error) {
    return answer(error.code === 'GIT_MISSING' ? 'skipped' : 'error', error instanceof HookFailure ? error.code : 'CHECK_FAILED')
  }
}
