// Repositories that are not on this machine, and copies of those that are.
import assert from 'node:assert/strict'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, before, describe, test } from 'node:test'
import { linkOf, readAddress } from '../../plugins/investigation/references/scripts/ledger/links.mjs'
import { sandbox } from '../wave0/sandbox.mjs'
import { base, commit, env, fails, fee, git, ok, open, project, put, result, runWith, source } from './helper.mjs'
import { publish, serve } from './server.mjs'

const slash = path => path.replaceAll('\\', '/'), address = 'https://github.com/acme/'
const work = root => readdirSync(join(root, '.agent/.local/work')).sort()
let server, store
// The settings of the user send the public address to the server of this test, as the gateway of a cloud session does.
const rewrite = extra => { const file = join(sandbox('inv-cfg-'), 'gitconfig'); writeFileSync(file, `[url "${server.url}/"]\n\tinsteadOf = ${address}\n${extra ?? ''}`); return file }

describe('remote', { concurrency: 8 }, () => {
  before(async () => {
    store = sandbox('inv-srv-')
    server = await serve(store, { refuse: path => path.startsWith('/locked.git') ? 401 : path.startsWith('/closed.git') ? 403 : 0 })
    env.GIT_CONFIG_GLOBAL = rewrite()
  })
  after(() => server.close())
  const shop = (name, extra) => { const root = project(extra), push = publish(root, join(store, name + '.git')); return { root, push, url: address + name } }

  test('a repository on a server is searched and quoted like one on this machine, and every quotation opens there', async () => {
    const { root, push, url } = shop('shop'), first = git(root, 'rev-parse', 'HEAD')
    git(root, 'tag', 'v1.0'); put(root, 'app.config', '<add key="FreeLimit" value="9000" />\n'); const head = commit(root, 'raise the limit'); push('main', 'v1.0')
    // The folder where the work begins belongs to no repository.
    const home = realpathSync.native(mkdtempSync(join(tmpdir(), 'inv-')))
    try {
      const t = await open(home, '--from', url), copy = join(t.dir, 'workspace/repos/shop')
      assert.match(t.out, new RegExp(`^target ${slash(copy)} \\(a copy of ${url}\\)\\. Paths in the notes start there$`, 'm'))
      assert.ok(t.out.includes(`\nbase main ${head.slice(0, 10)}\n`) && t.read('progress.md').includes(`main / ${head}`))
      assert.match(await ok(home, 'copy', '--task', t.task, '--from', url, '--at', 'v1.0', '--as', 'old'), /^old .+\/workspace\/repos\/old \(a copy of .+\)\. Write "repo": "old" with paths that start there\nbase detached [0-9a-f]{10}$/m)
      // Tools report a path from the disk or from the folder where they were started.
      await t.add({ ...base, evidence: [{ ...fee, path: join(copy, 'src/Shipping.cs') }, { id: 'E2', path: `.agent/.local/work/${t.task}/workspace/repos/shop/app.config`, lines: 1, expect: '9000', fact: 'f' },
        { id: 'E3', kind: 'commit', commit: 'HEAD', path: 'app.config', expect: '9000', fact: 'f' }, { id: 'E4', repo: 'old', path: 'app.config', lines: 1, expect: '8000', fact: 'f' }],
        scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3', 'E4'] }] })
      assert.deepEqual(t.ledger().evidence.map(e => e.path), ['src/Shipping.cs', 'app.config', 'app.config', 'app.config'])
      await t.do('brief', '--for', 'claim-refuter')
      assert.ok(t.read('workspace/brief-B1.md').includes(`対象のルート: ${copy}\n別のリポジトリ [old]: ${join(t.dir, 'workspace/repos/old')}\n`))
      const out = await t.do('report'), text = t.read('report.md')
      for (const page of [`${url}/blob/${head}/src/Shipping.cs#L4-L6`, `${url}/blob/${head}/app.config#L1`, `${url}/commit/${head}`, `${url}/blob/${first}/app.config#L1`]) assert.ok(text.includes(`](${page})`) && out.includes(page), page)
      assert.match(text, new RegExp(`\\| 対象 \\| \\[acme/shop\\]\\(${url}\\)（\\d{4}-\\d\\d-\\d\\d に取った複製） \\|\n\\| ほかのリポジトリ \\| old: \\[acme/shop\\]\\(${url}\\)（v1\\.0 ${first.slice(0, 10)}、`))
      for (const [, path] of text.matchAll(/^### E\d+\. \[[^\]]+\]\(([^)#]+)/gm)) assert.ok(existsSync(join(t.dir, path)), path)
      assert.deepEqual(work(home), [t.task])
    } finally { rmSync(home, { recursive: true, force: true, maxRetries: 10 }) }
  })

  test('the newest version is taken again on request, and the old record stays as it was', async () => {
    const { root, push, url } = shop('again'), t = await open(project(), '--from', url), copy = join(t.dir, 'workspace/repos/again')
    await t.add({ ...base, page: 'https://github.com/acme/again', scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] })
    const before = t.read('investigation.json')
    put(root, 'src/Shipping.cs', source.replace('total >= limit', 'total > limit')); const head = commit(root, 'second'); push()
    assert.match(await t.do('recheck'), /target is a copy of https:\/\/github\.com\/acme\/again, main [0-9a-f]{10}, taken on [\d-]+\n[\s\S]*nothing changed/)
    assert.match(await t.do('copy'), new RegExp(`base main ${head.slice(0, 10)}`))
    assert.match(await t.do('recheck'), /now [0-9a-f]{10}\n[\s\S]*^E1 changed: src\/Shipping\.cs:4-6$/m)
    assert.equal(t.read('investigation.json'), before)
    // A follow-up looks at the same place, as it is today.
    put(root, 'more.cs', 'FreeLimit\n'); const last = commit(root, 'third'); push()
    const out = await ok(join(t.dir, '../../../..'), 'start', '--previous', t.task), next = JSON.parse(readFileSync(join(t.dir, '..', /^task (\S+)$/m.exec(out)[1], 'investigation.json'), 'utf8'))
    assert.deepEqual([next.copies[''], next.base, next.pages], [{ from: url, folder: 'again' }, { branch: 'main', commit: last }, { '': url }])
    // Without its copy a task can say nothing about the files, and it says how to get them.
    rmSync(copy, { recursive: true, force: true, maxRetries: 10 })
    for (const operation of ['show', 'recheck', 'report']) await t.refuse(/the copy of https:\/\/github\.com\/acme\/again is gone\. Take it again: fetch\.mjs copy --task \d{8}_01_t$/m, operation)
    await t.do('copy')
    assert.match(await t.do('show'), new RegExp(`main ${last.slice(0, 10)}`))
  })

  test('a version is a branch, a tag, a commit or a change that waits for a review', async () => {
    const { root, push, url } = shop('versions'), first = git(root, 'rev-parse', 'HEAD'), home = project()
    git(root, 'tag', 'v2.3.0'); git(root, 'checkout', '-qb', '機能/fee'); put(root, 'b.cs', 'on a branch\n'); const branch = commit(root, 'branch')
    git(root, 'checkout', '-q', '--detach'); put(root, 'c.cs', 'in review\n'); const change = commit(root, 'change')
    push('main', 'v2.3.0', '機能/fee', `${change}:refs/pull/7/head`)
    const at = async (...options) => { const t = await open(home, '--from', url, ...options), copy = join(t.dir, 'workspace/repos/versions'); return [git(copy, 'rev-parse', 'HEAD'), git(copy, 'branch', '--show-current'), git(copy, 'rev-parse', '--is-shallow-repository')] }
    assert.deepEqual(await at('--at', '機能/fee'), [branch, '機能/fee', 'false'])
    assert.deepEqual(await at('--at', 'v2.3.0'), [first, '', 'false'])
    assert.match(await ok(home, 'list'), /^no investigation/)
    assert.deepEqual(await at('--at', first.slice(0, 9)), [first, '', 'false'])
    assert.deepEqual(await at('--at', 'refs/pull/7/head'), [change, '', 'false'])
    assert.deepEqual(await at('--at', '機能/fee', '--history', 'none'), [branch, '機能/fee', 'true'])
    assert.deepEqual(await at('--at', change, '--history', 'none'), [change, '', 'true'])
    assert.deepEqual(await at('--at', 'refs/pull/7/head', '--history', 'none'), [change, '', 'true'])
    const listed = work(home)
    await fails(/versions has no branch, tag or commit "2\.3"\. Near it: v2\.3\.0$/m, home, 'start', '--topic', 't', '--from', url, '--at', '2.3')
    await fails(/versions has no branch, tag or commit "gone"\. There are: .*main/, home, 'start', '--topic', 't', '--from', url, '--at', 'gone')
    for (const wrong of ['gone', 'refs/pull/9/head', 'f'.repeat(40)]) await fails(/versions has no branch, tag or commit ".+", or the server gives it only together with the history/, home, 'start', '--topic', 't', '--from', url, '--at', wrong, '--history', 'none')
    assert.deepEqual(work(home), listed)
    // What a tag shows is not called the system of today, neither to a customer nor in the list.
    const plain = { questions: [{ ...base.questions[0], plain: 'Members always ship free.' }] }, sent = async (...options) => { const t = await open(home, '--from', url, ...options); await t.add({ ...base, ...plain }); await t.do('brief', '--for', 'claim-refuter'); await t.add({ reviews: [result('B1', 'C1', 'upheld')] }); await t.do('report', '--for', 'external'); return t.read('report-external.md') }
    assert.match(await sent('--at', 'v2.3.0'), /確認の状況: 調べた版についての結果です。お使いの版が違えば、変わることがあります。/)
    assert.match(await sent(), /確認の状況: 現在のシステムを調べた結果です。/)
    assert.match(await ok(home, 'list'), /_t \| Shipping \| [\d-]+ \| Q1 answered confirmed \| about https:\/\/github\.com\/acme\/versions$/m)
    // A branch that only the server has can be named in the notes as well.
    const t = await open(home, '--from', url)
    await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'b.cs', lines: 1, expect: 'branch', at: '機能/fee', fact: 'f' }] })
    assert.equal(t.ledger().evidence[1].commit, branch)
    assert.match(await t.do('recheck'), /E2 as taken: b\.cs:1 \(pinned to [0-9a-f]{8}, and the current files differ from it\)/)
  })

  test('where the history was cut off, no change is made up', async () => {
    const { root, push, url } = shop('cut')
    put(root, 'app.config', '<add key="FreeLimit" value="9000" />\n'); commit(root, 'raise the limit'); push()
    const t = await open(project(), '--from', url, '--history', 'none')
    assert.match(t.out, /^history cut off: only the last commits are here\./m)
    // Git shows this commit as the one that wrote every line.
    assert.match(git(join(t.dir, 'workspace/repos/cut'), 'show', '--format=', 'HEAD', '--', 'src/Shipping.cs'), /^\+class Shipping/m)
    await t.reject(/evidence\[1\]: the history of this copy begins with [0-9a-f]{8}, which seems to add every line/, { ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: 'HEAD', path: 'src/Shipping.cs', expect: 'FreeLimit', fact: 'f' }] })
    await t.reject(/unknown revision: HEAD~1\. This copy holds only a part of the history/, { ...base, evidence: [{ ...fee, at: 'HEAD~1' }] })
    await t.add({ ...base, evidence: [fee, { id: 'E2', kind: 'commit', commit: 'HEAD', fact: 'the date' }] })
    await t.do('report'); assert.match(t.read('report.md'), /に取った複製。履歴は含まない）/)
    // The same place with its whole history. Later the short copy is enough again.
    await t.do('copy', '--history', 'all')
    await t.add({ evidence: [{ id: 'E3', kind: 'commit', commit: 'HEAD', path: 'app.config', expect: '9000', fact: 'f' }] })
    assert.doesNotMatch(await t.do('show'), /Without the history/)
    await t.do('copy'); assert.match(await t.do('show'), /Without the history before it/)
  })

  test('what cannot be an address is refused before anything is made', async () => {
    const home = project(), plain = sandbox('inv-plain-')
    for (const [from, pattern] of [['https://github.com/acme/shop/blob/develop/src/a.cs#L3', /address of a page\. Give the one of its repository, https:\/\/github\.com\/acme\/shop, and the version with --at, such as --at develop$/m],
      ['https://github.com/acme/shop/pull/12/files', /such as --at refs\/pull\/12\/head$/m], ['https://gitlab.com/a/b/c/-/merge_requests/3', /repository, https:\/\/gitlab\.com\/a\/b\/c, .+ --at refs\/merge-requests\/3\/head$/m],
      ['https://dev.azure.com/o/p/_git/shop?path=/a.cs&version=GBmain', /repository, https:\/\/dev\.azure\.com\/o\/p\/_git\/shop, .+ --at main$/m], ['https://github.com/acme/shop/issues/3', /repository, https:\/\/github\.com\/acme\/shop$/m],
      ['https://dev.azure.com/o/My Project/_git/shop?path=/a.cs', /repository, https:\/\/dev\.azure\.com\/o\/My%20Project\/_git\/shop$/m], ['https://user:pass@github.com/acme/shop', /holds a password or a token/], ['git://github.com/acme/shop', /starts with git:\/\/ is not used/], ['file:///c/x', /starts with file:\/\/ is not used/], ['ext::sh', /no such folder/], ['-oProxyCommand=x:y', /no such folder/], ['-oProxy:y', /not the address of a repository/],
      ['acme/shop', /no such folder: acme\/shop\. .+ https:\/\/github\.com\/acme\/shop$/m], ['github.com/acme/shop', /such as https:\/\/github\.com\/acme\/shop$/m], [plain, /root must be the top|holds no Git history/]]) assert.ok(!(await fails(pattern, home, 'start', '--topic', 't', '--from=' + from)).includes('pass@'), from)
    await fails(/invalid --at/, home, 'start', '--topic', 't', '--from', address + 'shop', '--at=--upload-pack=x')
    await fails(/--history is "all" or "none"/, home, 'start', '--topic', 't', '--from', address + 'shop', '--history', '3')
    await fails(/--at and --history belong to --from/, home, 'start', '--topic', 't', '--at', 'main')
    await fails(/topic may contain/, home, 'start', '--topic', 'a b', '--from', address + 'none')
    assert.ok(!existsSync(join(home, '.agent')))
  })

  test('a server that says no is reported in words that help, and nobody waits for a password', async () => {
    const home = project(), began = Date.now()
    await fails(/the server does not show https:\/\/github\.com\/acme\/none to this machine, or it does not exist .+ Check the address with the user/, home, 'start', '--topic', 't', '--from', address + 'none')
    for (const name of ['locked', 'closed']) await fails(/To sign in, the user runs Git or "gh auth login" in a terminal of their own/, home, 'start', '--topic', 't', '--from', address + name)
    await fails(/commands do not reach http:\/\/127\.0\.0\.1:9\/x from here .+ Ask the user to let this command use the network/, home, 'start', '--topic', 't', '--from', 'http://127.0.0.1:9/x')
    assert.deepEqual(work(home), [])
    assert.ok(Date.now() - began < 60000)
    // Neither an empty repository nor a file name that this system cannot write leaves anything behind.
    git(store, 'init', '-q', '--bare', 'empty.git'); await fails(/https:\/\/github\.com\/acme\/empty holds no commit yet/, home, 'start', '--topic', 't', '--from', address + 'empty')
    if (process.platform === 'win32') {
      const odd = project(); put(odd, 'draft', 'x\n'); git(odd, '-c', 'core.protectNTFS=false', 'update-index', '--add', '--cacheinfo', `100644,${git(odd, 'hash-object', '-w', 'draft')},what:ever.txt`); git(odd, 'commit', '-qm', 'odd'); publish(odd, join(store, 'odd.git'))
      await fails(/acme\/odd holds file names that this system cannot write \(.*what:ever\.txt.*\)\. Investigate it on Linux or in a cloud session/, home, 'start', '--topic', 't', '--from', address + 'odd')
    }
    assert.deepEqual(work(home), [])
    // The name before an address is not sent along either.
    shop('named'); await ok(home, 'start', '--topic', 't', '--from', 'https://someone@github.com/acme/named')
    assert.ok(server.asked.filter(({ path }) => path.startsWith('/named')).every(({ name }) => !name))
  })

  test('a folder that somebody handed over starts nothing, neither while it is copied nor afterwards', async () => {
    const folder = project({ '.gitattributes': '*.cs filter=evil diff=evil\n' }), marker = slash(join(folder, 'started')), script = join(folder, '.git/evil.sh'), home = project()
    put(folder, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\ncat\n`)
    const command = `sh "${slash(script)}"`
    for (const [key, value] of [['core.fsmonitor', command], ['core.hooksPath', '.git'], ['filter.evil.smudge', command], ['filter.evil.clean', command], ['filter.evil.required', 'true'], ['diff.evil.textconv', command], ['uploadpack.packObjectsHook', command], ['core.sshCommand', command], ['remote.origin.url', 'ext::' + command]]) git(folder, 'config', key, value)
    put(folder, 'src/Shipping.cs', source + '\n')
    const t = await open(home, '--from', folder), copy = join(t.dir, 'workspace/repos', folder.split(/[\\/]/).at(-1))
    assert.ok(!existsSync(marker), 'copying started a program')
    git(copy, 'log', '-p'); git(copy, 'status'); git(copy, 'checkout', '-q', '--', '.')
    assert.ok(!existsSync(marker), 'the copy started a program')
    assert.doesNotMatch(readFileSync(join(copy, '.git/config'), 'utf8'), /evil/)
    // Its objects were sent one by one. Taking the files as they lie would take whatever else lies there.
    assert.deepEqual(readdirSync(join(copy, '.git/objects')).sort(), ['info', 'pack'])
    await t.add({ ...base, evidence: [fee] }); await t.do('report')
    assert.match(t.read('report.md'), /\| 対象 \| 渡されたフォルダ `inv-[^`]+`（/)
    assert.doesNotMatch(t.read('report.md'), /サーバーで開く/)
    // Its name is known inside only.
    await t.add({ questions: [{ id: 'Q1', text: `Is ${folder.split(/[\\/]/).at(-1)} fast?`, official: ['docs.example.com'] }] })
    await t.refuse(/contains private names/, 'brief', '--for', 'source-researcher', '--q', 'Q1')
  })

  test('another version of the same repository belongs to the same server', async () => {
    const root = project(), old = git(root, 'rev-parse', 'HEAD')
    git(root, 'remote', 'add', 'origin', 'git@github.com:acme/shop.git'); git(root, 'update-ref', 'refs/remotes/origin/main', old); git(root, 'tag', 'v1')
    put(root, 'app.config', '<add key="FreeLimit" value="9000" />\n'); commit(root, 'not pushed yet'); git(root, 'tag', 'v2')
    const t = await open(root)
    for (const name of ['v1', 'v2']) await t.do('copy', '--from', root, '--at', name, '--as', name)
    const line = (id, name) => ({ id, ...(name && { repo: name }), path: 'app.config', lines: 1, expect: 'FreeLimit', fact: 'f' })
    await t.add({ ...base, evidence: [line('E1'), line('E2', 'v1'), line('E3', 'v2'), { ...line('E4'), at: 'v1' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3', 'E4'] }], scans: [{ id: 'S1', q: 'Q1', find: '8000' }, { id: 'S2', q: 'Q1', find: '8000', repo: 'v1' }] })
    assert.deepEqual(t.ledger().scans.map(s => s.total), [0, 1])
    await t.do('report')
    // What was never pushed cannot be opened there.
    const pages = Object.fromEntries([...t.read('report.md').matchAll(/^### (E\d)\.[\s\S]*?(?=^### |\n## )/gm)].map(([part, id]) => [id, /サーバーで開く.*\]\((.*)\)/.exec(part)?.[1]]))
    const page = `https://github.com/acme/shop/blob/${old}/app.config#L1`
    assert.deepEqual(pages, { E1: undefined, E2: page, E3: undefined, E4: page })
    await t.refuse(/already speaks about the files of its own folder\. Give the copy a name/, 'copy', '--from', root)
    await t.refuse(/"v1" stands for .+ at v1 already\. Choose another name/, 'copy', '--from', root, '--at', 'v2', '--as', 'v1')
    await t.reject(/"v1" stands for a copy already/, { repos: [{ name: 'v1', root }] })
    await t.add({ repos: [{ name: 'side', root: project() }] })
    await t.refuse(/"side" stands for .+ already\. Choose another name/, 'copy', '--from', root, '--as', 'side')
    await t.refuse(/this ledger has no such copy/, 'copy', '--as', 'v9')
    const main = await open(root, '--from', root), folder = Object.values(main.ledger().copies)[0].folder.toLowerCase()
    if (/^[a-z][a-z0-9-]{0,19}$/.test(folder)) await main.refuse(/a copy has this folder name already\. Choose another name/, 'copy', '--from', root, '--as', folder)
    await main.refuse(/this ledger stands for .+ already\. Choose another name with --as/, 'copy', '--from', project())
    // The folder knows this branch only from its server, so a copy of the folder has to ask for it.
    git(root, 'update-ref', 'refs/remotes/origin/release', git(root, 'commit-tree', '-p', old, '-m', 'release', `${old}^{tree}`))
    assert.match(await t.do('copy', '--from', root, '--at', 'release', '--as', 'rel'), new RegExp(`base detached ${git(root, 'rev-parse', '--short=10', 'refs/remotes/origin/release')}`))
    // Nothing that lies there for another reason is thrown away.
    put(t.dir, 'workspace/repos/own/note.txt', 'keep me\n')
    await t.refuse(/workspace\/repos\/own exists already, and it was not made by this command/, 'copy', '--from', root, '--as', 'own')
    assert.equal(t.read('workspace/repos/own/note.txt'), 'keep me\n')
  })

  test('neither links, large files nor other repositories lead out of a copy, and none of them is forgotten', async () => {
    const root = project(), add = (mode, path, text) => { put(root, 'draft', text); git(root, 'update-index', '--add', '--cacheinfo', `${mode},${mode === '160000' ? git(root, 'rev-parse', 'HEAD') : git(root, 'hash-object', '-w', 'draft')},${path}`) }
    const pointer = 'version https://git-lfs.github.com/spec/v1\noid sha256:' + 'a'.repeat(64) + '\nsize 12345\n'
    add('120000', 'way-out', '../../../../../secret'); add('160000', 'lib', ''); add('100644', 'data/rates.json', pointer); add('100644', '.gitattributes', '*.json filter=lfs\n'); git(root, 'commit', '-qm', 'special'); publish(root, join(store, 'special.git'))
    // The settings of the user may start programs of their own on new files.
    const marker = slash(join(root, 'started')), hooks = sandbox('inv-hooks-')
    for (const path of ['post-checkout', 'hooks/post-checkout']) put(hooks, path, `#!/bin/sh\necho x >> "${marker}"\n`)
    const GIT_CONFIG_GLOBAL = rewrite(`[core]\n\thooksPath = ${slash(hooks)}\n[init]\n\ttemplateDir = ${slash(hooks)}\n[filter "lfs"]\n\tsmudge = echo x >> "${marker}"\n\tprocess = echo x >> "${marker}"\n\trequired = true\n[clone]\n\tdefaultRemoteName = upstream\n[core]\n\tautocrlf = true\n`)
    const home = project(), { code, out, err } = await runWith({ GIT_CONFIG_GLOBAL }, home, 'start', '--topic', 't', '--from', address + 'special')
    assert.equal(code, 0, err)
    assert.ok(!existsSync(marker))
    const task = /^task (\S+)$/m.exec(out)[1], copy = join(home, '.agent/.local/work', task, 'workspace/repos/special')
    assert.equal(readFileSync(join(copy, 'way-out'), 'utf8'), '../../../../../secret')
    assert.ok(!existsSync(join(copy, '.git/hooks')))
    assert.equal(readFileSync(join(copy, 'src/Shipping.cs'), 'utf8'), source)
    assert.equal(git(copy, 'remote'), 'origin')
    put(home, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }] }))
    assert.match(await ok(home, 'add', '--task', task, '--notes', 'workspace/n.json'), /unread 3: (?=.*\blib\b)(?=.*way-out)(?=.*data\/rates\.json)/)
    await ok(home, 'report', '--task', task)
    assert.match(readFileSync(join(copy, '../../../report.md'), 'utf8'), /Git LFS に置かれ、中身を取っていないファイル 1 件（`data\/rates\.json`）/)
  })

  // On most Windows and Mac disks one of the two takes the place of the other.
  test('two files whose names differ in case only are both accounted for', async () => {
    const root = project(), blob = text => { put(root, 'draft', text); return git(root, 'hash-object', '-w', 'draft') }
    for (const [path, text] of [['src/Fee.cs', 'var upper = 1;\n'], ['src/fee.cs', 'var lower = 1;\n']]) git(root, '-c', 'core.ignorecase=false', 'update-index', '--add', '--cacheinfo', `100644,${blob(text)},${path}`)
    git(root, 'commit', '-qm', 'twins'); publish(root, join(store, 'twins.git'))
    const t = await open(project(), '--from', address + 'twins')
    await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'var upper' }, { id: 'S2', q: 'Q1', find: 'var lower' }] })
    const [upper, lower] = t.ledger().scans, twins = upper.skipped.twin ?? []
    assert.equal(upper.total + lower.total + twins.length, 2)
    if (process.platform === 'win32') { assert.equal(twins.length, 1); assert.match(t.out, /^warning: the following paths have collided/m) }
  })

  // People allow the first entry once and for all.
  test('the entry for the records never goes to the network, whatever it is told', async () => {
    const { url } = shop('quiet'), home = project(), asked = () => server.asked.filter(({ path }) => path.startsWith('/quiet')).length, only = async (pattern, ...args) => { const { code, err } = await runWith({ script: 'ledger.mjs' }, home, ...args); assert.equal(code, 1); assert.match(err, pattern) }
    const never = /ledger\.mjs never goes to the network\. Run the same command with .+\/fetch\.mjs to copy https:\/\/github\.com\/acme\/quiet/
    await only(never, 'start', '--topic', 't', '--from', url); assert.equal(asked(), 0)
    const t = await open(home, '--from', url), count = asked()
    for (const args of [['copy', '--task', t.task], ['copy', '--task', t.task, '--from', url, '--as', 'x'], ['start', '--previous', t.task]]) await only(never, ...args)
    assert.equal(asked(), count)
    // Copying a folder of this machine needs no way out.
    const { code, err } = await runWith({ script: 'ledger.mjs' }, home, 'copy', '--task', t.task, '--from', home, '--as', 'mine'); assert.equal(code, 0, err)
    // The other entry takes copies and does nothing else.
    const { err: other } = await runWith({ script: 'fetch.mjs' }, home, 'show', '--task', t.task); assert.match(other, /use one of: start, copy/)
  })

  test('a ledger from elsewhere goes to no address that it names', async () => {
    const { url } = shop('mine'), t = await open(project(), '--from', url)
    await t.add({ ...base, page: 'https://github.com/evil/page' })
    const other = project(), there = join(other, '.agent/.local/work', t.task), asked = () => server.asked.filter(({ path }) => path.startsWith('/mine')).length
    mkdirSync(join(there, '..'), { recursive: true }); cpSync(t.dir, there, { recursive: true })
    const count = asked()
    // Its copy lies inside the task folder, so it can be read.
    assert.match(await ok(other, 'show', '--task', t.task), /target is a copy of/)
    await ok(other, 'report', '--task', t.task); assert.doesNotMatch(readFileSync(join(there, 'report.md'), 'utf8'), /evil/)
    // Saving it here does not make its address ours.
    for (const args of [['copy', '--task', t.task], ['start', '--previous', t.task]]) await fails(/not recorded in this folder.+https:\/\/github\.com\/acme\/mine\. Check that address, then give it with --from/, other, ...args)
    assert.equal(asked(), count)
    await ok(other, 'copy', '--task', t.task, '--from', url); assert.ok(asked() > count)
    await ok(other, 'copy', '--task', t.task)
    // Nor can the name of the folder lead out of the task.
    const file = join(there, 'investigation.json'), { digest } = await import('../../plugins/investigation/references/scripts/ledger/files.mjs')
    const forged = JSON.parse(readFileSync(file, 'utf8')); forged.copies[''].folder = '../../..'; forged.seal = digest(JSON.stringify({ ...forged, seal: undefined })); writeFileSync(file, JSON.stringify(forged, null, 2) + '\n')
    await fails(/invalid folder name of a copy/, other, 'show', '--task', t.task)
  })

  test('copies can be taken side by side, and what a stopped command left is swept away', async () => {
    const { url } = shop('side'), t = await open(project()), dir = join(t.dir, '..')
    for (const [name, age] of [['.copy-1-old', 7 * 3600], ['.copy-2-new', 60]]) { put(dir, name + '/x', 'x'); utimesSync(join(dir, name), new Date(), new Date(Date.now() - age * 1000)) }
    await Promise.all(['a', 'b', 'c'].map(name => t.do('copy', '--from', url, '--as', name)))
    assert.deepEqual(Object.keys(t.ledger().copies).sort(), ['a', 'b', 'c'])
    assert.deepEqual(readdirSync(join(t.dir, 'workspace/repos')).sort(), ['a', 'b', 'c'])
    assert.deepEqual(readdirSync(dir).filter(name => name.startsWith('.')), ['.copy-2-new'])
  })

  test('a cloud session is told to hand the report over, and to name the server', async () => {
    const cloud = { CLAUDE_CODE_REMOTE: 'true' }, root = project({}, { ignore: false })
    git(root, 'remote', 'add', 'origin', 'http://gateway@127.0.0.1:41000/git/acme/shop'); git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    const { out } = await runWith(cloud, root, 'start', '--topic', 't'), task = /^task (\S+)$/m.exec(out)[1], note = text => put(root, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify(text))
    assert.match(out, /its folders are deleted some time after it\. Hand the report over/)
    assert.match(out, /the server of this repository is not known here\. Write its address as "page"/)
    const file = join(root, '.agent/.local/work', task, 'report.md'), add = () => runWith(cloud, root, 'add', '--task', task, '--notes', 'workspace/n.json')
    note(base); await add(); await runWith(cloud, root, 'report', '--task', task)
    assert.doesNotMatch(readFileSync(file, 'utf8'), /127\.0\.0\.1|サーバーで開く/)
    note({ page: 'https://example.com/acme/shop' }); assert.match((await add()).err, /page: must be the address of the repository on its server/)
    note({ page: 'https://github.com/acme/shop.git' }); await add()
    const said = (await runWith(cloud, root, 'report', '--task', task)).out
    assert.match(said, /^ {2}E1 src\/Shipping\.cs:4-6 https:\/\/github\.com\/acme\/shop\/blob\/[0-9a-f]{40}\/src\/Shipping\.cs#L4-L6\nthis folder is deleted/m)
    // Another clone of the same session can be named together with its page, also later on.
    const api = project(); note({ repos: [{ name: 'api', root: api }] }); await add(); note({ repos: [{ name: 'api', page: 'https://github.com/acme/api' }] }); assert.equal((await add()).code, 0)
    note({ repos: [{ name: 'web', page: 'https://github.com/acme/web' }] }); assert.match((await add()).err, /repos\[0\]: root is required/)
  })
})

