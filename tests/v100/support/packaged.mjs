// 取り込んだプラグインの試験で使う、配布物の場所と、使い捨ての作業フォルダ。ここには期待値を置かない。
// 試すのは、利用者に届く配布物（distributions/）の中のスクリプトだけにする。正本の木では、共有スクリプトへの参照が解決しない。
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { commit, git, initialize, repository, temporary, write } from './repo.mjs'

export const packaged = (name, target = 'claude-code') => join(repository, 'distributions', target, name)

// 日本語と空白を含むルートに、作業 ID の作業フォルダを 1 つ持つ Git のリポジトリ。{ root, task, folder } を返す。
export function project(t, { task = '20261213_01_確認', ignored = true, label = 'v100-plugin-' } = {}) {
  const root = join(temporary(t, label), '対象 repo')
  mkdirSync(root)
  initialize(root)
  write(root, '.gitignore', ignored ? '/.agent/.local/\n' : '') // initialize は、除外の行を書く
  write(root, 'README.md', '本文\n')
  commit(root, '初版')
  const folder = join(root, '.agent/.local/work', task)
  mkdirSync(folder, { recursive: true })
  write(folder, 'progress.md', `# ${task}\n\n- 対象ブランチ／基準コミット　${git(root, 'branch', '--show-current')} / ${git(root, 'rev-parse', 'HEAD')}\n- 状態　進行中\n`)
  return { root, task, folder }
}
