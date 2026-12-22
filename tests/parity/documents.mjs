import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const cwd = sandbox('documents-')
const py = resolve(process.argv[2])
assert.match(py, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const pkg = join(repo, 'plugins/convert-doc')
const run = (script, args, reject = false) => {
  const file = script.startsWith('minutes/') ? join(repo, 'plugins/meeting-minutes/skills/docx-renderer', script.slice(8)) :
    join(pkg, 'references/scripts', script)
  const result = spawnSync(py, ['-I', '-B', file, ...args], { cwd, encoding: 'utf8', timeout: 60000,
    env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, TEMP: cwd, TMP: cwd, HOME: cwd,
      USERPROFILE: cwd, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PLAYWRIGHT_BROWSERS_PATH: process.env.PLAYWRIGHT_BROWSERS_PATH } })
  assert.equal(result.error, undefined)
  assert.equal(result.status === 0, !reject, result.stdout + result.stderr)
  return result.stderr
}
const md = '日本語 仕様.md'
writeFileSync(join(cwd, md), '# 共通資料\n\n## 引き継ぎ\n\n動作確認\n')
const theme = join(pkg, 'assets/pptx-themes/dark-console.json')
run('add-design-pptx/validate_theme.py', [theme])
run('add-design-html/validate_css.py', [join(pkg, 'assets/css/template.css')])
run('convert-pptx/convert_pptx.py', [md, 'out.pptx', '--theme', theme])
run('convert-from-pptx/convert_from_pptx.py', ['out.pptx', 'back.md'])
assert.match(readFileSync(join(cwd, 'back.md'), 'utf8'), /動作確認/)
writeFileSync(join(cwd, 'minutes.json'), JSON.stringify({ metadata: { title: '方針会議' }, agendas: [] }))
run('minutes/references/scripts/output/generate_docx.py', ['--input', 'minutes.json', '--output', 'minutes.docx',
  '--template', join(repo, 'plugins/meeting-minutes/skills/docx-renderer/assets/template/minutes-template.docx')])
assert.equal(readFileSync(join(cwd, 'minutes.docx')).subarray(0, 2).toString(), 'PK')
if (process.argv[3]) {
  const args = [md, 'out.pdf', '--chromium', resolve(process.argv[3])]
  run('convert-pdf/convert_pdf.py', args)
  assert.equal(readFileSync(join(cwd, 'out.pdf')).subarray(0, 5).toString(), '%PDF-')
  assert.match(run('convert-pdf/convert_pdf.py', args, true), /already exists/)
  console.log('PASS offline PDF and exclusive output')
}
console.log('PASS CSS, PowerPoint theme, Markdown round trip and Word', cwd)
