// 導入済みのパッケージの 2 つの形（旧構成の plugins/<名前>/ の写しと、新構成の distributions/<対象>/<名前>/ の写し）を、
// 索引作りと推薦が同じように読むこと。プラグインごとに配布物へ切り替えるので、利用者の端末では、必ず 2 つの形が並ぶ。
// 期待の根拠: 調べた結果（docs/restructure/inventory-checks.md の T4 と 236 行目）、旧構成の tests/harness/router-switch.mjs。
import assert from 'node:assert/strict'
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { distributionOf, hosts } from '../../support/fire.mjs'
import { launch, repository } from '../../support/repo.mjs'
import { machine, manifests, name, placePlugin, python, schema, withPython } from './support.mjs'

const plugins = {
  minutes: { 'write-minutes': '会議の文字起こしから議事録を作成する。「議事録を作って」「会議のメモをまとめて」で使う。', render: '議事録を Word の文書に書き出す。「議事録を Word にして」で使う。' },
  billing: { 'make-invoice': '見積書と請求書を作成する。「請求書を作って」「見積書を作成」で使う。', render: '請求書を PDF に書き出す。「請求書を PDF にして」で使う。' },
  charts: { 'draw-chart': '表のデータからグラフを描く。「売上のグラフを描いて」で使う。SKIP when editing 請求書.' }
}
const everything = Object.entries(plugins).flatMap(([plugin, skills]) => Object.keys(skills).map(skill => `${plugin}:${skill}`)).sort()
// 入力と、勧めるはずのスキル。期待は、旧構成の採点（route.py）で決めた。「取引先に…」は、語が 1 つしか合わず、点数が足りない。
const prompts = [['会議の文字起こしから議事録を作って', 'minutes:write-minutes'], ['見積書を作成', 'billing:make-invoice'], ['請求書を PDF にして', 'billing:render'], ['売上のグラフを描いて', 'charts:draw-chart'], ['取引先に出す請求書を作って', null], ['天気を教えて', null]]
const layouts = { 旧だけ: ['old', 'old', 'old'], 新だけ: ['new', 'new', 'new'], 混在: ['old', 'new', 'old'] }
const callOf = (host, skill) => (host === 'codex' ? '$' : '/') + skill

// 旧構成の本体。撤去された後は、比べる相手が無い。
const earlier = join(repository, 'plugins/skill-router/references/scripts/routing')
async function earlierRun(pc, script, input) {
  const env = { ...pc.env, SKILL_ROUTER_HOST: pc.host, HOME: pc.root, USERPROFILE: pc.root }
  const { code, stdout, stderr } = await launch(python, ['-I', '-B', '-X', 'utf8', join(earlier, script)], { cwd: pc.repo, env, input: input && JSON.stringify(input) })
  assert.equal(code, 0, stderr)
  return stdout
}

