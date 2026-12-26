// deep-test の試験で共通に使う、配布物の場所と、Python・Bash の起動。ここには期待値を置かない。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { packaged } from '../../support/packaged.mjs'
import { launch, temporary, windows } from '../../support/repo.mjs'

export const plugin = packaged('deep-test')
export const at = (...parts) => join(plugin, ...parts)
export const read = (path, target = 'claude-code') => readFileSync(join(packaged('deep-test', target), path), 'utf8')
export const slashed = path => path.replaceAll('\\', '/')
export const python = process.env.V100_PLUGIN_PYTHON
export const skip = python ? false : '環境変数 V100_PLUGIN_PYTHON（PyYAML と openpyxl の入った Python の絶対パス）が無い'
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
const gitRoot = windows ? resolve(execFileSync('git', ['--exec-path'], { encoding: 'utf8' }).trim(), '../../..') : null
export const bash = windows ? join(gitRoot, 'bin/bash.exe') : '/bin/bash'

// 利用者の設定に左右されないように、ホームを使い捨ての場所に向ける。
export const home = temporary(null, 'v100-home-')
export const isolated = { HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: undefined, PIP_CONFIG_FILE: windows ? 'NUL' : '/dev/null', PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: undefined }
export const py = (script, args, { cwd = home, input } = {}) => launch(python, ['-B', at(script), ...args], { cwd, env: isolated, input })

export const explain = result => `${result.stdout}\n${result.stderr}`
export async function succeeds(promise) {
  const result = await promise
  assert.equal(result.code, 0, explain(result))
  return result.stdout
}
// 終了コードは、手順書に書いてあるものだけを決め打ちする。ほかは、0 でないことを見る。
export async function refused(promise, reason = /./, exit = null) {
  const result = await promise
  if (exit === null) assert.notEqual(result.code, 0, explain(result))
  else assert.equal(result.code, exit, explain(result))
  assert.match(explain(result), reason)
  return result
}

export const scripts = {
  results: 'skills/orchestrator-test/scripts/results/results_manager.py',
  manual: 'skills/orchestrator-test/scripts/manual/generate_manual_sheet.py',
  markdown: 'skills/test-report/scripts/report/generate_markdown.py',
  excel: 'skills/test-report/scripts/report/generate_excel.py',
  local: 'scripts/report/local_report.py'
}
// 実行の開始時に控える、ケースの定義の SHA-256。計算の仕方は yaml-schema-results.md 2 章。
export const digest = row => {
  const fields = { deprecated: false, destructive: false, timeout_sec: 120, ...row }
  return createHash('sha256').update(JSON.stringify(fields, Object.keys(fields).sort())).digest('hex')
}
