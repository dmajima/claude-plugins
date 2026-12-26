// 保存先（索引・設定・記録の base と、実行環境の venvBase）と、止める印の場所の決め方。
// 期待の根拠: 現行の保存先の一覧（docs/restructure/inventory-storage.md の 1.3 節の P1〜P4 と SR-09）、旧構成の test_resolve_base.py。
// 同じ条件を、旧構成の Bash（resolve_base.sh）と、同梱の Python（config_io.py）にも与えて、同じ場所になることを見る。
import assert from 'node:assert/strict'
import { chmodSync, existsSync, mkdirSync, realpathSync, rmSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { hosts } from '../../support/fire.mjs'
import { linkDirectory } from '../../support/links.mjs'
import { filesUnder, launch, repository, temporary, windows } from '../../support/repo.mjs'
import { bash, machine, part, put, python, scriptsOf, withPython } from './support.mjs'

const { checkStorage, findPlaces, flagOf, isDisabled } = await part('lib/places.mjs')
const { accountHome } = await part('_shared/launch/entry.mjs')
const tail = '.local/plugins/skill-router'
const earlier = join(repository, 'plugins/skill-router/references/scripts/commands/resolve_base.sh')
const comparing = existsSync(earlier) ? {} : { skip: '旧構成（plugins/skill-router）を撤去した後は、比べる相手が無い' }
const disposable = process.env.V100_DISPOSABLE_HOME === '1' ? withPython : { skip: '本番のホームに書いてしまうので、V100_DISPOSABLE_HOME=1 を設定した、捨ててよい環境（コンテナなど）でだけ動かす' }

// 使い捨てのホームと、開いたリポジトリ。
function ground(t) {
  const root = join(realpathSync.native(temporary(t, 'v100-places-')), '場所 1')
  const at = path => join(root, path)
  for (const path of ['home', 'repo/.git', 'repo/sub/deep', 'plain']) mkdirSync(at(path), { recursive: true })
  return { root, at, home: at('home') }
}

// 条件と、期待する base・venvBase・印を探す場所。場所は root からの相対で書く。null は、使える場所が無いこと。
const cases = [
  ['P1 専用のデータ領域があれば、それだけを使う', 'claude', { data: 'data' }, 'data', 'data', ['data', `repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P1 前後の空白を除く', 'claude', { data: at => `  ${at('data 2')}  ` }, 'data 2', 'data 2', ['data 2', `repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P1 先頭の ~ はホーム', 'claude', { data: () => '~/router-data' }, 'home/router-data', 'home/router-data', ['home/router-data', `repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P2 無ければ、リポジトリの中。実行環境は設定フォルダの下', 'claude', {}, `repo/.claude/${tail}`, `home/.claude/${tail}`, [`repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P2 空の値は、無いのと同じ', 'claude', { data: () => '', config: () => '' }, `repo/.claude/${tail}`, `home/.claude/${tail}`, [`repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P2 相対の値は使わない', 'claude', { data: () => 'relative/data' }, `repo/.claude/${tail}`, `home/.claude/${tail}`, [`repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P2 作れない場所は使わない', 'claude', { data: 'blocked' }, `repo/.claude/${tail}`, `home/.claude/${tail}`, [`repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P2 下のフォルダを開いても、Git のルート', 'claude', { project: 'repo/sub/deep' }, `repo/.claude/${tail}`, `home/.claude/${tail}`, [`repo/.claude/${tail}`, `home/.claude/${tail}`]],
  ['P2 途中がリンクなら、リポジトリの中を使わない', 'claude', { project: 'linked' }, `home/.claude/${tail}`, `home/.claude/${tail}`, [`home/.claude/${tail}`]],
  ['P3 Git の外なら、設定フォルダの下', 'claude', { project: 'plain' }, `home/.claude/${tail}`, `home/.claude/${tail}`, [`home/.claude/${tail}`]],
  ['P3 設定フォルダを替えたら、その下だけ', 'claude', { project: 'plain', config: 'custom 2' }, `custom 2/${tail}`, `custom 2/${tail}`, [`custom 2/${tail}`]],
  ['P3 ホームを開いても、ホームより上の .git は見ない', 'claude', { project: 'home' }, `home/.claude/${tail}`, `home/.claude/${tail}`, [`home/.claude/${tail}`]],
  ['P3 設定フォルダが相対なら、使える場所が無い', 'claude', { project: 'plain', config: () => 'relative' }, null, null, []],
  ['P3 設定フォルダの下がリンクなら、使える場所が無い', 'claude', { project: 'plain', config: 'redirected' }, null, null, []],
  ['P4 Codex は、設定フォルダの下だけ。専用のデータ領域もリポジトリも見ない', 'codex', { data: 'data' }, `home/.codex/${tail}`, `home/.codex/${tail}`, [`home/.codex/${tail}`]],
  ['P4 CODEX_HOME を替えたら、その下だけ', 'codex', { config: 'custom 3' }, `custom 3/${tail}`, `custom 3/${tail}`, [`custom 3/${tail}`]],
  ['P4 CODEX_HOME が相対なら、使える場所が無い', 'codex', { config: () => 'relative' }, null, null, []]
]
function prepare(t) {
  const { root, at, home } = ground(t)
  put(at('blocked'), 'ファイル')
  mkdirSync(at('.git')) // ホームより上のリポジトリ
  mkdirSync(at('linked/.git'), { recursive: true })
  mkdirSync(at('elsewhere'))
  linkDirectory(root, 'linked/.claude/.local', at('elsewhere'))
  linkDirectory(root, 'redirected/.local', at('elsewhere'))
  // 上に .git の無い場所。
  const outside = realpathSync.native(temporary(t, 'v100-外-'))
  mkdirSync(join(outside, 'plain'))
  const given = ([, host, { data, config, project = 'repo' }]) => {
    const full = value => typeof value === 'function' ? value(at) : value && at(value)
    return { host, data: full(data), config: full(config), project: project === 'plain' ? join(outside, 'plain') : at(project) }
  }
  return { root, at, home, given }
}

describe('skill-router の保存先', { concurrency: 4 }, () => {
  test('V100-12 条件ごとに、決めた場所になる', t => {
    const { at, home, given } = prepare(t)
    for (const item of cases) {
      const [label, , , base, venvBase, flags] = item
      const full = path => path && at(path)
      const found = findPlaces(given(item), home)
      assert.deepEqual([found.base, found.venvBase, found.flags.filter(Boolean)], [full(base), full(venvBase), flags.map(full)], label)
      // 実行環境の場所は、どの条件でも、開いたリポジトリの中にならない。
      assert.ok(!found.venvBase?.startsWith(at('repo')), label)
    }
  })

  test('V100-12 同じ条件で、旧構成の Bash 版と同じ場所になる', comparing, async t => {
    const { root, home, given } = prepare(t)
    // Git Bash の綴り（/c/…、/tmp/…）を、比べる前に Windows の綴りに直させる。
    const script = put(join(root, 'ask.sh'), `source ${JSON.stringify(earlier.replaceAll('\\', '/'))}
spell() { local value; value="$("$@" 2>/dev/null)" || { printf '%s\\n' none; return; }; ${windows ? 'cygpath -w -- "$value"' : 'printf \'%s\\n\' "$value"'}; }
spell skill_router_base
spell skill_router_venv_base
while IFS= read -r line; do [[ -n "$line" ]] && spell printf '%s' "$line"; done < <(skill_router_disabled_candidates 2>/dev/null)
`)
    await Promise.all(cases.map(async item => {
      const { host, data, config, project } = given(item)
      const now = findPlaces(given(item), home)
      const env = { HOME: home, USERPROFILE: home, LC_ALL: 'C.UTF-8', SKILL_ROUTER_HOST: host, CLAUDE_PLUGIN_DATA: data, CLAUDE_CONFIG_DIR: host === 'claude' ? config : undefined, CODEX_HOME: host === 'codex' ? config : undefined, CLAUDE_PROJECT_DIR: project }
      const { code, stdout, stderr } = await launch(bash, ['--noprofile', '--norc', script.replaceAll('\\', '/')], { cwd: root, env })
      assert.equal(code, 0, stderr)
      const spelled = path => join(path, '.')
      const [base, venvBase, ...flags] = stdout.trim().split(/\r?\n/).map(line => line === 'none' ? null : spelled(line))
      assert.deepEqual([now.base, now.venvBase, now.flags.filter(Boolean)], [base, venvBase, flags], item[0])
    }))
  })

  test('V100-12 同じ条件で、同梱の Python と同じ場所になる', withPython, async t => {
    const { root, home, given } = prepare(t)
    const variables = cases.map(item => {
      const { host, data, config, project } = given(item)
      return { SKILL_ROUTER_HOST: host, CLAUDE_PLUGIN_DATA: data, [host === 'codex' ? 'CODEX_HOME' : 'CLAUDE_CONFIG_DIR']: config, CLAUDE_PROJECT_DIR: project, HOME: home, USERPROFILE: home }
    })
    const script = put(join(root, 'ask.py'), `import json, os, sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, sys.argv[1])
import config_io
names = ("SKILL_ROUTER_HOST", "CLAUDE_PLUGIN_DATA", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "CLAUDE_PROJECT_DIR", "HOME", "USERPROFILE")
def ask(find):
    try:
        return str(find())
    except OSError:
        return None
for case in json.load(open(sys.argv[2], encoding="utf-8")):
    for name in names:
        os.environ.pop(name, None)
    os.environ.update(case)
    print(json.dumps([ask(config_io.resolve_base_dir), ask(config_io.resolve_venv_base)]))
`)
    const list = put(join(root, 'cases.json'), variables)
    const { code, stdout, stderr } = await launch(python, ['-I', '-B', '-X', 'utf8', script, join(scriptsOf('claude'), 'routing'), list], { cwd: root })
    assert.equal(code, 0, stderr)
    const answers = stdout.trim().split(/\r?\n/).map(line => JSON.parse(line))
    for (const [i, item] of cases.entries()) {
      const now = findPlaces(given(item), home)
      assert.deepEqual([now.base, now.venvBase], answers[i], item[0])
    }
  })

  test('V100-12 止める印は、使える場所のどれか 1 つにあれば効く。選んでいない設定フォルダの印は見ない', t => {
    const { at, home } = ground(t)
    const given = { host: 'claude', data: at('data'), project: at('repo') }
    assert.equal(isDisabled(findPlaces(given, home)), false)
    for (const base of ['data', `repo/.claude/${tail}`, `home/.claude/${tail}`]) {
      const flag = put(flagOf(at(base)), '')
      assert.equal(isDisabled(findPlaces(given, home)), true, base)
      assert.equal(isDisabled(findPlaces({ host: 'codex', project: at('repo') }, home)), false, 'Codex は、Claude Code の印を見ない')
      if (base.startsWith('home')) assert.equal(isDisabled(findPlaces({ ...given, config: at('custom') }, home)), false, '既定の設定フォルダの印を、別の設定フォルダで見た')
      rmSync(flag)
    }
    put(flagOf(at(`home/.codex/${tail}`)), '')
    assert.equal(isDisabled(findPlaces({ host: 'codex', project: at('repo') }, home)), true)
    // ディレクトリは印ではない。
    mkdirSync(flagOf(at('data')), { recursive: true })
    assert.equal(isDisabled(findPlaces(given, home)), false)
  })

  test('V100-12 設定フォルダの指定が無ければ、環境変数の HOME ではなく、OS のアカウントのホームに置く', disposable, async t => {
    for (const host of hosts) {
      const base = join(accountHome(), `.${host}`, tail)
      assert.ok(!existsSync(base), '捨ててよい環境に、前の記録が残っている')
      // もともと無かった所から下を、終わったら消す。
      let top = base
      while (!existsSync(dirname(top))) top = dirname(top)
      t.after(() => rmSync(top, { recursive: true, force: true }))
      const pc = machine(t, host), cwd = join(pc.root, 'Git の外'), other = join(pc.root, '別のホーム')
      mkdirSync(cwd)
      const options = { cwd, env: { CLAUDE_CONFIG_DIR: undefined, CODEX_HOME: undefined, CLAUDE_PLUGIN_DATA: undefined, CLAUDE_PROJECT_DIR: cwd, HOME: other, USERPROFILE: other } }
      const { status, stderr } = await pc.run({ session_id: 's', cwd, hook_event_name: 'SessionStart', source: 'startup' }, options)
      assert.deepEqual([status, stderr], [0, ''])
      assert.ok(filesUnder(base).some(path => /^index-[0-9a-f]{32}\.json$/.test(path)) && existsSync(join(base, 'runtime/workspace/.venv-ready')), host)
      const state = await pc.operate(['router-status'], options)
      assert.equal(state.code, 0, state.stderr)
      const answer = JSON.parse(state.stdout)
      assert.deepEqual([answer.base, answer.venv_base], [base, base])
      assert.deepEqual(filesUnder(other), [])
    }
  })

  test('V100-12 書いてよい置き場か。リンク・Git のルート・追跡済みは断り、未除外は状態として返す', async t => {
    const { root, at, home } = ground(t)
    const git = (...args) => launch('git', ['-C', at('tracked'), ...args], { env: { GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null' } })
    const refused = { usable: false, ignored: null, line: null }
    assert.deepEqual(checkStorage(at('home/data'), home), { usable: true, ignored: null, line: null }, 'Git の外')
    mkdirSync(at('tracked'))
    await git('init', '-q', '--template=')
    const base = at(`tracked/.claude/${tail}`)
    assert.deepEqual(checkStorage(base, home), { usable: true, ignored: false, line: '/.claude/.local/' })
    assert.deepEqual(checkStorage(at('tracked/data/router'), home), { usable: true, ignored: false, line: '/data/router/' })
    put(at('tracked/.gitignore'), '/.claude/.local/\n')
    assert.deepEqual(checkStorage(base, home), { usable: true, ignored: true, line: '/.claude/.local/' })
    assert.deepEqual(checkStorage(at('tracked'), home), refused, 'ルートそのもの')
    put(flagOf(base), '')
    await git('add', '-f', '--', '.claude')
    assert.deepEqual(checkStorage(base, home), refused, '追跡済み')
    linkDirectory(root, 'home/via', at('plain'))
    assert.deepEqual(checkStorage(at('home/via/data'), home), refused, 'リンクを通る')
    mkdirSync(flagOf(at('home/folder')), { recursive: true })
    assert.deepEqual(checkStorage(at('home/folder'), home), refused, '印の名前のディレクトリ')
    if (!windows) {
      mkdirSync(at('home/closed'), { mode: 0o755 })
      chmodSync(at('home/closed'), 0o500)
      if (process.getuid() !== 0) assert.equal(findPlaces({ host: 'claude', data: at('home/closed'), project: at('repo') }, home).venvBase, at(`home/.claude/${tail}`), '書けないデータ領域')
    }
  })
})
