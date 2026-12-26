// 作業領域（.agent/.local/）の境界。よその場所へ書かないこと、第三者の入れたファイルと混ざらないこと、記録が Git に見えないこと。
// 期待は、台帳の使い方（references/ledger.md の 1 章、workflow.md の 4 章）と、共有の部品の決まり（_shared/work/README.md の「決まり」）による。
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, symlinkSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { base, concurrency, fails, git, ok, open, plugin, project, put, sandbox } from './helper.mjs'

const work = '.agent/.local/work', elsewhere = / is not an ordinary folder here, but a file, a link or an alias /
// Windows では、権限の要らないジャンクションになる。
const link = (to, at) => { mkdirSync(dirname(at), { recursive: true }); symlinkSync(to, at, 'junction') }
const everything = folder => readdirSync(folder, { recursive: true }).sort()
// Git に見えている、記録のファイル。
const seen = root => git(root, 'status', '--porcelain', '--untracked-files=all').split('\n').filter(line => line.includes('.agent/'))

describe('作業領域', { concurrency }, () => {
  for (const path of ['.agent', '.agent/.local', work]) for (const ignore of [true, false]) test(`${path} がリンクなら、先に何も書かずに止まる（除外の設定${ignore ? 'あり' : 'なし'}）`, async () => {
    const root = project({}, { ignore }), outside = sandbox('inv-plain-'); link(outside, join(root, path))
    await fails(elsewhere, root, 'start', '--topic', 't'); assert.deepEqual(everything(outside), [])
  })

  test('作業フォルダと、その中のフォルダがリンクなら、先へ書かない', async () => {
    const root = project(), t = await open(root); put(t.dir, 'workspace/n.json', JSON.stringify(base)); await t.do('add', '--notes', 'workspace/n.json')
    const swap = (path, moved = join(sandbox('inv-plain-'), 'moved')) => { renameSync(path, moved); link(moved, path); return { moved, before: everything(moved), back() { rmSync(path); renameSync(moved, path) } } }
    const whole = swap(t.dir); for (const operation of [['add', '--notes', 'workspace/n.json'], ['report'], ['show']]) await t.refuse(elsewhere, ...operation); assert.deepEqual(everything(whole.moved), whole.before); whole.back()
    const inner = swap(join(t.dir, 'workspace')); await t.refuse(elsewhere, 'brief', '--for', 'claim-refuter'); assert.deepEqual(everything(inner.moved), inner.before); inner.back()
    // 伏せた値の指紋は、作業フォルダの隣にある。
    const outside = sandbox('inv-plain-'); link(outside, join(root, work, '.fingerprints')); await t.refuse(elsewhere, 'show'); assert.deepEqual(everything(outside), [])
  })

  // 台帳は、この 2 つのフォルダを読むだけである。
  for (const name of ['inputs', 'evidence']) test(`${name} がリンクなら、その中のファイルの引用だけを断る`, async () => {
    for (const ignore of [true, false]) {
      const root = project({}, { ignore }), t = await open(root), outside = sandbox('inv-plain-'); put(outside, 'app.log', '10:00 fee is 550\n'); rmSync(join(t.dir, name), { recursive: true }); link(outside, join(t.dir, name))
      await t.add(base); await t.reject(new RegExp(`^evidence\\[0\\]: links are not followed: ${name}/app\\.log$`, 'm'), { evidence: [{ id: 'E2', kind: 'log', path: name + '/app.log', lines: '1', expect: '550', origin: 'the server', fact: 'f' }] })
      await t.do('brief', '--for', 'claim-refuter'); await t.do('report'); assert.deepEqual([everything(outside), seen(root)], [['app.log'], []]); assert.equal(existsSync(join(root, '.agent/.local/.gitignore')), !ignore)
    }
  })

  test('追跡済みのファイルは、どの綴りでも見つけて、書く前に止まる', async () => {
    const add = (mode, path) => root => git(root, 'update-index', '--add', '--cacheinfo', `${mode},${mode === '160000' ? git(root, 'rev-parse', 'HEAD').trim() : git(root, 'hash-object', '-w', 'app.config').trim()},${path}`)
    // 大文字と小文字を区別しない場所と、Windows の短い名前では、違う綴りでも同じフォルダになる。.agent そのものは、サブモジュールかリンクである。
    const states = ['.agent/.local/x', `${work}/20260101_01_x/a.txt`, '.AGENT/.Local/work/x', 'AGENT~1/.local/x', 'agent~2/LOCAL~1/x', '.agent/LOCAL~1/work/x'].map(path => [path, add('100644', path)]); states.push(['.agent', add('160000', '.agent')])
    await Promise.all(states.map(async ([name, prepare]) => {
      const root = project(); prepare(root)
      const said = await fails(/^Git already tracks files under \.agent\/\.local\/: 1, /m, root, 'start', '--topic', 't'); assert.ok(!existsSync(join(root, '.agent')), name)
      // 名前は第三者が決めたものなので、出さない。
      assert.ok(name === '.agent' || !said.includes(name), said)
    }))
    // 似ているだけの名前と、案件の資料は、止める理由にならない。
    await open(project({ '.agent/project.md': '# 案件\n', '.agents/.local/x': 'x\n', 'agent/.local/x': 'x\n', 'docs/.agent/.local/x': 'x\n' }))
  })

  test('追跡済みの見分け方は、共有の部品と同じである', () => {
    const [own, shared] = ['scripts/ledger/git.mjs', 'scripts/_shared/work/repository.mjs'].map(path => readFileSync(join(plugin, path), 'utf8')), rule = text => /^const inArea = (.+)$/m.exec(text)[1], patterns = text => [...new Set(text.match(/':\(icase\)[^']+'/g))].sort()
    assert.equal(rule(own), rule(shared)); assert.deepEqual(patterns(own), patterns(shared))
  })

  test('Git が索引を読み切れなければ、追跡済みが無いとも、全部を検索したとも言わない', async () => {
    const root = project({ 'src/a.txt': 'find me\n', 'lib/deep/b.txt': 'find me\n' }), t = await open(root); await t.add({ ...base, scans: [{ id: 'S1', q: 'Q1', find: 'find me' }] })
    // 取り出していない場所を 1 行にまとめた索引で、その木が足りない。git は誤りを書き、短い一覧を返して、成功で終わる。
    git(root, 'sparse-checkout', 'init', '--cone', '--sparse-index'); git(root, 'sparse-checkout', 'set', 'src'); const lost = git(root, 'rev-parse', 'HEAD:lib').trim(); rmSync(join(root, '.git/objects', lost.slice(0, 2), lost.slice(2)), { force: true })
    assert.doesNotMatch(git(root, 'ls-files'), /lib/)
    await fails(/^Git cannot read its list of files to the end, so nobody can tell whether it tracks files under \.agent\/\.local\/ \(error: .+\)\. Ask the user$/m, root, 'start', '--topic', 'u')
    // どこが足りないかは分からないので、場所は「.」になる。
    assert.match(await t.do('recheck'), /^S1 cannot read \d+ more file\(s\): (?:.+, )?\. \(cannot be opened\)$/m)
  })

  test('除外の設定を読み違えない。一部だけの除外や取り消しがあっても、記録は Git に見えない', async () => {
    const all = '/.agent/.local/work/*\n', rules = [all + '!/.agent/.local/work/2*/\n', '/.agent/.local/work/*/*\n!/.agent/.local/work/*/progress.md\n', '/.agent/.local/work/*/*\n!/.agent/.local/work/*/workspace/\n', '/.agent/.local/*\n!/.agent/.local/work/\n', '/.agent/.local/work/2*/\n',
      // 尋ねるファイルの名前だけが、たまたま除外されている。
      '*.md\n*.json\n*.jsonl\nx\n',
      // CRLF の空行と、空白だけの行がある。フォルダだけを尋ねると、git はどのフォルダも「除外されている」と答える。
      'node_modules/\r\n\r\ndist/\r\n', 'node_modules/\n   \n']
    await Promise.all(rules.map(async text => {
      const root = project({ '.gitignore': text }), t = await open(root); await t.add(base); put(t.dir, 'inputs/app.log', 'x\n'); await t.do('brief', '--for', 'claim-refuter'); await t.do('report')
      assert.deepEqual([seen(root), readFileSync(join(root, '.gitignore'), 'utf8')], [[], text]); assert.ok(existsSync(join(root, '.agent/.local/.gitignore')), text); assert.doesNotMatch(t.out, /back into Git/)
    }))
    // 案件が、作業領域の中にも決まりを置いていれば、変えずに知らせる。前の作業の後に決まりが変わっても、次に始めるときに分かる。
    const root = project({ '.gitignore': '' }), first = await open(root); assert.doesNotMatch(first.out, /back into Git/); put(root, '.agent/.local/.gitignore', '/*\n!/work\n/work/*\n!/work/2*/\n')
    assert.match((await open(root)).out, /^a rule of this repository brings \.agent\/\.local\/ back into Git, /m); assert.ok(seen(root).length); assert.equal(readFileSync(join(root, '.agent/.local/.gitignore'), 'utf8'), '/*\n!/work\n/work/*\n!/work/2*/\n')
    // 全体を除外してあれば、何も足さない。
    const whole = project({ '.gitignore': all }); await ok(whole, 'start', '--topic', 't'); assert.ok(!existsSync(join(whole, '.agent/.local/.gitignore')))
  })
})
