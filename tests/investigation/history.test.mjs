// The history of a repository, as far as an investigation needs it.
import assert from 'node:assert/strict'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { commit, git, open, project, put, source } from './helper.mjs'

const short = id => id.slice(0, 10), listed = out => out.trim().split('\n').map(row => row.slice(0, 10))

describe('history', { concurrency: 8 }, () => {
  test('finds the commit that brought a word, changed a line or belongs to a file under its old name', async () => {
    const root = project(), first = git(root, 'rev-parse', 'HEAD')
    put(root, 'src/Shipping.cs', source.replace('550', '600')); const fee = commit(root, 'raise the fee')
    git(root, 'mv', 'src/Shipping.cs', 'src/Fee.cs'); const moved = commit(root, 'rename')
    put(root, 'docs/spec.md', 'free from 8000\n'); const spec = commit(root, 'docs')
    const t = await open(root), look = (...args) => t.do('history', ...args)
    assert.deepEqual(listed(await look()), [spec, moved, fee, first].map(short))
    assert.deepEqual(listed(await look('--path', 'src/Fee.cs')), [moved, fee, first].map(short))
    assert.deepEqual(listed(await look('--path', join(root, 'src/Fee.cs'), '--lines', '6')), [fee, first].map(short))
    assert.deepEqual(listed(await look('--path', 'src/Fee.cs', '--lines', '1-3')), [first].map(short))
    assert.deepEqual(listed(await look('--find', '600')), [fee].map(short))
    assert.deepEqual(listed(await look('--find', '8000', '--path', 'docs')), [spec].map(short))
    assert.deepEqual(listed(await look('--at', fee.slice(0, 9))), [fee, first].map(short))
    assert.match(await look('--limit', '2'), /^\w{10} \d{4}-\d\d-\d\d docs\n\w{10} .+ rename\n\.\.\. there are older ones\. Raise --limit/)
    // Nothing found is no answer while the question was put in the wrong way.
    assert.equal((await look('--path', 'none.txt')).trim(), 'no commit fits. There is no none.txt in this version')
    assert.equal((await look('--path', 'SRC/fee.cs')).trim(), 'no commit fits. Upper and lower case matter: src/Fee.cs')
    assert.equal((await look('--find', 'neverThere')).trim(), 'no commit fits')
    assert.match(await look('--find', '送料'), /^no commit fits\. Git looks for "送料" in UTF-8 only, and a file in Shift_JIS or EUC-JP never matches\. Search for a word of ASCII letters/)
    assert.match(await look('--commit', fee), new RegExp(`^${short(fee)} \\d{4}-\\d\\d-\\d\\d\nraise the fee\nchanged:\n  M src/Shipping\\.cs$`, 'm'))
    assert.match(await look('--commit', moved), /^ {2}R100 src\/Shipping\.cs src\/Fee\.cs$/m)
    const patch = await look('--commit', fee, '--path', 'src/Shipping.cs')
    assert.ok(patch.includes('-    return total >= limit ? 0 : 550;') && patch.includes('+    return total >= limit ? 0 : 600;'))
  })

  test('hides secrets and addresses, and names nobody', async () => {
    const value = ['h1st', 'oryKey', 99].join(''), root = project({ 'conf/app.yml': 'name: a\n' })
    put(root, '.env', `API_TOKEN=${value}\n`); put(root, 'conf/app.yml', `name: a\ndb_password: ${value}\n`); put(root, 'conf/server.pem', 'x\n')
    const id = commit(root, `set password=${value} for ops@corp-example.test\n\nAsk ops@corp-example.test, token ${value}`)
    const t = await open(root), all = await t.do('history') + await t.do('history', '--commit', id) + await t.do('history', '--commit', id, '--path', 'conf/app.yml') + await t.do('history', '--commit', id, '--path', '.env')
    assert.ok(!all.includes(value) && !all.includes('ops@corp') && !all.includes('Fixture Author'), all)
    assert.ok(all.includes('+db_password: ****') && all.includes('+API_TOKEN=****'))
    await t.refuse(/files that hold secrets are not shown: conf\/server\.pem/, 'history', '--commit', id, '--path', 'conf/server.pem')
  })

  test('looks into a copy, and says where its history was cut off', async () => {
    const origin = project(), first = git(origin, 'rev-parse', 'HEAD')
    put(origin, 'app.config', '<add key="FreeLimit" value="9000" />\n'); const last = commit(origin, 'raise the limit')
    const root = project(), t = await open(root)
    await t.do('copy', '--from', origin, '--as', 'api'); await t.do('copy', '--from', origin, '--as', 'cut', '--history', 'none')
    const path = `.agent/.local/work/${t.task}/workspace/repos/api/app.config`
    assert.deepEqual(listed(await t.do('history', '--repo', 'api', '--path', path)), [last, first].map(short))
    assert.match(await t.do('history', '--repo', 'cut'), new RegExp(`^${short(last)} .+ raise the limit \\(the history of this copy begins here`))
    const cut = await t.do('history', '--repo', 'cut', '--commit', last)
    assert.ok(cut.includes('the history of this copy begins here') && cut.includes('raise the limit') && !cut.includes('changed:'))
    await t.refuse(/the history of this copy begins with/, 'history', '--repo', 'cut', '--commit', last, '--path', 'app.config')
  })

  test('says that numbers of lines count in the last commit', async () => {
    const root = project(), t = await open(root), path = 'src/Shipping.cs', told = /^src\/Shipping\.cs has changes that are not committed\. These numbers count in the last commit, where other words may stand at 4-5$/m
    assert.doesNotMatch(await t.do('history', '--path', path, '--lines', '4-5'), told); put(root, path, '// new\n' + source); assert.match(await t.do('history', '--path', path, '--lines', '4-5'), told)
    assert.doesNotMatch(await t.do('history', '--path', path), told); assert.doesNotMatch(await t.do('history', '--path', path, '--lines', '4-5', '--at', 'main'), told)
  })

  test('explains what it cannot do', async () => {
    const root = project(), t = await open(root)
    for (const [pattern, ...args] of [[/--lines goes with --path, and without --find/, '--lines', '1'], [/--lines goes with --path, and without --find/, '--lines', '1', '--path', 'app.config', '--find', 'x'], [/give --find one short word/, '--find', ' '], [/unknown repo name: api/, '--repo', 'api'],
      [/--commit goes with --path only/, '--commit', 'HEAD', '--find', 'x'], [/unknown revision: gone/, '--commit', 'gone'], [/invalid --limit/, '--limit', '0'], [/does not change docs\/none\.md/, '--commit', 'HEAD~0', '--path', 'docs/none.md'], [/invalid path/, '--path', '../x'], [/git log failed: .*(?:has only|no path)/, '--path', 'app.config', '--lines', '90-95']]) await t.refuse(pattern, 'history', ...args)
  })
})
