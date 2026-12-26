// 用途語による手動の検索（scripts/suggest.mjs）。カタログの参照先は、旧構成（./plugins/<名前>）と新構成（./distributions/<対象>/<名前>）の両方。
// 期待の根拠: 検索の手順（references/suggestion.md）、旧構成の tests/wave4/router.mjs と tests/repair/router.mjs、
// 旧い形しか読めないと切り替えの途中で 1 件も返せなくなるという調べ（docs/restructure/inventory-checks.md の T4）。
import assert from 'node:assert/strict'
import { cpSync, existsSync, linkSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { distributionOf, hosts } from '../../support/fire.mjs'
import { linkDirectory } from '../../support/links.mjs'
import { packaged } from '../../support/packaged.mjs'
import { assertUnchanged, filesUnder, launch, repository, snapshot, temporary } from '../../support/repo.mjs'
import { manifests, name, placePlugin, put, schema, scriptsOf, skillText } from './support.mjs'

const secret = '出してはいけない説明'
const catalogs = { claude: '.claude-plugin/marketplace.json', codex: '.agents/plugins/marketplace.json' }
const placeOf = (host, form, plugin) => form === 'old' ? `plugins/${plugin}` : `distributions/${host === 'codex' ? 'codex' : 'claude-code'}/${plugin}`
const entry = (host, plugin, place) => ({ name: plugin, source: host === 'codex' ? { source: 'local', path: './' + place } : './' + place })

// カタログを持つチェックアウト。plugins は [名前, 形, スキル, ファイル]。
function market(t, host, plugins = []) {
  const root = join(realpathSync.native(temporary(t, 'v100-suggest-')), `検索 repo ${host}`)
  mkdirSync(root)
  const publish = entries => put(join(root, catalogs[host]), { plugins: entries })
  const place = (plugin, form, skills, files) => { placePlugin(join(root, placeOf(host, form, plugin)), form, host, plugin, skills, files); return entry(host, plugin, placeOf(host, form, plugin)) }
  publish(plugins.map(given => place(...given)))
  async function run(input, { code = 0, args = [], script = join(scriptsOf(host), 'suggest.mjs') } = {}) {
    const result = await launch(process.execPath, [script, '--root', root, '--host', host, ...args], { cwd: root, input })
    assert.equal(result.code, code, `${host} ${input}: ${result.stderr || result.stdout}`)
    // 説明の本文と検索の語を、成功でも失敗でも出さない。候補の識別子に、語が含まれることはある。
    const rest = result.stdout.replace(/"id":"[^"]*"/g, '') + result.stderr
    assert.ok(![secret, input.trim()].some(text => text.length > 1 && rest.includes(text)), rest)
    if (code) assert.deepEqual([result.stdout, result.stderr], ['', 'Check host, local catalog, selected skills and short keywords.\n'])
    return code ? null : JSON.parse(result.stdout)
  }
  const found = async (...given) => (await run(...given)).candidates
  return { root, publish, place, run, found, refuse: (input, options) => run(input, { ...options, code: 1 }) }
}
const both = (label, options, work) => test(label, options, async t => { await Promise.all(hosts.map(host => work(t, host))) })

describe('skill-router の手動の検索', { concurrency: 4 }, () => {
  both('V100-07 旧だけ・新だけ・混在のどれでも、同じ候補を同じ順で返す', {}, async (t, host) => {
    const about = { alpha: { compose: `議事録 Markdown ${secret}`, other: '別の用途' }, beta: { compose: '議事録' }, gamma: { draw: 'グラフ' } }
    const forms = { 旧だけ: ['old', 'old', 'old'], 新だけ: ['new', 'new', 'new'], 混在: ['old', 'new', 'old'], 逆の混在: ['new', 'old', 'new'] }
    for (const [label, order] of Object.entries(forms)) {
      const { run, found } = market(t, host, Object.entries(about).map(([plugin, skills], i) => [plugin, order[i], skills]))
      assert.deepEqual(await run('議事録 ｍＡＲＫＤＯＷＮ markdown\n'), { host, candidates: [
        { id: 'alpha:compose', byName: 0, byDescription: 2 },
        { id: 'beta:compose', byName: 0, byDescription: 1 }
      ] }, label)
      assert.deepEqual(await found('beta'), [{ id: 'beta:compose', byName: 1, byDescription: 0 }], label)
      assert.deepEqual(await found('グラフ'), [{ id: 'gamma:draw', byName: 0, byDescription: 1 }], label)
      assert.deepEqual(await found('未掲載'), [], label)
    }
  })

  test('V100-07 片方のホストのカタログだけに載るプラグインと、同じ名前のスキルを取り違えない', async t => {
    // 1 つのチェックアウトに、2 つのカタログがある。
    const shared = market(t, 'claude', [['both', 'new', { render: '共通の書き出し' }], ['claude-side', 'old', { compose: '議事録' }]])
    const place = (plugin, form, skills) => { placePlugin(join(shared.root, placeOf('codex', form, plugin)), form, 'codex', plugin, skills); return entry('codex', plugin, placeOf('codex', form, plugin)) }
    put(join(shared.root, catalogs.codex), { plugins: [place('both', 'new', { render: '共通の書き出し' }), place('codex-side', 'new', { compose: '議事録', render: '書き出し' })] })
    const ask = async (host, input) => {
      const { code, stdout, stderr } = await launch(process.execPath, [join(scriptsOf(host), 'suggest.mjs'), '--root', shared.root, '--host', host], { input })
      assert.equal(code, 0, stderr)
      return JSON.parse(stdout).candidates.map(({ id }) => id)
    }
    assert.deepEqual([await ask('claude', '議事録'), await ask('codex', '議事録')], [['claude-side:compose'], ['codex-side:compose']])
    assert.deepEqual([await ask('claude', '書き出し'), await ask('codex', '書き出し')], [['both:render'], ['both:render', 'codex-side:render']])
  })

  both('V100-08 manifest が選ぶ範囲だけを探す。掲載していないものは出さない', {}, async (t, host) => {
    const skills = { compose: '議事録', other: '議事録の別の用途' }
    const pick = value => host === 'codex' ? { '.codex-plugin/plugin.json': { name: 'one', skills: value } } : { '.claude-plugin/plugin.json': { name: 'one', skills: value } }
    const { root, publish, place, found, refuse } = market(t, host)
    const ids = async () => (await found('議事録')).map(({ id }) => id)
    publish([place('one', 'old', skills, pick('./skills/compose/'))])
    place('private', 'old', skills)
    assert.deepEqual(await ids(), ['one:compose'])
    // 選ばれていないスキルは、壊れていても読まない。
    put(join(root, 'plugins/one/skills/other/SKILL.md'), 'broken and not selected')
    assert.deepEqual(await ids(), ['one:compose'])
    for (const wrong of ['./other/', './skills/../x', ['./skills/compose/'], 3]) {
      publish([place('one', 'old', skills, pick(wrong))])
      await refuse('議事録')
    }
    if (host === 'codex') {
      const [standard] = Object.values(manifests.new.codex('two'))
      const native = value => ({ '.codex-plugin/plugin.json': { name: 'two', skills: value } })
      const cases = [
        ['両方を持つなら、選んだ範囲だけ', native('./skills/other/'), ['two:other']],
        ['標準の形に書いた skills は、選択ではない', { 'plugin.json': { ...standard, skills: './skills/other/' } }, ['two:compose', 'two:other']],
        ['ほかの道具の plugin.json は、manifest ではない', { 'plugin.json': { name: 'x' }, ...native('./skills/compose/') }, ['two:compose']]
      ]
      for (const [label, files, expected] of cases) {
        rmSync(join(root, 'distributions'), { recursive: true, force: true })
        publish([place('two', 'new', skills, files)])
        assert.deepEqual(await ids(), expected, label)
      }
    }
  })

  both('V100-08 読めない・形の合わないカタログでは、候補を出さずに止まる', {}, async (t, host) => {
    const { root, publish, place, refuse, found } = market(t, host)
    const alpha = place('alpha', 'old', { compose: '議事録' }), beta = place('beta', 'new', { compose: '議事録' })
    const other = host === 'codex' ? 'claude' : 'codex'
    const manifest = host === 'codex' ? 'plugin.json' : '.claude-plugin/plugin.json'
    publish([alpha, beta])
    assert.equal((await found('議事録')).length, 2)
    // 参照先の決まりだけが断る理由になるように、場所のほかは正しいパッケージを、実際に置く。
    const misplace = (plugin, path) => { placePlugin(join(root, path), 'old', host, plugin, { compose: '議事録' }); return entry(host, plugin, path) }
    // 名前の重なり（同じ形どうし、切り替えの途中で両方が載ったもの）、範囲の外、名前と場所の食い違い、別のホストと別の配布先。
    const lists = { 重なり: [alpha, alpha], 両方の形: [beta, place('beta', 'old', { compose: '議事録' })], 範囲の外: [misplace('alpha', '../other')], 名前の違う場所: [misplace('gamma', 'plugins/delta')],
      別のホスト: [misplace('beta', placeOf(other, 'new', 'beta'))], 別の配布先: [misplace('beta', 'distributions/copilot/beta')], 決まりの外: [misplace('beta', 'tools/beta')], 使えない名前: [entry(host, '../other', 'plugins/../other')],
      別の種類: [{ name: 'alpha', source: { source: 'github', repo: 'x/y' } }], 本体が無い: [entry(host, 'gone', 'plugins/gone')] }
    for (const [label, entries] of Object.entries(lists)) {
      publish(entries)
      await refuse('議事録').catch(error => { throw Error(`${label}: ${error.message}`) })
    }
    publish([beta])
    const file = join(root, placeOf(host, 'new', 'beta'), manifest), text = JSON.parse(readFileSync(file, 'utf8'))
    for (const [label, content] of Object.entries({ 読めない: '{', 名前の違い: { ...text, name: 'x' }, ...(host === 'codex' && { 知らない版: { ...text, $schema: schema.replace('1.0.0', '2.0.0') }, 標準でない: { ...text, $schema: undefined } }) })) {
      put(file, content)
      await refuse('議事録').catch(error => { throw Error(`${label}: ${error.message}`) })
    }
    rmSync(file)
    await refuse('議事録')
    put(file, text)
    put(join(root, placeOf(host, 'new', 'beta'), 'skills/compose/SKILL.md'), skillText('different', '議事録'))
    await refuse('議事録')
    // 通常のフォルダの代わりにリンクがあるとき。
    const outside = placePlugin(join(temporary(t, 'v100-外-'), 'linked'), 'new', host, 'linked', { compose: '議事録' })
    linkDirectory(root, placeOf(host, 'new', 'linked'), outside)
    publish([entry(host, 'linked', placeOf(host, 'new', 'linked'))])
    await refuse('議事録')
  })

  both('V100-08 ほかの名前から見えるファイル、1 MiB を超えるファイル、綴りの違うルートでは、読まずに止まる', {}, async (t, host) => {
    const { root, found, refuse } = market(t, host, [['alpha', 'new', { compose: '議事録' }]])
    const file = join(root, placeOf(host, 'new', 'alpha'), 'skills/compose/SKILL.md'), text = readFileSync(file, 'utf8')
    assert.equal((await found('議事録')).length, 1)
    const limit = 1024 * 1024, fill = size => text + 'x'.repeat(size - Buffer.byteLength(text))
    writeFileSync(file, fill(limit))
    assert.equal((await found('議事録')).length, 1, '上限ちょうどを読まない')
    writeFileSync(file, fill(limit + 1))
    await refuse('議事録')
    writeFileSync(file, text)
    // 中身を、範囲の外の別の名前と共有しているもの。
    linkSync(file, join(root, '../別の名前'))
    await refuse('議事録')
    rmSync(join(root, '../別の名前'))
    assert.equal((await found('議事録')).length, 1)
    // 同じ場所を指す、別の綴り（リンクを通る場所）。
    linkDirectory(join(root, '..'), 'リンク', root)
    const { code, stdout } = await launch(process.execPath, [join(scriptsOf(host), 'suggest.mjs'), '--root', join(root, '../リンク'), '--host', host], { input: '議事録' })
    assert.deepEqual([code, stdout], [1, ''])
  })

  both('V100-08 入力は 1 行・6 語・512 バイトまで。何も書かず、余分な引数では動かない', {}, async (t, host) => {
    const { root, run, refuse } = market(t, host, [['alpha', 'old', { compose: `議事録 ${secret}` }], ['beta', 'new', { compose: '議事録' }]])
    const before = snapshot(root)
    await run('議事録')
    for (const input of ['', ' ', '議事録\nmarkdown', 'a'.repeat(520), 'aaa bbb ccc ddd eee fff ggg', 'a', '議事録;ls', '$(id)']) await refuse(input)
    await refuse('議事録', { args: ['--execute'] })
    await refuse('議事録', { args: ['--host', 'copilot'] })
    await refuse('議事録', { args: ['--root', 'relative'] })
    assertUnchanged(before, snapshot(root))
  })

  both('V100-07 操作名の対応表と、発話例からも探せる。除外の句には当てない', {}, async (t, host) => {
    const { root, publish, place, found, refuse } = market(t, host)
    const quoted = '---\nname: compose\ndescription: "Use when writing. SKIP if excluded."\ntrigger:\n  - "短縮操作"\n---\n'
    publish([place('alpha', 'new', { compose: 'x', other: 'y' }, { 'skills/compose/SKILL.md': quoted }), place('beta', 'old', { compose: '議事録' })])
    place('private', 'old', { compose: 'z' })
    const alias = (id, extra) => ({ id, byName: 0, byDescription: 0, byAlias: 1, ...extra })
    const table = (path, ...rows) => put(join(root, path), rows.join('\n'))
    table('.agent/references/commands.md', '| `/alpha:manual-select` | `$alpha:compose --sample` |', '| `/private:manual-select` | `$private:compose` |')
    assert.deepEqual(await found('manual-select'), [alias('alpha:compose')])
    assert.deepEqual(await found('excluded'), [])
    assert.deepEqual(await found('短縮操作'), [{ id: 'alpha:compose', byName: 0, byDescription: 1 }])
    // docs/commands.md があれば、そちらだけを見る。
    table('docs/commands.md', '| `/beta:manual-select` | `$beta:compose` |')
    assert.deepEqual(await found('manual-select'), [alias('beta:compose')])
    table('docs/commands.md', '| `/alpha:manual-select` | `$beta:compose` |')
    await refuse('manual-select')
    table('docs/commands.md')
    assert.deepEqual(await found('manual-select'), [])
  })

  test('V100-07 標準版と Copilot CLI 版は、手動の検索だけを含み、2 つのホストのカタログを同じように検索できる', async t => {
    for (const target of ['portable', 'copilot']) {
      const root = packaged(name, target)
      assert.deepEqual(readdirSync(join(root, 'skills')), ['suggest-skill'], target)
      // 自動推薦のフックの登録も、操作のコマンドも無い。
      assert.deepEqual(filesUnder(root).filter(path => /(?:^|\/)(?:hooks\.json|run\.mjs)$|^commands\//.test(path)), [], target)
      // 無いスキルの呼び方を案内しない。操作を頼まれたときの答え方は、補足に書いてある。
      const notes = readFileSync(join(root, 'references/host.md'), 'utf8'), readme = readFileSync(join(root, 'README.md'), 'utf8')
      assert.match(notes, /^## 自動推薦は無い$/m)
      assert.doesNotMatch(notes + readme, /[/$]skill-router(?::[a-z-]+)?[ `]/, target)
      assert.match(readme, /^\| スキル `skill-router` \| /m)
      const need = readme.split('\n').filter(line => /^\| (?:Node\.js|Python|Git|Bash) \|/.test(line))
      assert.deepEqual(need.length, 1, `${target}: 使わないランタイムを求めた`)
      const script = join(root, 'scripts/suggest.mjs')
      for (const host of hosts) {
        const { found } = market(t, host, [['alpha', 'old', { compose: '議事録' }], ['beta', 'new', { compose: '議事録' }]])
        assert.deepEqual((await found('議事録', { script })).map(({ id }) => id), ['alpha:compose', 'beta:compose'], `${target} ${host}`)
      }
    }
  })

  test('V100-07 このリポジトリのカタログと、本物の配布物を参照するカタログの両方で、操作名から探せる', async t => {
    for (const host of hosts) {
      const script = join(scriptsOf(host), 'suggest.mjs')
      const expected = { id: 'skill-router:skill-router', byName: 0, byDescription: 1, byAlias: 1 }
      const real = await launch(process.execPath, [script, '--root', repository, '--host', host], { input: 'router-rebuild' })
      assert.equal(real.code, 0, real.stderr)
      assert.deepEqual(JSON.parse(real.stdout).candidates[0], expected, host)
      // 切り替えた後の形。
      const { root, publish, found } = market(t, host)
      const plugins = ['session-usage', 'skill-router']
      for (const plugin of plugins) cpSync(distributionOf(plugin, host), join(root, placeOf(host, 'new', plugin)), { recursive: true })
      publish(plugins.map(plugin => entry(host, plugin, placeOf(host, 'new', plugin))))
      put(join(root, 'docs/commands.md'), '| `/skill-router:router-rebuild` | `$skill-router:skill-router router-rebuild` |\n')
      assert.deepEqual((await found('router-rebuild'))[0], expected, host)
      assert.ok((await found('使用量')).some(({ id }) => id === 'session-usage:local-usage'), host)
      assert.ok(existsSync(join(root, placeOf(host, 'new', 'skill-router'), 'skills/suggest-skill/SKILL.md')))
    }
  })
})
