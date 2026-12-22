// Run with a prepared convert-doc workspace/.venv interpreter.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, linkSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const python = resolve(process.argv[2] || '')
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const home = sandbox('convert-')
const root = join(home, '変換 試験')
const task = join(root, '.agent/.local/work/20261213_01_convert_html')
const input = join(root, '資料.md')
const output = join(task, '資料.html')
const plugin = join(repo, 'plugins/convert-doc')
const script = join(plugin, 'references/scripts/convert-html/convert.py')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home,
  GIT_CONFIG_NOSYSTEM: '1', PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], { cwd: root, env })
const rule = value => writeFileSync(join(root, '.gitignore'), value + '\n')
// Resolve only. No Chromium, network, or execution of the selected override.
const pdf = join(plugin, 'references/scripts/convert-pdf/convert_pdf.py')
const alternate = join(home, 'other-host/references/scripts/convert-html/convert.py')
mkdirSync(join(home, 'other-host/references/scripts/convert-html'), { recursive: true })
writeFileSync(alternate, 'raise AssertionError("unexpected execution")')
for (const [explicit, expected] of [['', script], [home, script], [alternate, alternate]]) {
  const probe = [
    'import sys',
    'sys.stdout.reconfigure(encoding="utf-8")',
    'import runpy',
    'print(runpy.run_path(sys.argv[1])["locate_convert_html_script"]())'
  ].join('\n')
  const actual = execFileSync(python, ['-I', '-B', '-c', probe, pdf], {
    cwd: home, windowsHide: true, encoding: 'utf8', timeout: 15000,
    env: { ...env, CLAUDE_PLUGIN_ROOT: join(home, 'other-host'), CONVERT_HTML_SCRIPT: explicit }
  })
  assert.equal(resolve(actual.trim()), expected)
}
const locationPolicy = readFileSync(join(plugin, 'references/design-locations.md'), 'utf8')
assert.ok(locationPolicy.includes('.agent/.local/plugins/convert-doc/designs/'))
assert.doesNotMatch(locationPolicy, /\.claude\/\.local\/|~\//)
assert.match(locationPolicy, /旧ディレクトリの走査.*移行は行わない/)

function run(out, reject = false) {
  // Deliberately outside the target project. Git overrides must not redirect validation.
  const result = spawnSync(python, [script, input, out, '--offline', '--no-clobber'], {
    cwd: home, env: { ...env, GIT_INDEX_FILE: join(home, 'other-index') },
    encoding: 'utf8', timeout: 20000, windowsHide: true
  })
  if (result.error) throw result.error
  assert.equal(result.status, reject ? 2 : 0, result.stderr)
  if (reject) assert.match(result.stderr, /Cannot verify \.agent\/\.local\//)
  else assert.match(readFileSync(out, 'utf8'), /<title>検査<\/title>/)
}

mkdirSync(task, { recursive: true })
writeFileSync(input, '# 検査\n')
git('init', '-q')
for (const pattern of ['', '/.agent/.local/work/probe', '/.agent/.local/*',
  '/.agent/.local/\n!/.agent/.local/\n*.html']) {
  rule(pattern)
  run(output, true)
  assert.ok(!existsSync(output))
}
rule('/.agent/.local/')
run(output)
const alias = join(task, 'alias')
symlinkSync(root, alias, process.platform === 'win32' ? 'junction' : 'dir')
run(join(alias, 'outside.html'), true)
assert.ok(!existsSync(join(root, 'outside.html')))
const hard = join(task, 'hard.html')
linkSync(input, hard)
run(hard, true)
assert.equal(readFileSync(input, 'utf8'), '# 検査\n')
git('add', '-f', '--', '.agent/.local/work/20261213_01_convert_html/資料.html')
const next = join(task, '別名.html')
run(next, true)
assert.ok(!existsSync(next))
console.log('PASS convert-doc: design locations, PDF resolver, directory exclusion, links, tracked sibling and actual output')