describe('skill-router が読むパッケージの形', { concurrency: 4 }, () => {
  test('V100-07 旧だけ・新だけ・混在のどれでも、索引に入るスキルと、推薦の文が同じになる', withPython, async t => {
    for (const host of hosts) {
      const results = await Promise.all(Object.entries(layouts).map(async ([label, forms]) => {
        const pc = machine(t, host)
        Object.entries(plugins).forEach(([plugin, skills], i) => pc.install(plugin, placePlugin(pc.cache(plugin, '1.0.0'), forms[i], host, plugin, skills)))
        assert.equal((await pc.start()).stderr, '', label)
        const index = pc.indexed()
        assert.deepEqual(index.names, everything, `${host} ${label}`)
        assert.deepEqual([index.stats.total_plugins_enabled, index.stats.skipped_plugins], [3, 0])
        const said = []
        for (const [prompt, skill] of prompts) {
          const answer = await pc.ask(prompt)
          said.push(answer.said)
          if (skill) assert.ok(answer.said?.includes(callOf(host, skill)), `${host} ${label} ${prompt}: ${answer.said ?? answer.stderr}`)
          else assert.equal(answer.said, null)
        }
        // 旧い形だけの端末では、旧構成の索引作り・採点とも、同じ結果になる。
        if (label === '旧だけ' && existsSync(earlier)) {
          const plain = ({ skills, inverted }) => JSON.parse(JSON.stringify({ skills, inverted }, (key, value) => ['extracted_at', 'generated_at'].includes(key) ? undefined : value))
          await earlierRun(pc, 'build_index.py')
          assert.deepEqual(plain(index), plain(pc.indexed()), `${host}: 旧構成の索引と違う`)
          for (const [i, [prompt]] of prompts.entries()) {
            const text = await earlierRun(pc, 'route.py', { prompt, session_id: 'earlier', cwd: pc.repo })
            const context = text.trim() ? JSON.parse(text).hookSpecificOutput.additionalContext.replace('[skill-router]', '[skill-router:recommend]') : null
            assert.equal(said[i], context, `${host}: 旧構成の推薦と違う`)
          }
        }
        return said
      }))
      assert.deepEqual(results[1], results[0], `${host}: 旧だけと新だけ`)
      assert.deepEqual(results[2], results[0], `${host}: 旧だけと混在`)
    }
  })

  test('V100-08 Codex の、公開する範囲を決められないパッケージだけを外し、ほかは入れる', withPython, async t => {
    const pc = machine(t, 'codex')
    const standard = (plugin, more) => ({ ...manifests.new.codex(plugin)['plugin.json'], ...more })
    const native = (plugin, more) => ({ ...manifests.old.codex(plugin)['.codex-plugin/plugin.json'], ...more })
    const other = 'https://example.invalid/tool.schema.json'
    // [名前, 入る Skill, ファイル（plugin.json と .codex-plugin/plugin.json）]
    const cases = [
      ['standard-only', ['first', 'second'], [standard('standard-only')]],
      ['earlier-only', ['first', 'second'], [null, native('earlier-only')]],
      ['earlier-one', ['second'], [null, native('earlier-one', { skills: './skills/second' })]],
      ['both-one', ['first'], [standard('both-one'), native('both-one', { skills: './skills/first/' })]],
      ['both-all', ['first', 'second'], [standard('both-all'), native('both-all')]],
      ['both-default', ['first', 'second'], [standard('both-default'), native('both-default', { skills: undefined })]],
      // 標準の形は skills/ に決まっている。manifest に書いてあっても、選択とはみなさない。
      ['standard-says', ['first', 'second'], [standard('standard-says', { skills: './skills/first/' })]],
      // ほかの道具が使う同じ名前のファイルは、manifest とみなさない。
      ['other-tool', ['second'], [{ $schema: other, name: 'x' }, native('other-tool', { skills: './skills/second/' })]],
      ['other-only', [], [{ $schema: other, name: 'other-only' }]],
      ['no-schema', [], [standard('no-schema', { $schema: undefined })]],
      ['no-manifest', [], []],
      ['broken-standard', [], ['{', native('broken-standard')]],
      ['broken-earlier', [], [standard('broken-earlier'), '{']],
      ['list', [], [null, '[]']],
      ['wrong-name', [], [standard('someone-else'), native('wrong-name')]],
      ['wrong-earlier', [], [standard('wrong-earlier'), native('someone-else')]],
      ['later-standard', [], [standard('later-standard', { $schema: schema.replace('1.0.0', '2.0.0') })]],
      ['outside', [], [null, native('outside', { skills: './skills/../../x/' })]],
      ['listed', [], [null, native('listed', { skills: ['./skills/first/'] })]]
    ]
    for (const [plugin, , [common = null, native = null]] of cases) {
      pc.install(plugin, placePlugin(pc.cache(plugin, '1.0.0'), 'new', 'codex', plugin, { first: `${plugin} の 1 つ目`, second: `${plugin} の 2 つ目` }, { 'plugin.json': common, '.codex-plugin/plugin.json': native }))
    }
    await pc.start()
    const index = pc.indexed()
    const found = plugin => index.names.filter(id => id.startsWith(plugin + ':')).map(id => id.split(':')[1])
    for (const [plugin, expected] of cases) assert.deepEqual(found(plugin), expected, plugin)
    assert.equal(index.names.length, cases.flatMap(([, expected]) => expected).length)
  })

  const moved = { 'make-mock': '設計書から画面のモックを作る。「画面モックを作成」「設計書からモック生成」で使う。', capture: '画面のモックを撮影する。「モックを撮影して」「撮影環境を削除して」で使う。' }
  const wanted = [['画面モックを作成', 'make-mock'], ['モックを撮影して', 'capture']]
  // plugin が null のときは、どちらの入力でも勧めないことを見る。
  async function recommended(pc, plugin, label) {
    for (const [prompt, skill] of wanted) {
      const { said } = await pc.ask(prompt)
      if (plugin) assert.ok(said?.includes(`${plugin}:${skill}`), `${pc.host} ${label}: ${said}`)
      else assert.equal(said, null, `${pc.host} ${label}: 無くなったスキルを勧めた`)
    }
  }
  const placeIn = pc => (plugin, version, form, skills) => placePlugin(pc.cache(plugin, version), form, pc.host, plugin, skills)

  test('V100-07 別の名前のプラグインへ移した後は、古い索引の名前を勧めず、次の開始で作り直す。並べて入れても、名前が混ざらない', withPython, async t => {
    await Promise.all(hosts.map(async host => {
      const pc = machine(t, host)
      const place = placeIn(pc)
      const names = (plugin, skills) => Object.keys(skills).map(skill => `${plugin}:${skill}`).sort()
      const old = place('bridge', '1.0.0', 'old', moved)
      pc.install('bridge', old)
      await pc.start()
      assert.deepEqual(pc.indexed().names, names('bridge', moved))
      await recommended(pc, 'bridge', '入れ替えの前')
      const next = { ...moved, define: '画面の設計を定義する。「画面設計を定義」で使う。' }
      pc.install('bridge', null)
      pc.install('harness', place('harness', '4.0.0', 'new', next))
      rmSync(join(pc.config, 'plugins/cache/market/bridge'), { recursive: true })
      await recommended(pc, null, '入れ替えの後')
      assert.deepEqual(pc.indexed().names, names('bridge', moved), '入力の処理が、索引を書き換えた')
      await pc.start()
      assert.deepEqual(pc.indexed().names, names('harness', next))
      await recommended(pc, 'harness', '次の開始の後')
      // 並べて入れて、古いほうを外す。
      pc.install('bridge', place('bridge', '1.0.0', 'old', moved))
      await pc.start()
      assert.deepEqual(pc.indexed().names, [...names('bridge', moved), ...names('harness', next)].sort())
      pc.install('bridge', null)
      await pc.start()
      assert.deepEqual(pc.indexed().names, names('harness', next))
    }))
  })

  test('V100-07 同じ名前のまま旧い形の版から新しい形の版へ上げても、次の開始から、同じように勧める', withPython, async t => {
    await Promise.all(hosts.map(async host => {
      const pc = machine(t, host)
      const place = placeIn(pc)
      pc.install('tool', place('tool', '1.0.0', 'old', moved))
      await pc.start()
      await recommended(pc, 'tool', '更新の前')
      pc.install('tool', place('tool', '2.0.0', 'new', moved))
      rmSync(pc.cache('tool', '1.0.0'), { recursive: true })
      await recommended(pc, null, '更新の後')
      await pc.start()
      await recommended(pc, 'tool', '更新の後の、次の開始')
    }))
  })

  test('V100-07 本物の配布物を入れても、公開しているスキルが全部入る。検体の形は、本物と同じ', withPython, async t => {
    const places = ['plugin.json', '.codex-plugin/plugin.json', '.claude-plugin/plugin.json']
    await Promise.all(hosts.map(async host => {
      const pc = machine(t, host)
      const expected = []
      for (const plugin of ['session-usage', name]) {
        const real = distributionOf(plugin, host)
        const present = places.filter(path => existsSync(join(real, path)))
        const sample = manifests.new[host](plugin)
        assert.deepEqual(present, Object.keys(sample), `${host} ${plugin}: 検体と、manifest の置き場が違う`)
        const meta = JSON.parse(readFileSync(join(real, present[0]), 'utf8')), imitation = sample[present[0]]
        assert.deepEqual([meta.$schema, meta.name, 'skills' in meta], [imitation.$schema, imitation.name, 'skills' in imitation], `${host} ${plugin}`)
        const folder = pc.cache(plugin, meta.version)
        mkdirSync(folder, { recursive: true })
        cpSync(real, folder, { recursive: true })
        pc.install(plugin, folder)
        expected.push(...readdirSync(join(real, 'skills')).map(skill => `${plugin}:${skill}`))
      }
      await pc.start()
      assert.deepEqual(pc.indexed().names, expected.sort(), host)
      // 説明文が引用している言い方（旧構成の採点でも、この語で届く）。
      assert.ok((await pc.ask('インデックスを再構築')).said?.includes(callOf(host, `${name}:${name}`)))
    }))
  })
})
