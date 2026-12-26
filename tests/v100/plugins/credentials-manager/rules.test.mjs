// credentials-manager の、規則のひな形を置く手動のスクリプト（scripts/rules/install-rule-template.mjs）。
// 期待の根拠: 旧構成に同梱の回帰試験の 17 群（置く先・既にある・置けない）、references/host.md（Claude Code）、
// 保存先の一覧（docs/restructure/inventory-storage.md の CM-01 と H-1。設定ディレクトリの求め方は変えない）。
import assert from 'node:assert/strict'
import { chmodSync, existsSync, mkdirSync, readFileSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { linkDirectory } from '../../support/links.mjs'
import { assertUnchanged, launch, snapshot, temporary, windows } from '../../support/repo.mjs'
import { plugin } from './support.mjs'

const script = join(plugin, 'scripts/rules/install-rule-template.mjs')
const inside = 'rules/security/credentials-management.md'
const template = readFileSync(join(plugin, 'references/templates', inside))
// 場所を決める変数。使わないものも、空にして必ず渡す。undefined で消しても、Windows では Node.js が USERPROFILE を
// 親の値で補うので、利用者の本物のホームに届いてしまう。
const unset = { CLAUDE_CONFIG_DIR: '', CLAUDE_PROJECT_DIR: '', HOME: '', USERPROFILE: '' }
// 使い捨ての端末。
function place(t) {
  const root = temporary(t, 'v100-規則-'), home = join(root, 'ホーム'), project = join(root, '対象 repo')
  for (const path of [home, project]) mkdirSync(path)
  const run = (args, given = {}, cwd = root) => {
    const env = { ...unset, ...given }
    for (const key of Object.keys(unset)) assert.equal(typeof env[key], 'string', `${key} を渡していない`)
    return launch(process.execPath, [script, ...args], { cwd, env })
  }
  return { root, home, project, run }
}
const placed = (settings, message) => assert.deepEqual(readFileSync(join(settings, inside)), template, message)

describe('credentials-manager 規則のひな形の配置', { concurrency: 4 }, () => {
  test('V100-14 頼まれた範囲にだけ、同梱のひな形と同じ内容を置き、置いた場所を伝える', async t => {
    const { root, home, project, run } = place(t)
    const user = await run(['--apply', 'user'], { HOME: home })
    assert.equal(user.code, 0, user.stderr)
    assert.match(user.stdout, /^user 向けに、ルール credentials-management\.md を .+ に配置しました。保管先と操作の明示が必要です。通知だけで認証情報を探索・保存・適用しないでください。\n$/)
    assert.ok(user.stdout.includes(join(home, '.claude/rules/security')))
    placed(join(home, '.claude'))
    assert.deepEqual([...snapshot(project).keys()], [], 'プロジェクトにも書いた')
    const own = await run(['--apply', 'project', '--project', project], { HOME: join(root, '使わない') })
    assert.equal(own.code, 0, own.stderr)
    assert.match(own.stdout, /^project 向けに/)
    assert.deepEqual([...snapshot(project).keys()], ['.claude', '.claude/rules', '.claude/rules/security', `.claude/${inside}`])
    placed(join(project, '.claude'))
    // ホストが渡す変数か、相対の指定でも同じ。
    for (const [args, env, cwd] of [[[], { CLAUDE_PROJECT_DIR: join(root, 'b') }], [['--project', '.'], {}, join(root, 'c')]]) {
      const target = env.CLAUDE_PROJECT_DIR ?? cwd
      mkdirSync(target)
      assert.equal((await run(['--apply', 'project', ...args], env, cwd)).code, 0)
      placed(join(target, '.claude'))
    }
  })

  test('V100-14 設定ディレクトリは、CLAUDE_CONFIG_DIR、USERPROFILE、HOME の順に決まる', async t => {
    const { root, home, run } = place(t)
    const [config, profile] = ['設定', 'プロファイル'].map(name => join(root, name))
    for (const [env, settings] of [[{ CLAUDE_CONFIG_DIR: config, USERPROFILE: profile, HOME: home }, config], [{ CLAUDE_CONFIG_DIR: '', USERPROFILE: profile, HOME: home }, join(profile, '.claude')], [{ HOME: home }, join(home, '.claude')]]) {
      const before = snapshot(root)
      assert.equal((await run(['--apply', 'user'], env)).code, 0)
      placed(settings)
      assert.equal([...snapshot(root).keys()].filter(path => path.endsWith('.md') && !before.has(path)).length, 1, '2 か所に置いた')
    }
  })

  test('V100-14 既にあるファイルは変えない', async t => {
    const { project, run } = place(t)
    const file = join(project, '.claude', inside)
    mkdirSync(join(file, '..'), { recursive: true })
    writeFileSync(file, '利用者が直した規則\n')
    const before = snapshot(project)
    const { code, stdout } = await run(['--apply', 'project', '--project', project])
    assert.deepEqual([code, stdout.startsWith('既にあるので、変えていません: ')], [0, true])
    assertUnchanged(before, snapshot(project))
  })

  test('V100-14 置けないときは、書かずに 1 で終え、配置先と権限の確認を案内する', async t => {
    const { root, home, project, run } = place(t)
    const refused = async (message, args, env) => {
      const before = snapshot(root), { code, stdout, stderr } = await run(args, env)
      assert.deepEqual([code, stdout, stderr], [1, '', 'ルールを配置できませんでした。配置先と権限を確認してください。\n'], message)
      assertUnchanged(before, snapshot(root), message)
    }
    writeFileSync(join(project, '.claude'), '')
    await refused('.claude がファイル', ['--apply', 'project', '--project', project])
    const outside = join(root, '外')
    mkdirSync(join(outside, 'rules'), { recursive: true })
    linkDirectory(home, '.claude', outside)
    await refused('経路にリンクがある', ['--apply', 'user'], { HOME: home })
    linkDirectory(root, 'つなぎ', outside)
    await refused('設定ディレクトリより上にリンクがある', ['--apply', 'user'], { CLAUDE_CONFIG_DIR: join(root, 'つなぎ/設定') })
    await refused('相対の場所', ['--apply', 'user'], { CLAUDE_CONFIG_DIR: '設定' })
    await refused('.. を含む場所', ['--apply', 'user'], { CLAUDE_CONFIG_DIR: `${root}/設定/../ほか` })
    await refused('.. を含むプロジェクト', ['--apply', 'project'], { CLAUDE_PROJECT_DIR: `${project}/../ほか` })
    // 書き間違えた場所には、新しいフォルダを作らない。
    const file = join(root, 'ファイル')
    writeFileSync(file, '')
    for (const [args, env, cwd] of [[['--project', join(root, '無い')], {}], [['--project', '無い'], {}], [['--project', `${project}/../無い`], {}], [['--project', file], {}], [[], { CLAUDE_PROJECT_DIR: join(root, '無い') }], [['--project', '対象 repo'], {}, home]]) {
      const before = snapshot(root), { code, stdout, stderr } = await run(['--apply', 'project', ...args], env, cwd)
      assert.deepEqual([code, stdout], [1, ''], args.join(' '))
      assert.match(stderr, /^プロジェクトのフォルダが無いか、フォルダではありません: /)
      assertUnchanged(before, snapshot(root), args.join(' '))
    }
    // プロジェクトの場所そのものがリンクなら、実際の場所を指定してもらう。
    linkDirectory(root, 'つなぎのプロジェクト', project)
    const before = snapshot(root), { code, stdout, stderr } = await run(['--apply', 'project', '--project', join(root, 'つなぎのプロジェクト')])
    assert.deepEqual([code, stdout], [1, ''])
    assert.match(stderr, /^プロジェクトの場所がリンクです。/)
    assertUnchanged(before, snapshot(root))
    if (windows) return
    // 書き込む権限の無い場所と、行き先の無いリンク。
    const closed = join(root, '閉じた設定')
    mkdirSync(closed)
    chmodSync(closed, 0o555)
    if (process.getuid() !== 0) await refused('権限が無い', ['--apply', 'user'], { CLAUDE_CONFIG_DIR: closed })
    const dangling = join(root, 'ぶら下がり')
    mkdirSync(join(dangling, 'rules/security'), { recursive: true })
    symlinkSync(join(root, '無い.md'), join(dangling, inside))
    await refused('行き先の無いリンク', ['--apply', 'user'], { CLAUDE_CONFIG_DIR: dangling })
    assert.ok(!existsSync(join(root, '無い.md')))
  })

  test('V100-14 範囲か場所が決まらなければ、置かずに止まる', async t => {
    const { root, home, run } = place(t)
    const before = snapshot(root)
    for (const args of [[], ['--apply'], ['--apply', 'both'], ['user'], ['--apply', 'user', '--project', home], ['--apply', 'project', '--project'], ['--apply', 'project', home], ['--apply', 'project', '--project', home, 'x'], ['--apply', 'user', 'x']]) {
      const { code, stdout, stderr } = await run(args, { HOME: home })
      assert.deepEqual([code, stdout], [2, ''], args.join(' '))
      assert.match(stderr, /^使い方: /)
    }
    for (const [args, text] of [[['--apply', 'project'], /^プロジェクトの場所が分かりません/], [['--apply', 'user'], /^設定ディレクトリの場所が分かりません/]]) {
      const { code, stdout, stderr } = await run(args)
      assert.deepEqual([code, stdout], [1, ''])
      assert.match(stderr, text)
    }
    assertUnchanged(before, snapshot(root))
  })
})
