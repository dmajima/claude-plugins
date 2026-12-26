// project-harness の試験で共通に使う場所。試すのは、利用者に届く配布物（distributions/）の中のスクリプトだけにする。
// ここには期待値を置かない。
import { join } from 'node:path'
import { packaged } from '../../../support/packaged.mjs'
import { repository, temporary, windows } from '../../../support/repo.mjs'

export const repo = repository
export const plugin = packaged('project-harness')
export const specimens = join(import.meta.dirname, '../specimens')
// 使い捨てのフォルダ。プロセスの終わりに消える。
export const sandbox = prefix => temporary(undefined, 'v100-' + prefix)
// Windows の Git Bash か、OS の bash。
export const bash = windows ? 'C:\\Program Files\\Git\\bin\\bash.exe' : '/bin/bash'
// 撮影の試験で使う Python 3.12〜3.14。CI と手元が、環境変数で渡す。無ければ、その試験を飛ばす。
export const python = process.env.V100_PLUGIN_PYTHON
export const withPython = { skip: !python && '環境変数 V100_PLUGIN_PYTHON に、Python 3.12〜3.14 の絶対パスが要る' }
