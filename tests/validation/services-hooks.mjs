// Evaluate only synthetic JSON on stdin. Never run any command found in a fixture.
import { spawnSync } from 'node:child_process'
import { readFileSync, readdirSync, mkdirSync, mkdtempSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
const bash = process.platform === 'win32' ? 'C:/Program Files/Git/bin/bash.exe' : 'bash'
const cwd = fileURLToPath(new URL('../../plugins/credentials-manager/', import.meta.url))
const home = mkdtempSync(join(tmpdir(), 'hooks-offline-'))
const folder = join(cwd, 'skills/credentials-manager/evals')
const fake = 'z'.repeat(40)
const pem = '-----BEGIN RSA ' + 'PRIVATE KEY-----'
const prompts = { 17: 'sk-' + fake, 24: 'Authorization: Bearer ' + fake, 43: pem }
// A valid plugin root must reach the notification branch, without installing either rule.
const config = join(home, 'config')
const project = join(home, 'project')
mkdirSync(config)
mkdirSync(project)
assert.ok(readFileSync(join(cwd, 'references/templates/rules/security/credentials-management.md'), 'utf8').trim())
const start = spawnSync(bash, ['--noprofile', '--norc', 'references/scripts/hooks/install_rule_template.sh'], {
  cwd, input: '{}', encoding: 'utf8', windowsHide: true, timeout: 10000,
  env: {
    PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
    LANG: 'C.UTF-8', MSYS_NO_PATHCONV: '1', CLAUDE_CONFIG_DIR: config.replaceAll('\\', '/'),
    CLAUDE_PROJECT_DIR: project.replaceAll('\\', '/'), CLAUDE_PLUGIN_ROOT: cwd.replaceAll('\\', '/')
  }
})
assert.equal(start.status, 0, start.stderr)
assert.equal(start.stderr, '')
const notification = JSON.parse(start.stdout).hookSpecificOutput
assert.equal(notification.hookEventName, 'SessionStart')
assert.match(notification.additionalContext, /認証情報を自動適用しません/)
assert.deepEqual(readdirSync(config), [])
assert.deepEqual(readdirSync(project), [])
assert.deepEqual(readdirSync(home).sort(), ['config', 'project'])
console.log('PASS SessionStart notification, both scopes unchanged')

let checked = 0
for (const f of readdirSync(folder).filter(f => /case-\d+_(pretooluse|prompt).*\.md$/.test(f))) {
  const id = Number(f.slice(5, 7))
  const hit = f.endsWith('_trigger.md')
  const cases = prompts[id] ? [JSON.stringify({ prompt: prompts[id] })] :
    readFileSync(join(folder, f), 'utf8').split('## 期待')[0].split('\n')
      .filter(l => l.includes('stdin') && l.includes('`{'))
      .map(l => l.split('`')[1].replaceAll('\\|', '|').replace('<PEM の先頭行>', pem)
        .replace(/<[^<>]+>/g, fake).replace(/ghp_\w+/, 'ghp_' + fake))
  if (id === 45) cases.push(cases[0].replace('RSA PRIVATE KEY', 'PGP PRIVATE KEY BLOCK'))
  assert.ok(cases.length, f)
  for (const input of cases) {
    if (input !== '{not json') JSON.parse(input)
    const name = prompts[id] ? 'detect_credentials_in_prompt.sh' : 'preempt_credentials_check.sh'
    const r = spawnSync(bash, ['--noprofile', '--norc', 'references/scripts/hooks/' + name], {
      cwd, input, encoding: 'utf8', windowsHide: true, timeout: 10000,
      env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home, MSYS_NO_PATHCONV: '1' }
    })
    assert.equal(r.status, 0, r.stderr)
    assert.equal(r.stderr, '', f)
    assert.equal(Boolean(r.stdout.trim()), hit, f)
    if (hit) {
      assert.ok(!r.stdout.includes(fake) && !r.stdout.includes(pem), f)
      const hook = JSON.parse(r.stdout).hookSpecificOutput
      assert.equal(hook.hookEventName, prompts[id] ? 'UserPromptSubmit' : 'PreToolUse')
      assert.ok(hook.additionalContext)
    }
    checked++
  }
  console.log(id, cases.length, hit ? 'notify' : 'silent')
}
assert.ok(checked >= 40)
console.log('PASS synthetic hook inputs', checked)
