import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

export function convert(plugin, task, python) {
  const inputs = join(task, 'inputs')
  mkdirSync(inputs, { recursive: true })
  const md = join(inputs, '仕様 サンプル.md')
  const out = join(task, '仕様 サンプル.html')
  const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
  const source = '# 動作確認\n\n## 明細\n\n|項目|値|\n|---|---|\n|状態|完了|\n\n![印](印.png)\n'
  writeFileSync(md, source, { flag: 'wx' })
  writeFileSync(join(inputs, '印.png'), Buffer.from(png, 'base64'), { flag: 'wx' })

  function run(input, output, status) {
    const script = join(plugin, 'references/scripts/convert-html/convert.py')
    const result = spawnSync(python, [script, input, output, '--offline', '--no-clobber'], {
      cwd: task, encoding: 'utf8', timeout: 15000, windowsHide: true,
      env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
        PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' }
    })
    if (result.error) throw result.error
    assert.equal(result.status, status, result.stderr)
    return result.stderr
  }
  run(md, out, 0)
  const html = readFileSync(out, 'utf8')
  assert.ok(!html.includes('\r\n'), 'Keep generated artifacts identical across operating systems')
  for (const token of ['<title>動作確認</title>', '<aside id="toc-sidebar"', '明細',
    '<table>', '<td>完了</td>', '<style>', '<script>', 'data:image/png;base64,' + png]) {
    assert.ok(html.includes(token), token)
  }
  assert.doesNotMatch(html, /@import|(?:src=|href=|url\()\s*["']?(?:https?:|\/\/)|{{[A-Z_]+}}/i)
  assert.equal(readFileSync(md, 'utf8'), source)
  assert.match(run(md, out, 2), /Output already exists/)
  assert.equal(readFileSync(out, 'utf8'), html)
  const diagram = join(inputs, 'diagram.md')
  const rejected = join(task, 'diagram.html')
  writeFileSync(diagram, '```mermaid\ngraph TD\nA-->B\n```\n')
  assert.match(run(diagram, rejected, 2), /No diagram sent/)
  assert.ok(!existsSync(rejected))
  const hash = createHash('sha256').update(readFileSync(out)).digest('hex')
  console.log('PASS HTML', hash, out)
  return hash
}