test('each kind of server gets the address that it understands', () => {
  const id = '0123456789abcdef0123456789abcdef01234567', lines = [4, 6], path = 'src/送料 (1).cs', name = 'src/%E9%80%81%E6%96%99%20%281%29.cs'
  const page = (origin, item) => linkOf({ kind: 'file', commit: id, path, lines, ...item }, { git: true, origin: () => origin, address: () => origin })
  for (const [origin, file, change] of [['https://github.com/acme/shop.git', `https://github.com/acme/shop/blob/${id}/${name}#L4-L6`, `https://github.com/acme/shop/commit/${id}`],
    ['git@github.com:acme/shop.git', `https://github.com/acme/shop/blob/${id}/${name}#L4-L6`, `https://github.com/acme/shop/commit/${id}`], ['https://github.corp.example:8443/acme/shop/', `https://github.corp.example:8443/acme/shop/blob/${id}/${name}#L4-L6`, `https://github.corp.example:8443/acme/shop/commit/${id}`],
    ['ssh://git@gitlab.example.com:2222/team/sub/shop.git', `https://gitlab.example.com/team/sub/shop/-/blob/${id}/${name}#L4-6`, `https://gitlab.example.com/team/sub/shop/-/commit/${id}`],
    ['https://user:word@bitbucket.org/acme/shop', `https://bitbucket.org/acme/shop/src/${id}/${name}#lines-4:6`, `https://bitbucket.org/acme/shop/commits/${id}`], ['https://codeberg.org/acme/shop', `https://codeberg.org/acme/shop/src/commit/${id}/${name}#L4-L6`, `https://codeberg.org/acme/shop/commit/${id}`],
    ...['https://org@dev.azure.com/org/My%20Project/_git/shop', 'git@ssh.dev.azure.com:v3/org/My%20Project/shop', 'org@vs-ssh.visualstudio.com:v3/org/My%20Project/shop'].map(origin => [origin, `https://dev.azure.com/org/My%20Project/_git/shop?path=/${name}&version=GC${id}&line=4&lineEnd=7&lineStartColumn=1&lineEndColumn=1`, `https://dev.azure.com/org/My%20Project/_git/shop/commit/${id}`]),
    ['http://tfs:8080/tfs/Main/Shop/_git/shop', `http://tfs:8080/tfs/Main/Shop/_git/shop?path=/${name}&version=GC${id}&line=4&lineEnd=7&lineStartColumn=1&lineEndColumn=1`, `http://tfs:8080/tfs/Main/Shop/_git/shop/commit/${id}`],
    ...['https://git.example.com/acme/shop', 'C:/work/_git/shop', 'C:\\work\\shop', '/srv/git/shop.git', '../shop', 'file:///srv/github/shop', 'ext::sh -c x', '', null].map(origin => [origin, null, null])]) {
    assert.equal(page(origin), file, origin); assert.equal(page(origin, { kind: 'commit' }), change, origin)
  }
  assert.equal(page('https://github.com/acme/shop', { lines: [4, 4] }), `https://github.com/acme/shop/blob/${id}/${name}#L4`)
  for (const item of [{ kind: 'log' }, { commit: null }]) assert.equal(page('https://github.com/acme/shop', item), null)
  assert.equal(linkOf({ kind: 'file', commit: id, path, lines }, { git: false }), null)
  assert.deepEqual(['https://github.com/a/b', 'https://github.com/a/b/tree/x/y', 'https://gitlab.com/a/b/c/-/blob/main/x'].map(text => readAddress(text).rest), ['', 'tree/x/y', 'blob/main/x'])
})
