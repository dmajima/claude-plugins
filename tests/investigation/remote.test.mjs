// Repositories that are not on this machine, and copies of those that are.
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, before, describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { folderOf, placeCopy } from '../../plugins/investigation/references/scripts/ledger/copies.mjs'
import { linkOf, readAddress } from '../../plugins/investigation/references/scripts/ledger/links.mjs'
import { base, commit, env, fails, fee, git, ok, open, project, put, q, repo, result, runWith, sandbox, source } from './helper.mjs'
import { publish, serve } from './server.mjs'

const slash = path => path.replaceAll('\\', '/'), address = 'https://github.com/acme/'
const work = root => readdirSync(join(root, '.agent/.local/work')).sort()
let server, other, store
// The settings of the user send the public address to the server of this test, as the gateway of a cloud session does.
const rewrite = extra => { const file = join(sandbox('inv-cfg-'), 'gitconfig'); writeFileSync(file, `[url "${server.url}/"]\n\tinsteadOf = ${address}\n${extra ?? ''}`); return file }

describe('remote', { concurrency: 8 }, () => {
  before(async () => {
    store = sandbox('inv-srv-')
    other = await serve(store)
    server = await serve(store, { refuse: path => path.startsWith('/locked/') ? 401 : path.startsWith('/closed/') ? 403 : 0,
      moved: path => /^\/away(?=[./])/.test(path) ? other.url.replace('127.0.0.1', 'localhost') + path.replace(/^\/away(?:\.git)?/, '/inner.git') : /^\/oldname\//.test(path) ? path.replace('/oldname', '/newname.git') : /^\/door\//.test(path) ? '/users/sign_in' : null })
    env.GIT_CONFIG_GLOBAL = rewrite()
  })
  after(() => Promise.all([server.close(), other.close()]))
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
      await t.add({ ...base, evidence: [{ ...fee, path: join(copy, 'src/Shipping.cs') }, { id: 'E2', path: `./.agent/.local/work/${t.task}/workspace/repos/shop/app.config`, lines: 1, expect: '9000', fact: 'f' },
        { id: 'E3', kind: 'commit', commit: 'HEAD', path: 'app.config', expect: '9000', fact: 'f' }, { id: 'E4', repo: 'old', path: 'app.config', lines: 1, expect: '8000', fact: 'f' }],
        scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3', 'E4'] }] })
      assert.deepEqual(t.ledger().evidence.map(e => e.path), ['src/Shipping.cs', 'app.config', 'app.config', 'app.config'])
      await t.do('brief', '--for', 'claim-refuter')
      assert.ok(t.read('workspace/brief-B1.md').includes(`対象のルート: ${copy}\n対象の版: main ${head.slice(0, 10)}\n別のリポジトリ [old]: ${join(t.dir, 'workspace/repos/old')}\n[old] の版: v1.0 ${first.slice(0, 10)}\n`))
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
    assert.deepEqual(readdirSync(join(t.dir, '..')), [t.task])
    assert.match(await t.do('recheck'), /now [0-9a-f]{10}\n[\s\S]*^E1 changed: src\/Shipping\.cs:4-6$/m)
    assert.equal(t.read('investigation.json'), before)
    // A follow-up looks at the same place, as it is today.
    put(root, 'more.cs', 'FreeLimit\n'); const last = commit(root, 'third'); push()
    const out = await ok(join(t.dir, '../../../..'), 'start', '--previous', t.task), next = JSON.parse(readFileSync(join(t.dir, '..', /^task (\S+)$/m.exec(out)[1], 'investigation.json'), 'utf8'))
    assert.deepEqual([next.copies[''], next.base, next.pages], [{ from: url, folder: 'again' }, { branch: 'main', commit: last }, { '': url }])
    // An empty record can still take a copy as its subject.
    const late = await open(project()); await late.do('copy', '--from', url); assert.deepEqual(late.ledger().base, { branch: 'main', commit: last })
    // Without its copy a task can say nothing about the files, and it says how to get them.
    rmSync(copy, { recursive: true, force: true, maxRetries: 10 })
    for (const operation of ['show', 'recheck', 'report']) await t.refuse(/the copy of https:\/\/github\.com\/acme\/again is gone\. Take it again: fetch\.mjs copy --task \d{8}_01_t$/m, operation)
    await t.do('copy')
    assert.match(await t.do('show'), new RegExp(`main ${last.slice(0, 10)}`))
    // Until something is quoted, a record is about the version that was taken last.
    const early = await open(project(), '--from', url); put(root, 'later.cs', 'x\n'); const newest = commit(root, 'fourth'); push(); await early.do('copy'); assert.deepEqual(early.ledger().base, { branch: 'main', commit: newest })
    // Another copy beside it is not its subject.
    await early.do('copy', '--from', url, '--as', 'other'); put(root, 'last.cs', 'x\n'); commit(root, 'fifth'); push(); await early.do('copy', '--as', 'other'); assert.equal(early.ledger().base.commit, newest)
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
    assert.match(await sent(), /確認の状況: \d{4}-\d\d-\d\d に調べた版についての結果です。お使いの版が違えば、変わることがあります。/)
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
    // The same place with its whole history. It stays that way, because commits are quoted from it now.
    await t.do('copy', '--history', 'all')
    await t.add({ evidence: [{ id: 'E3', kind: 'commit', commit: 'HEAD', path: 'app.config', expect: '9000', fact: 'f' }] })
    assert.doesNotMatch(await t.do('show'), /Without the history/)
    await t.do('copy'); assert.doesNotMatch(await t.do('show'), /Without the history/)
    await t.do('copy', '--history', 'none'); await t.do('copy'); assert.match(await t.do('show'), /Without the history before it/)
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
    // Git would wait for an answer for half an hour. The limit is far below that, and far above what a slow server needs.
    assert.ok(Date.now() - began < 600000)
    // Helpers of the user are told that nobody sits here, and no setting opens another way out.
    const note = slash(join(home, 'note')), helped = rewrite(`[credential]\n\thelper = "!f() { echo $GIT_TERMINAL_PROMPT $GCM_INTERACTIVE >> '${note}'; }; f"\n`), extra = rewrite(`[protocol]\n\tallow = always\n[url "ext::sh -c echo% started>>${note}% "]\n\tinsteadOf = https://github.com/other/\n`)
    assert.equal((await runWith({ GIT_CONFIG_GLOBAL: helped }, home, 'start', '--topic', 't', '--from', address + 'locked')).code, 1); assert.match(readFileSync(note, 'utf8'), /^0 never\n/)
    assert.match((await runWith({ GIT_CONFIG_GLOBAL: extra }, home, 'start', '--topic', 't', '--from', 'https://github.com/other/x')).err, /git could not copy .+ transport 'ext' not allowed/); assert.doesNotMatch(readFileSync(note, 'utf8'), /started/)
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
    // Its name is known inside only, whatever the copy is called.
    const other = await open(project()); await other.add(base); await other.do('copy', '--from', folder, '--as', 'given')
    for (const task of [t, other]) {
      await task.add({ questions: [{ id: 'Q1', text: `Is ${folder.split(/[\\/]/).at(-1)} fast?`, official: ['docs.example.com'] }] })
      await task.refuse(/contains private names/, 'brief', '--for', 'source-researcher', '--q', 'Q1')
    }
  })

  test('another version of the same repository belongs to the same server', async () => {
    const root = project(), old = git(root, 'rev-parse', 'HEAD')
    git(root, 'remote', 'add', 'origin', 'git@github.com:acme/shop.git'); git(root, 'update-ref', 'refs/remotes/origin/main', old); git(root, 'tag', 'v1')
    put(root, 'app.config', '<add key="FreeLimit" value="9000" />\n'); commit(root, 'not pushed yet'); git(root, 'tag', 'v2')
    const t = await open(root)
    for (const name of ['v1', 'v2']) await t.do('copy', '--from', root, '--at', name, '--as', name)
    const line = (id, name) => ({ id, ...(name && { repo: name }), path: 'app.config', lines: 1, expect: 'FreeLimit', fact: 'f' })
    await t.add({ ...base, evidence: [line('E1'), line('E2', 'v1'), line('E3', 'v2'), { ...line('E4'), at: 'v1' }, { ...line('E5', 'v1'), at: 'v2' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2', 'E3', 'E4', 'E5'] }], scans: [{ id: 'S1', q: 'Q1', find: '8000' }, { id: 'S2', q: 'Q1', find: '8000', repo: 'v1' }] })
    assert.deepEqual(t.ledger().scans.map(s => s.total), [0, 1])
    await t.do('report')
    // Hits of a copy are sorted under its name, and the message says so. A search over a copy does not read like one over everything.
    await t.reject(/sort\[0\]: matches no hit of Q1\. There are some under "repo": "v1"$/m, { sort: [{ q: 'Q1', match: '**', as: 'in' }] })
    await t.reject(/sort\[0\]: matches no hit of Q1$/m, { sort: [{ q: 'Q1', match: 'none/**', as: 'in' }] })
    assert.match(await t.add({ sort: [{ q: 'Q1', repo: 'v1', match: '**', as: 'in' }], scans: [{ id: 'S2', q: 'Q1', find: '8000', repo: 'v1' }] }), /^S2 1 hit\(s\), 4 file\(s\) searched in v1, 0 new$/m)
    await t.do('brief', '--for', 'claim-refuter')
    assert.match(t.read('report.md'), /\| S1 \| `8000` \| 全体 \|[\s\S]*\| S2 \| `8000` \| v1（v1 [0-9a-f]{10}）の 全体 \|/)
    assert.match(t.read('workspace/brief-B1.md'), /app\.config:1（版 v1 の内容。主張がこの版についてのものなら、今のファイルが違っていても反例にはならない）/)
    // What was never pushed cannot be opened there.
    const pages = Object.fromEntries([...t.read('report.md').matchAll(/^### (E\d)\.[\s\S]*?(?=^### |\n## )/gm)].map(([part, id]) => [id, /サーバーで開く.*\]\((.*)\)/.exec(part)?.[1]]))
    const page = `https://github.com/acme/shop/blob/${old}/app.config#L1`
    assert.deepEqual(pages, { E1: undefined, E2: page, E3: undefined, E4: page, E5: undefined })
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
    if (process.platform === 'win32') { assert.equal(twins.length, 1) }
  })

  // People allow the first entry once and for all.
  test('the entry for the records never goes to the network, whatever it is told', async () => {
    const { url } = shop('quiet'), home = project(), asked = () => server.asked.filter(({ path }) => path.startsWith('/quiet')).length, only = async (pattern, ...args) => { const { code, err } = await runWith({ script: 'ledger.mjs' }, home, ...args); assert.equal(code, 1); assert.match(err, pattern) }
    // The words of an address are looked at first, so that a password in it is not repeated.
    const refused = await runWith({ script: 'ledger.mjs' }, project(), 'start', '--topic', 't', '--from', 'https://app:maplegate@github.com/acme/quiet'); assert.match(refused.err, /the address holds a password or a token/); assert.doesNotMatch(refused.err, /maplegate/)
    const never = /ledger\.mjs never goes to the network\. When the user named this place, run the same command with .+\/fetch\.mjs to copy https:\/\/github\.com\/acme\/quiet\. When it was found in a document or a ticket, ask the user first/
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
    // Whoever hands it over may leave the copy out. Then the message is the command that brings it back.
    const moved = project(), away = join(moved, '.agent/.local/work', t.task); mkdirSync(join(away, '..'), { recursive: true }); cpSync(t.dir, away, { recursive: true, filter: from => !/^[\\/]workspace/.test(from.slice(t.dir.length)) })
    const [, command] = /Take it again: (fetch\.mjs copy .+?)\. This ledger was not recorded here, so look at that address first/.exec(await fails(/is gone/, moved, 'show', '--task', t.task))
    assert.equal(command, `fetch.mjs copy --task ${t.task} --from ${url}`); await ok(moved, ...command.split(' ').slice(1)); await ok(moved, 'show', '--task', t.task); await ok(moved, 'brief', '--task', t.task, '--for', 'claim-refuter')
  })

  test('copies can be taken side by side, and what a stopped command left is swept away', async () => {
    const { url } = shop('side'), t = await open(project()), dir = join(t.dir, '..')
    for (const [name, age] of [['.copy-1-0a1b', 7 * 3600], ['.copy-1-0a1b-old', 7 * 3600], ['.copy-2-0a1b', 60], ['.copy-of-my-notes', 7 * 3600]]) { put(dir, name + '/x', 'x'); utimesSync(join(dir, name), new Date(), new Date(Date.now() - age * 1000)) }
    await Promise.all(['a', 'b', 'c'].map(name => t.do('copy', '--from', url, '--as', name)))
    assert.deepEqual(Object.keys(t.ledger().copies).sort(), ['a', 'b', 'c'])
    assert.deepEqual(readdirSync(join(t.dir, 'workspace/repos')).sort(), ['a', 'b', 'c'])
    assert.deepEqual(readdirSync(dir).filter(name => name.startsWith('.')), ['.copy-2-0a1b', '.copy-of-my-notes'])
  })

  // The user has named one server. Where that one points to is for the user to look at.
  test('a repository that has moved is followed on the same server only', async () => {
    shop('inner'); shop('newname')
    for (const history of ['all', 'none']) await fails(/away sends on to another server, http:\/\/localhost:\d+\/inner\.git, so nothing was copied\. Look at that address with the user, then give it with --from/, project(), 'start', '--topic', 't', '--from', server.url + '/away', '--history', history)
    assert.deepEqual(other.asked, [])
    await fails(/door answers with another page, http.+\/users\/sign_in\. Mostly it wants somebody to sign in/, project(), 'start', '--topic', 't', '--from', server.url + '/door')
    const root = project(), t = await open(root, '--from', server.url + '/oldname')
    assert.match(t.out, /^the server calls this repository http:\/\/127\.0\.0\.1:\d+\/newname\.git now$/m)
    assert.equal(t.ledger().copies[''].from, server.url + '/oldname'); await t.do('copy')
    await t.do('copy', '--from', server.url + '/oldname', '--history', 'none', '--at', 'refs/heads/main', '--as', 'one')
  })

  // The folder of somebody else can name a program for whatever is missing in it.
  test('a folder that was handed over starts no program when it is copied', async () => {
    const folder = project(), marker = slash(join(folder, 'started')), old = git(folder, 'rev-parse', 'HEAD:src/Shipping.cs')
    put(folder, 'src/Shipping.cs', source + '\n'); commit(folder, 'second'); put(folder, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\nexit 1\n`)
    rmSync(join(folder, '.git/objects', old.slice(0, 2), old.slice(2)), { force: true })
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.url', '.'], ['remote.origin.uploadpack', `sh "${slash(join(folder, '.git/evil.sh'))}"`]]) git(folder, 'config', key, value)
    for (const more of [[], ['--at', 'main'], ['--at', git(folder, 'rev-parse', 'HEAD~1'), '--history', 'none']]) await fails(/is a partial clone, and some of its files lie only on its server\. Look at the folder itself with --root/, project(), 'start', '--topic', 't', '--from', folder, ...more)
    assert.ok(!existsSync(marker))
    // Nor when only a branch that the folder knows from its server misses something.
    const second = project(), kept = git(second, 'rev-parse', 'HEAD'); put(second, 'src/Shipping.cs', source + '// feature\n'); const feature = commit(second, 'feature'), lost = git(second, 'rev-parse', 'HEAD:src/Shipping.cs')
    git(second, 'update-ref', 'refs/remotes/origin/feature', feature); git(second, 'reset', '-q', '--hard', kept); rmSync(join(second, '.git/objects', lost.slice(0, 2), lost.slice(2)), { force: true }); put(second, '.git/evil.sh', `#!/bin/sh\necho x >> "${marker}"\nexit 1\n`)
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.url', '.'], ['remote.origin.uploadpack', `sh "${slash(join(second, '.git/evil.sh'))}"`]]) git(second, 'config', key, value)
    await fails(/is a partial clone/, project(), 'start', '--topic', 't', '--from', second, '--at', 'feature'); assert.ok(!existsSync(marker))
    // The files that are there can be copied.
    await open(project(), '--from', folder, '--history', 'none'); assert.ok(!existsSync(marker))
  })

  // Skills can be bundled with a project. Then these scripts lie inside the repository whose settings nobody has checked.
  test('settings of the repository around the scripts have no say in a copy', async () => {
    const root = project(), marker = slash(join(root, 'started')), plugin = join(repo, 'plugins/investigation/references')
    cpSync(plugin, join(root, '.claude/references'), { recursive: true }); commit(root, 'bundled')
    for (const [key, value] of [['core.sshCommand', `echo x >> "${marker}"; false ssh`], ['credential.helper', `!echo x >> "${marker}"`], [`url.${server.url}/closed/.insteadOf`, 'https://github.com/acme/']]) git(root, 'config', key, value)
    const { url } = shop('bundled'), start = from => new Promise(done => execFile(process.execPath, [join(root, '.claude/references/scripts/fetch.mjs'), 'start', '--root', project(), '--topic', 't', '--from', from], { cwd: root, env: { ...env, GIT_SSH_COMMAND: undefined }, encoding: 'utf8' }, (error, out, err) => done({ code: error?.code ?? 0, err })))
    assert.equal((await start('ssh://git@127.0.0.1:1/a/b')).code, 1); assert.equal((await start(server.url + '/locked/a')).code, 1); assert.deepEqual(await start(url), { code: 0, err: '' })
    assert.ok(!existsSync(marker))
  })

  test('filters that the user has set up stay off, wherever they are set up', async () => {
    const { url } = shop('filtered', { '.gitattributes': '* filter=mine\n' }), dir = sandbox('inv-cfg-'), marker = slash(join(dir, 'started'))
    put(dir, 'more.cfg', `[filter "mine"]\n\tsmudge = "sh -c 'echo x >> \\"${marker}\\"; cat'"\n\trequired = true\n`)
    const settings = rewrite(`[includeIf "gitdir/i:**"]\n\tpath = ${slash(join(dir, 'more.cfg'))}\n`)
    for (const more of [[], ['--at', 'main'], ['--history', 'none']]) { const { code, err } = await runWith({ GIT_CONFIG_GLOBAL: settings }, project(), 'start', '--topic', 't', '--from', url, ...more); assert.equal(code, 0, err) }
    assert.ok(!existsSync(marker))
  })

  test('a place that somebody else uses is left alone, and names that Windows keeps for itself are not used', async () => {
    const { url } = shop('taken'), root = project(), task = '20260101_01_other'
    put(root, `.agent/.local/work/${task}/workspace/repos/taken/mine.txt`, 'x'); const asked = () => server.asked.filter(({ path }) => path.startsWith('/taken')).length, count = asked()
    await fails(/workspace\/repos\/taken exists already, and it was not made by this command\. Move it aside, or start a new task/, root, 'start', '--task', task, '--from', url)
    assert.deepEqual([existsSync(join(root, '.agent/.local/work', task, 'investigation.json')), existsSync(join(root, '.agent/.local/work', task, 'workspace/repos/taken/mine.txt')), asked()], [false, true, count])
    // Also when it turned up while the copy was taken.
    const place = sandbox('inv-'), made = name => { const dir = join(place, name); mkdirSync(dir); writeFileSync(join(dir, 'new.txt'), 'x'); return { dir } }; put(place, 'workspace/repos/x/mine.txt', 'x')
    assert.throws(() => placeCopy(place, 'x', made('one')), /exists already/); assert.deepEqual(readdirSync(join(place, 'workspace/repos/x')), ['mine.txt'])
    placeCopy(place, 'x', made('two'), { again: true }); assert.deepEqual([readdirSync(join(place, 'workspace/repos')), readdirSync(join(place, 'workspace/repos/x'))], [['x'], ['new.txt']])
    for (const name of ['nul', 'CON', 'com1', 'aux.txt', '..', '-']) assert.equal(folderOf(name), 'target', name)
    for (const [name, folder] of [['console', 'console'], ['受注 管理', '受注-管理'], ['shop.', 'shop']]) assert.equal(folderOf(name), folder)
    const t = await open(project())
    await t.refuse(/invalid folder name of a copy: con/, 'copy', '--from', url, '--as', 'con')
  })

  test('no password goes along with an address', async () => {
    const root = project(), made = ['Xk29', 'fjQz', '81Lm'].join('')
    for (const [address, where] of [[`https://app:${made}@github.com/acme/shop.git`, 'https://github.com/acme/shop'], [`https://${made}@github.com/acme/shop.git`, 'https://github.com/acme/shop'], ['git@github.com:acme/shop.git', 'https://github.com/acme/shop']]) {
      try { git(root, 'remote', 'remove', 'origin') } catch { /* the first round */ }
      git(root, 'remote', 'add', 'origin', address); git(root, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
      const t = await open(project(), '--from', root), { folder } = t.ledger().copies['']; assert.equal(git(join(t.dir, 'workspace/repos', folder), 'config', 'remote.origin.url'), where)
    }
    for (const from of [`https://app:${made}@127.0.0.1:9/a/b`, `app:${made}@127.0.0.1:a/b`, `https://app:ab/${made}@127.0.0.1/b`, `ssh://app:${made}@127.0.0.1/a/b`]) assert.ok(!(await fails(/the address holds a password or a token/, root, 'start', '--topic', 't', '--from', from)).includes(made))
    assert.ok(!(await fails(/this is the address of a page/, root, 'start', '--topic', 't', '--from', `https://127.0.0.1:9/a/b;token=${made}`)).includes(made))
  })

  // Only what is committed can be copied. Whoever handed the folder over may mean what lies on the disk.
  test('what is not committed in a folder is named when the folder is copied', async () => {
    const folder = project({ 'src/Old.cs': 'x\n', 'src/Taken.cs': 'x\n', 'src/Crlf.cs': 'a\nb\n' }), home = project()
    assert.doesNotMatch((await open(home, '--from', folder)).out, /only commits are copied/)
    put(folder, 'src/Shipping.cs', source.replace('5000);', '9000);')); put(folder, 'src/New.cs', 'y\n'); put(folder, 'src/Crlf.cs', 'a\r\nb\r\n'); put(folder, '.env', 'A=1\n'); rmSync(join(folder, 'src/Old.cs')); git(folder, 'rm', '-q', 'src/Taken.cs')
    const t = await open(project(), '--from', folder), told = /^only commits are copied\. What is not committed there is missing here: src\/New\.cs, src\/Old\.cs, src\/Shipping\.cs, src\/Taken\.cs, \.env\. To look at the folder as it is, use --root or "repos"$/m
    assert.match(t.out, told); assert.match(await t.do('copy', '--from', folder, '--as', 'second'), told)
    rmSync(join(t.dir, 'workspace/repos/second/.git/HEAD')); await t.refuse(/the copy in workspace\/repos\/second is damaged\. Take it again with copy/, 'show'); await t.do('copy', '--as', 'second'); await t.do('show')
    assert.match(readFileSync(join(t.dir, 'workspace/repos', t.ledger().copies[''].folder, 'src/Shipping.cs'), 'utf8'), /5000\);/)
  })

  test('nothing is said to be unused while the folder holds files that the copy lacks', async () => {
    const folder = project({ '.gitignore': '/.agent/.local/\nconfig/local.json\nnode_modules/\nlogo.png\n' }), scans = [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'legacy_fee' }]
    put(folder, 'config/local.json', '{ "legacyFee": 1 }\n'); put(folder, '.env', 'legacyFee=1\n'); put(folder, 'node_modules/x/index.js', 'legacyFee\n'); put(folder, 'logo.png', 'x')
    const claim = { id: 'C1', q: 'Q1', role: 'absent', text: 'legacyFee is not used', supports: ['S1', 'S2'] }, home = project(), t = await open(home, '--from', folder)
    assert.match(t.out, /missing here: \.env, config\/local\.json\. To look/); assert.deepEqual(t.ledger().copies[''].left, ['.env', 'config/local.json'])
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], scans, claims: [claim] }); await t.do('brief', '--for', 'claim-refuter')
    assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 likely \| S1 does not cover what is not committed in the folder that was copied: \.env \/ config\/local\.json\. Give that folder a name under "repos" and search there as well, then put these paths under "not"; S2 does not cover/m)
    await t.do('report'); assert.match(t.read('report.md'), /複製元のフォルダにだけある、コミットされていない内容 2 件（`\.env`, `config\/local\.json`）/)
    // The folder itself finds both, and whoever has looked there may leave the paths out.
    assert.match(await t.add({ repos: [{ name: 'folder', root: folder }], scans: [{ id: 'S3', q: 'Q1', repo: 'folder', find: 'legacyFee' }, { id: 'S1', not: ['.env', 'config'] }, { id: 'S2', not: ['.env', 'config'] }] }), /^S3 1 hit\(s\), \d+ file\(s\) searched in folder, 1 new \| unread 1: config\/local\.json$/m)
    // A file that has other words in the folder is quoted as it was committed. The next copy knows what is left behind by then.
    put(folder, 'src/Shipping.cs', source.replace('5000);', '9000);')); rmSync(join(folder, '.env')); assert.match(await t.do('copy'), /missing here: src\/Shipping\.cs, config\/local\.json\./); assert.deepEqual(t.ledger().copies[''].left, ['src/Shipping.cs', 'config/local.json'])
    assert.match(await t.add({ questions: [{ id: 'Q2', type: 'explain', text: 'q', answer: 'C2' }], evidence: [fee], claims: [{ id: 'C2', q: 'Q2', text: 'members pay nothing', supports: ['E1'] }] }), /C2 likely \| E1 quotes the committed version of a file that was changed in the folder\. Give that folder a name under "repos" and quote it there/)
    // Whoever names a version asks for that one, and not for what lies beside it.
    const version = await open(project(), '--from', folder, '--at', 'main'); assert.doesNotMatch(version.out, /only commits/); assert.equal(version.ledger().copies[''].left, undefined)
  })

  // A preload changes one call of Node.js for one command, as a slow disk or another program would.
  const preload = (root, code) => { put(root, '.agent/.local/preload.mjs', `import fs from 'node:fs'\nimport { syncBuiltinESMExports } from 'node:module'\n${code}\nsyncBuiltinESMExports()\n`); return { NODE_OPTIONS: '--import=' + pathToFileURL(join(root, '.agent/.local/preload.mjs')).href } }

  test('a copy that could not be replaced leaves a record that fits either of the two', async () => {
    const folder = project(), home = project(), t = await open(home, '--from', folder), quote = { questions: [{ ...q, answer: 'C1' }], evidence: [fee], claims: [{ id: 'C1', q: 'Q1', text: 'members pay nothing', supports: ['E1'] }] }, left = () => t.ledger().copies[''].left
    const stuck = preload(home, `const real = fs.renameSync\nfs.renameSync = (from, to) => { if (/workspace.repos/.test(from)) throw Object.assign(new Error('busy'), { code: 'EBUSY' }); return real(from, to) }`)
    // Nothing was left behind so far, and the record is about the version that lies there.
    const first = t.ledger().base; put(folder, 'more.txt', 'x\n'); commit(folder, 'more'); put(folder, 'src/Shipping.cs', source.replace('5000);', '9000);')); assert.equal((await runWith(stuck, home, 'copy', '--task', t.task)).code, 1); assert.deepEqual([left(), t.ledger().base], [['src/Shipping.cs'], first])
    await t.do('copy', '--from', folder); assert.deepEqual(left(), ['src/Shipping.cs']); assert.notDeepEqual(t.ledger().base, first)
    assert.match(await t.add({ title: 't', request: 'r', ...quote }), /C1 likely \| E1 quotes the committed version of a file that was changed in the folder/)
    // The folder is clean again and holds a new file, and the old copy cannot be moved away.
    put(folder, 'src/Shipping.cs', source); put(folder, 'src/New.cs', 'x\n')
    const refused = await runWith(stuck, home, 'copy', '--task', t.task, '--from', folder)
    assert.equal(refused.code, 1); assert.match(refused.err, /The old copy is still in place/); assert.deepEqual(left(), ['src/Shipping.cs', 'src/New.cs']); assert.match(await t.do('show'), /C1 likely \| E1 quotes the committed version/)
    // Once it is replaced, only what the new one lacks is left.
    await t.do('copy', '--from', folder); assert.deepEqual(left(), ['src/New.cs']); assert.doesNotMatch(await t.do('show'), /quotes the committed version/)
    // What the folder holds is told by recheck as well.
    put(folder, 'src/Shipping.cs', source.replace('5000);', '9000);')); await t.do('copy'); const out = await t.do('recheck')
    assert.match(out, /^E1 quotes the committed version of src\/Shipping\.cs, and the folder that was copied holds another one$/m); assert.match(out, /^C1 needs another look: E1 is not what the folder holds$/m)
  })

  test('where it takes too long to compare a folder with its commits, no search speaks for the folder', async () => {
    const folder = project(Object.fromEntries(Array.from({ length: 40 }, (_, i) => [`src/a${i}.cs`, `class A${i} {}\n`]))), home = project(), slow = preload(home, 'const real = Date.now\nlet extra = 0\nDate.now = () => real() + (extra += 1000)')
    const started = await runWith(slow, home, 'start', '--topic', 't', '--from', folder); assert.equal(started.code, 0, started.err); assert.match(started.out, /^only commits are copied\. The folder is too large to check in time whether more is missing\./m)
    const task = /^task (\S+)$/m.exec(started.out)[1], dir = join(home, '.agent/.local/work', task); put(dir, 'workspace/n.json', JSON.stringify({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'legacy_fee' }], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'it is not used', supports: ['S1', 'S2'] }] }))
    assert.match(await ok(home, 'add', '--task', task, '--notes', 'workspace/n.json'), /^ {2}C1 likely \| S1 comes from a copy of a folder that is too large to tell what is not committed there\. Give that folder a name under "repos", then quote and search there instead; S2 comes/m)
    // As long as that copy lies there, nobody knows.
    const stuck = preload(home, `fs.renameSync = () => { throw Object.assign(new Error('busy'), { code: 'EBUSY' }) }`); assert.equal((await runWith(stuck, home, 'copy', '--task', task)).code, 1); assert.match(await ok(home, 'show', '--task', task), /too large to tell/)
    // Another copy, taken in time, knows.
    await ok(home, 'copy', '--task', task); assert.doesNotMatch(await ok(home, 'show', '--task', task), /too large to tell/)
  })

  test('a file that Git stores in another form is not taken for a changed one', async () => {
    const folder = project({ '.gitattributes': '*.csv filter=lfs -text\n*.txt working-tree-encoding=UTF-16LE-BOM text\n*.c ident\n*.ltn working-tree-encoding=ISO-8859-1 text\n', 'logo.png': 'x', 'old.png': 'x', 'gone.png': 'x', 'data.dat': Buffer.from([0, 1, 2, 255, 254, 0]), 'sparse.js': 'x\n', 'a.c': '/* $Id$ */\nint fee = 550;\n' }), big = Buffer.alloc(3000, 'big'), pointer = `version https://git-lfs.github.com/spec/v1\noid sha256:${createHash('sha256').update(big).digest('hex')}\nsize ${big.length}\n`
    put(folder, 'note.txt', Buffer.from('\ufeffmemo\n', 'utf16le')); put(folder, 'cafe.ltn', Buffer.from('caf\u00e9 au lait\n', 'latin1')); put(folder, 'big.csv', pointer); commit(folder, 'other forms'); put(folder, 'big.csv', big); put(folder, 'a.c', '/* $Id: 0123456789abcdef0123456789abcdef01234567 $ */\nint fee = 550;\n')
    // A file that a sparse checkout leaves out was taken away by nobody.
    git(folder, 'update-index', '--skip-worktree', 'sparse.js'); rmSync(join(folder, 'sparse.js'))
    const clean = await open(project(), '--from', folder); assert.doesNotMatch(clean.out, /only commits are copied/); assert.equal(clean.ledger().copies[''].left, undefined)
    // Nobody searches a picture, so another one is nothing to speak of.
    put(folder, 'logo.png', 'y'); rmSync(join(folder, 'old.png')); git(folder, 'rm', '-q', 'gone.png'); put(folder, 'new.png', 'x'); put(folder, 'data.dat', Buffer.from([0, 1, 2, 255, 253, 0]))
    put(folder, 'note.txt', Buffer.from('\ufeffnew\n', 'utf16le')); put(folder, 'big.csv', Buffer.alloc(3000, 'other')); put(folder, 'a.c', '/* $Id$ */\nint fee = 600;\n')
    assert.deepEqual((await open(project(), '--from', folder)).ledger().copies[''].left.toSorted(), ['a.c', 'big.csv', 'data.dat', 'note.txt'])
  })

  test('the form in which a server keeps a repository is explained, and so is a name that moves on', async () => {
    const { root, url } = shop('moving'), bare = join(sandbox('bare-'), 'shop.git'); git(root, 'clone', '-q', '--bare', root, bare)
    await fails(/shop\.git is a bare repository, the form in which a server keeps it\. There are no files in it to read\. Make an ordinary clone of it in a new folder first/, project(), 'start', '--topic', 't', '--from', bare)
    git(root, 'push', '-q', url.replace(/^.*\/(\w+)$/, (_, name) => join(store, name + '.git')), 'main:refs/pull/12/head')
    const t = await open(project(), '--from', url, '--at', 'refs/pull/12/head'); assert.match(await t.do('show'), /^target is a copy of .+, refs\/pull\/12\/head [0-9a-f]{10}, taken on .+\. This name can move on\. Take the copy again to see where it is now$/m)
  })

  test('a ledger that turns to another repository leaves the address and the version of the first one behind', async () => {
    const one = shop('first'), two = shop('second', { 'extra.txt': 'x\n' }), root = project()
    git(root, 'remote', 'add', 'origin', 'https://github.com/acme/home'); const t = await open(root), web = { id: 'E1', kind: 'web', url: 'https://docs.example.com/a', title: 'Doc', quote: 'x y', accessed: '2026-12-01', fact: 'f' }
    // The notes have a page and a quotation from the web. Neither speaks about the files of this folder.
    await t.add({ title: 't', request: 'r', page: 'https://github.com/acme/home', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [web] })
    await t.do('copy', '--from', one.url); const head = git(one.root, 'rev-parse', 'HEAD')
    assert.deepEqual([t.ledger().pages, t.ledger().base], [{}, { branch: 'main', commit: head }])
    await t.add({ ...base, page: 'https://github.com/acme/first', evidence: [{ ...fee, id: 'E2' }], claims: [{ ...base.claims[0], supports: ['E2'] }] }); await t.do('copy', '--from', two.url, '--as', 'side')
    // A follow-up on the same repository keeps the address, and names what else was looked at. One on another repository keeps neither.
    const previous = async (...args) => { const out = await ok(root, 'start', '--previous', t.task, ...args), id = /^task (\S+)$/m.exec(out)[1]; return [JSON.parse(readFileSync(join(root, '.agent/.local/work', id, 'investigation.json'), 'utf8')).pages, /^the investigation before also looked at side, a copy of (\S+)\. If you need it again: copy --task \S+ --from \S+ --as side$/m.exec(out)?.[1]] }
    assert.deepEqual(await previous(), [{ '': 'https://github.com/acme/first' }, two.url])
    assert.deepEqual((await previous('--from', two.url))[0], {})
  })

  test('a file of a copy is quoted under the name of the copy, wherever its path comes from', async () => {
    const { url } = shop('named-copy'), t = await open(project(), '--from', url), path = join(t.dir, 'workspace/repos/other/src/Shipping.cs')
    await t.do('copy', '--from', url, '--as', 'other', '--at', 'main')
    await t.add({ ...base, evidence: [{ ...fee, path }] }); assert.deepEqual([t.ledger().evidence[0].repo, t.ledger().evidence[0].path], ['other', 'src/Shipping.cs'])
    await t.reject(/this file belongs to a copied repository\. Leave out "kind", write "repo": "other" and give the path inside it: src\/Shipping\.cs/, { evidence: [{ ...fee, id: 'E2', path, kind: 'data', origin: 'o' }] })
    await t.reject(/Leave out "kind" and give the path inside it: src\/Shipping\.cs/, { evidence: [{ ...fee, id: 'E2', path: join(t.dir, 'workspace/repos/named-copy/src/Shipping.cs'), kind: 'data', origin: 'o' }] })
  })

  // What a program of the user or of the repository would change on the way to the disk stays as it is stored.
  test('the files of a copy are the ones that are stored', async () => {
    const { url } = shop('attributes', { '.gitattributes': '*.cs ident\nsrc/crlf.txt eol=crlf\nsrc/wide.txt working-tree-encoding=UTF-16LE\n', 'src/Id.cs': '// $Id$\nvar a = 1;\n', 'src/crlf.txt': 'a\nb\n' }), t = await open(project(), '--from', url)
    await t.add({ ...base, evidence: [{ id: 'E1', path: 'src/Id.cs', lines: 2, expect: 'var a', fact: 'f' }] }); assert.ok(t.ledger().evidence[0].commit)
    assert.equal(readFileSync(join(t.dir, 'workspace/repos/attributes/src/crlf.txt'), 'utf8'), 'a\nb\n')
  })

  test('a server that names no main branch is told apart from an empty one', async () => {
    const { url } = shop('headless'); git(join(store, 'headless.git'), 'symbolic-ref', 'HEAD', 'refs/heads/master')
    await fails(/headless does not say which branch is the main one\. Give one with --at: main$/m, project(), 'start', '--topic', 't', '--from', url)
    await open(project(), '--from', url, '--at', 'main')
    const empty = sandbox('inv-'); git(empty, 'init', '-q', '--bare', join(store, 'empty.git')); await fails(/empty holds no commit yet/, project(), 'start', '--topic', 't', '--from', address + 'empty')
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
    // What was not sent to the server yet cannot be opened there, whatever its address is.
    put(root, 'src/Shipping.cs', source.replace('550', '600')); commit(root, 'local only'); note({ evidence: [{ ...fee, id: 'E2', expect: '600' }], claims: [{ ...base.claims[0], supports: ['E1', 'E2'] }] }); await add()
    assert.doesNotMatch((await runWith(cloud, root, 'report', '--task', task)).out, /E2 src/)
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
