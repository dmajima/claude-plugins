// Skills that lie inside the project that they investigate.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { packaged } from '../../support/packaged.mjs'
import { base, commit, concurrency, env, open, plugin, project, put } from './helper.mjs'

// The folders that a bundle has, without the indexes that belong to the project there
const parts = (to, names = ['skills', 'agents', 'references', 'scripts']) => { for (const part of names) cpSync(join(plugin, part), join(to, part), { recursive: true, filter: path => !/references[\\/](?:CLAUDE|README)\.md$|scripts[\\/]CLAUDE\.md$/.test(path) }) }

describe('bundled', { concurrency }, () => {
  // Places that cannot install a plugin get its folders inside the project.
  test('skills that are bundled with the project do not answer its questions', async () => {
    const mine = { '.claude/references/notes.md': 'FreeLimit of the team\n', '.claude/references/CLAUDE.md': 'FreeLimit, see notes\n', '.claude/skills/other/SKILL.md': 'FreeLimit\n', '.claude/scripts/CLAUDE.md': 'FreeLimit: [deploy.sh](deploy.sh)\n', '.claude/scripts/deploy.sh': 'FreeLimit\n', '.claude/scripts/ledger/totals.mjs': 'FreeLimit\n', '.claude/references/types/kinds.md': 'FreeLimit\n', '.agents/references/types/kinds.md': 'FreeLimit\n', 'sevenxx/skills/recheck-findings/note.md': 'FreeLimit\n' }
    const root = project(mine), run = (...args) => execFileSync(process.execPath, [join(root, '.claude/scripts/ledger.mjs'), ...args, '--root', root], { env, encoding: 'utf8' })
    const files = [...Object.keys(mine), 'app.config', 'src/Shipping.cs'].sort()
    const found = new RegExp(`^Q1 unsorted: ${files.length} hit\\(s\\) in ${files.length} file\\(s\\)\\n` + files.map(path => path.replace(/[.]/g, '\\.') + ' \\(1\\)\\n.+').join('\\n'))
    // Once for each host. A folder that only has the same name is no copy.
    for (const home of ['.claude', '.agents']) parts(join(root, home))
    commit(root, 'bundle the skills')
    const task = /^task (\S+)$/m.exec(run('start', '--topic', 't'))[1], note = item => { put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify(item)); return run('add', '--task', task, '--notes', 'workspace/n.json') }
    note({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q1', find: 'claim-refuter' }, { id: 'S3', q: 'Q1', find: 'work.mjs' }] })
    assert.match(run('show', '--task', task, '--q', 'Q1'), found)
    run('report', '--task', task)
    for (const words of ['claim-refuter', 'work\\.mjs']) assert.match(readFileSync(join(root, '.agent/.local/work', task, 'report.md'), 'utf8'), new RegExp(`\\| S\\d \\| \`${words}\` \\| 全体 \\| \\d+ \\| 0 \\| この調査の道具自身のファイル \\d+ 件（`))
    // The plugin that is installed on this machine knows the copies as well.
    const search = { ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] }, t = await open(root); await t.add(search); assert.match(await t.do('show', '--q', 'Q1'), found)
    const other = project({ '.agents/references/report.md': 'FreeLimit\n' }), alone = await open(other); await alone.add(search); assert.match(await alone.do('show', '--q', 'Q1'), /^\.agents\/references\/report\.md \(1\)$/m)
  })

  // The scripts know their own files by name. Nothing that people may change or take away tells them.
  test('a bundle without any index, or with the ones of the project, stays out of a search', async () => {
    const indexes = ['scripts', 'references', 'references/types', 'references/sources', 'references/templates'].map(folder => `.claude/${folder}/CLAUDE.md`)
    for (const text of [null, '# Notes of the team\n']) {
      const root = project({ 'conf.ini': 'claim-refuter = x\n' }); parts(join(root, '.claude')); for (const path of indexes) { rmSync(join(root, path), { force: true }); if (text) put(root, path, text) } commit(root, 'bundle the skills')
      const run = (...args) => execFileSync(process.execPath, [join(root, '.claude/scripts/ledger.mjs'), ...args, '--root', root], { env, encoding: 'utf8' }), task = /^task (\S+)$/m.exec(run('start', '--topic', 't'))[1]
      put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'claim-refuter' }, { id: 'S2', q: 'Q1', find: 'password' }] })); run('add', '--task', task, '--notes', 'workspace/n.json')
      assert.match(run('show', '--task', task, '--q', 'Q1'), /^Q1 unsorted: 1 hit\(s\) in 1 file\(s\)\nconf\.ini \(1\)\n/, String(text))
    }
  })

  // Whoever takes over a newer version keeps the files that are gone from it. Up to 0.10 the scripts were among the references.
  test('what is left of an older bundle does not answer either', async () => {
    const mine = { '.claude/references/scripts/deploy.sh': 'FreeLimit\n', '.claude/references/hosts/ours.md': 'FreeLimit\n' }, root = project(mine), old = join(root, '.claude/references')
    cpSync(join(plugin, 'scripts'), join(old, 'scripts'), { recursive: true, filter: path => !path.includes('_shared') }); put(root, '.claude/references/scripts/ledger/words.mjs', '// FreeLimit\n')
    for (const name of ['CLAUDE', 'claude-code', 'codex']) put(root, `.claude/references/hosts/${name}.md`, 'FreeLimit\n')
    const t = await open(root); await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] })
    assert.match(await t.do('show', '--q', 'Q1'), /^Q1 unsorted: 4 hit\(s\) in 4 file\(s\)\n\.claude\/references\/hosts\/ours\.md \(1\)\n.+\n\.claude\/references\/scripts\/deploy\.sh \(1\)\n.+\napp\.config \(1\)\n.+\nsrc\/Shipping\.cs \(1\)/)
  })

  test('where the whole plugin lies in the project, its indexes belong to it as well', async () => {
    for (const target of ['claude-code', 'codex']) {
      const whole = project({ 'tools/inv/notes.md': 'investigation references/\n' }), home = join(whole, 'tools/inv'); cpSync(packaged('investigation', target), home, { recursive: true }); commit(whole, 'the whole plugin')
      const inside = (...args) => execFileSync(process.execPath, [join(home, 'scripts/ledger.mjs'), ...args, '--root', whole], { env, encoding: 'utf8' }), id = /^task (\S+)$/m.exec(inside('start', '--topic', 't'))[1]
      put(whole, `.agent/.local/work/${id}/workspace/n.json`, JSON.stringify({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'investigation references/' }] })); inside('add', '--task', id, '--notes', 'workspace/n.json')
      assert.match(readFileSync(join(home, 'references/CLAUDE.md'), 'utf8'), /investigation references\//); assert.match(inside('show', '--task', id, '--q', 'Q1'), /^Q1 unsorted: 1 hit\(s\) in 1 file\(s\)\ntools\/inv\/notes\.md \(1\)\n/, target)
    }
  })
})
