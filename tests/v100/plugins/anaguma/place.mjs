// anaguma の試験で共通に使う、配布物の場所と、Bash と、同梱の自己試験の起動。ここには期待値を置かない。
// 自己試験は、配布物の scripts/tests/run_all.py を、組の型（--pattern）で分けて動かす。外部への通信はしない（同梱の偽の応答だけを使う）。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { realpathSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { delimiter, join, resolve } from 'node:path'
import { packaged } from '../../support/packaged.mjs'
import { launch, temporary, windows } from '../../support/repo.mjs'

export const plugin = packaged('anaguma')
export const slashed = path => path.replaceAll('\\', '/')
export const python = process.env.V100_PLUGIN_PYTHON
export const skip = python ? false : '環境変数 V100_PLUGIN_PYTHON（Python 3.9 以上の絶対パス。標準ライブラリだけを使う）が無い'
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
// bin/bash.exe は、PATH に Git の命令の場所を足してから usr/bin/bash.exe を起こす。PATH を空にする試験があるので、足さない側を使う。
const gitRoot = windows ? resolve(execFileSync('git', ['--exec-path'], { encoding: 'utf8', windowsHide: true }).trim(), '../../..') : null
export const bash = windows ? join(gitRoot, 'usr/bin/bash.exe') : '/bin/bash'
// 自己試験は bb.sh から起きるので、Git Bash の端末と同じく、Git の命令の場所を PATH の先頭に置く。
const terminalPath = windows ? { PATH: [join(gitRoot, 'mingw64/bin'), join(gitRoot, 'usr/bin'), process.env.PATH].join(delimiter), Path: undefined } : {}

// 起こした側のホストの変数と、診断を始めない条件に当たる変数（環境の関数、シェルの選択肢、仮想環境）を持ち込まない。
const foreign = /^(?:(?:CLAUDE|CODEX|COPILOT|PLUGIN|BB)_.*|CLAUDECODE|BASH_FUNC_.*|BASH_ENV|ENV|SHELLOPTS|BASHOPTS|PS4|VIRTUAL_ENV|CONDA_PREFIX|PYTHON(?:PATH|HOME|OPTIMIZE|DONTWRITEBYTECODE))$/i
const removed = Object.fromEntries(Object.keys(process.env).filter(name => foreign.test(name)).map(name => [name, undefined]))
// Windows の一時フォルダは、短い名前（RUNNER~1 など）の綴りのことがある。自己試験は、作ったフォルダの綴りを、実体の綴りと比べるので、
// 長い綴りで渡す。
const place = windows ? realpathSync.native(tmpdir()) : null
const spelled = path => windows ? realpathSync.native(path) : path
// 利用者のホームを使わない。
export const isolated = home => ({ ...removed, HOME: spelled(home), USERPROFILE: spelled(home), ...(place && { TEMP: place, TMP: place }), PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' })

// 型に当たる試験を動かし、全件が通ることを見る。環境の都合で動かせなかった試験は、自己試験が「環境: 」で始まる理由を付けて数える。
export async function selftest(t, pattern, root = plugin) {
  const home = temporary(t, 'v100-anaguma-')
  const { code, stdout, stderr } = await launch(python, ['-I', '-B', join(root, 'scripts/tests/run_all.py'), '--seed', '7', '--pattern', pattern], { cwd: home, env: { ...isolated(home), ...terminalPath } })
  const said = `${stdout}\n${stderr.slice(-6000)}`
  const line = /^seed=7 tests=(\d+) failures=(\d+) errors=(\d+) skipped=\d+ not_run=(\d+) missing_assets=(\d+)/m.exec(stdout)
  assert.ok(line, said)
  const [tests, failures, errors, notRun, missing] = line.slice(1).map(Number)
  assert.deepEqual({ code, failures, errors, missing }, { code: 0, failures: 0, errors: 0, missing: 0 }, said)
  assert.ok(tests > notRun, `動いた試験が無い: ${pattern}`)
  t.diagnostic(`${pattern}: ${tests} 件（環境で動かせなかったもの ${notRun} 件）`)
}

// リポジトリの試験で動かす組。ファイルごとに分けて、並べて動かせるようにする。どの試験も、ちょうど 1 つの型に当たる（layout.test.mjs が確かめる）。
// ここに無い業務ごとの試験（範囲と承諾・送信路・指摘台帳・報告書・対象の比較・結合）は時間がかかるので、自己試験の全体
// （bash <配布物>/scripts/entry/bb.sh selftest）で確かめる。フックの試験は、hooks*.test.mjs が受け持つ。
export const groups = {
  core: {
    '中核の部品': 'test_core_*.py',
    '在庫と、依存の照会の結果の解釈': 'test_i*.py',
    '自己試験の入口': 'test_*run_all*.py'
  },
  entry: {
    'bb.sh の面・起動・道具の確かめ': 'test_entry_bbsh_su*.py',
    'bb.sh の形・終了コード・封筒': 'test_entry_bbsh.py',
    'bb.sh の安全と、自己試験の起動': 'test_entry_bbsh_s[ae]*.py',
    'サブコマンドの表と、実行の始まりと終わり': 'test_entry_[c-z]*.py',
    '__pycache__ を書かない起動': 'test_entry_by*.py'
  },
  checks: {
    'Python のコードの検査': 'test_lint_a*.py',
    '同梱しない形式・分類・補足の名前・起動の文・固定文・frontmatter': 'test_lint_[b-f]*.py',
    '隠し文字・内部の番号・知識資産・行数・名前': 'test_lint_[g-n]*.py',
    '旧い名前・マニフェスト・出典・README・理由コード・索引・シェル・面': 'test_lint_[o-s]*.py',
    '評価例の追跡と、語': 'test_lint_[t-z][!e]*.py'
  },
  quotes: { '参考資料の文字列を引用していないこと': 'test_lint_te*.py' }
}
// unittest の型（fnmatch の * と [ ] だけを使う）を、名前に当てる。
export const covers = (pattern, name) => new RegExp(`^${pattern.replaceAll('.', '\\.').replaceAll('*', '.*').replaceAll('[!', '[^')}$`).test(name)
