// V100-01・03・06・16(a) 作る側の検査が、合わない正本や、配布物から落ちたものを、知らせずに合格にしないこと。
// 期待は、設計書 1.2 節・3 章・5 章・5.1〜5.5 節・8.2 節の文面と、独立したレビューの指摘（知らせずに通っていた形）から決める。
// 不合格にするものは理由コードを、続けてよいものは警告か報告が出ることを見る。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { chmodSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { parseYaml } from '../reader/yaml.mjs'
import { adapter, builtRepository, core, mapFile, output, placeSkill, skillText, sourceRepository, targetsFile } from '../support/example.mjs'
import { allTargets, assertPassed, assertRejected, at, categoriesOf, cli, cloned, commit, editJson, editText, explain, git, has, launch, native, readBytes, readJson, readText, remove, temporary, windows, write } from '../support/repo.mjs'

const { parseFrontmatter } = await import(pathToFileURL(join(native, 'text.mjs')))
const source = t => cloned(t, 'source', sourceRepository)
const built = t => cloned(t, 'built', builtRepository)
const plan = root => cli(root, ['plan', '--name', 'example', '--verbose'])
const validate = root => cli(root, ['validate', '--name', 'example'])
const noted = (result, code) => (result.data?.notes ?? []).some(note => note.includes(` ${code} `)) || result.items.some(item => item.code === code)
// 種類の列は、配布先ごとの分類。既定は全て必須。
const list = (root, change) => editJson(root, targetsFile(), change)
const skillFile = `${core()}/skills/inspect/SKILL.md`

// [番号, 題名, 正本の変え方, 不合格の理由コード]
const rejected = [
  ['V100-01', '規格の固定の場所の種類が違う: skills がファイル', root => { remove(root, `${core()}/skills`); write(root, `${core()}/skills`, 'x\n') }, 'LOCATION_KIND'],
  ['V100-01', '規格の固定の場所の種類が違う: mcp.json がディレクトリ', root => { remove(root, `${core()}/mcp.json`); write(root, `${core()}/mcp.json/x.json`, '{}\n') }, 'LOCATION_KIND'],
  ['V100-01', '規格の固定の場所の種類が違う: plugin.json がディレクトリ', root => { remove(root, `${core()}/plugin.json`); write(root, `${core()}/plugin.json/x.json`, '{}\n') }, 'LOCATION_KIND'],
  ['V100-03', 'license が文字列でない Skill', root => placeSkill(root, 'probe', { extra: ['license: 1'] }), 'SKILL_LICENSE'],
  ['V100-03', '役割定義の本文に、ホスト固有の項目がある', root => editText(root, `${core()}/agents/inspector.md`, text => text.replace('---\n\n#', 'model: sonnet\n---\n\n#')), 'AGENT_FIELD'],
  ['V100-03', '役割定義の名前が、ファイル名と違う', root => editText(root, `${core()}/agents/inspector.md`, text => text.replace('name: inspector', 'name: other')), 'AGENT_FIELD'],
  ['V100-06', '役割定義の道具が空の並び（全ての道具を許すことになる）', root => editJson(root, `${adapter('claude-code')}/agents/inspector.json`, data => { data.frontmatter.tools = [] }), 'OVERLAY_SCHEMA'],
  ['V100-06', '標準版の必須に、フックがある', root => list(root, data => { delete data.targets.portable.unsupported; data.targets.portable.required.push('hook:edit-advice') }), 'HOOK_PORTABLE'],
  ['V100-06', '標準版の任意に、フックがある', root => list(root, data => { delete data.targets.portable.unsupported; data.targets.portable.optional = ['hook:edit-advice'] }), 'HOOK_PORTABLE'],
  ['V100-06', 'フックの登録が Schema に合わない', root => editJson(root, `${adapter('codex')}/hooks.json`, data => { data.features = [] }), 'HOOKS_SCHEMA'],
  ['V100-06', '機能の実体を、配布しない置き場（scripts/test/）に置いている', root => {
    write(root, `${core()}/scripts/test/edit-advice.mjs`, readText(root, `${core()}/scripts/hooks/edit-advice.mjs`))
    editJson(root, `${core()}/features.json`, data => { data.features['edit-advice'].module = 'scripts/test/edit-advice.mjs' })
  }, 'OUTPUT_INCOMPLETE'],
  ['V100-08', '守りの目印を、利用者単位の領域の外側から書いている（いつも見つからず、守りが働かない）', root => editJson(root, `${core()}/features.json`, data => { data.features['edit-advice'] = { ...data.features['edit-advice'], kind: 'guard', markers: { PreToolUse: ['.agent/.local/plugins/example/window.json'] } } }), 'FEATURES_SCHEMA'],
  ['V100-06', 'コマンドの説明が無い', root => write(root, `${adapter('claude-code')}/commands/check.md`, '---\nargument-hint: x\n---\n\n本文。\n'), 'COMMAND_FORM'],
  ['V100-06', 'コマンドの本文が無い', root => write(root, `${adapter('claude-code')}/commands/check.md`, '---\ndescription: 検査\n---\n'), 'COMMAND_FORM'],
  ['V100-06', 'コマンドの frontmatter を読めない', root => write(root, `${adapter('claude-code')}/commands/check.md`, '---\ndescription: 確認: 対象を調べる\n---\n\n本文。\n'), 'COMMAND_FORM'],
  ['V100-06', '最低対応版が無い', root => editJson(root, `${adapter('claude-code')}/adapter.json`, data => { delete data.host.minimumVersion }), ['HOST_VERSION', 'ADAPTER_SCHEMA']],
  ['V100-06', '最低対応版が、生成するものに要る下限より低い', root => editJson(root, `${adapter('claude-code')}/adapter.json`, data => { data.host.minimumVersion = '2.1.294' }), 'HOST_VERSION'],
  ['V100-06', 'フックの無いプラグインに、ランチャーを複製する', root => list(root, data => {
    data.features = []
    for (const entry of Object.values(data.targets)) for (const key of ['required', 'optional']) if (entry[key]) entry[key] = entry[key].filter(id => !id.startsWith('hook:'))
    delete data.targets.portable.unsupported
  }), 'LAYOUT_FORBIDDEN', root => { remove(root, `${core()}/features.json`); for (const target of ['codex', 'copilot', 'claude-code']) for (const file of ['hooks.json', 'run.mjs']) remove(root, `${adapter(target)}/${file}`); remove(root, `${core()}/scripts/hooks`) }],
  ['V100-05', 'MCP の起動の定義が指す同梱ファイルが無い', root => remove(root, `${core()}/scripts/serve.mjs`), 'MCP_FILE'],
  ['V100-04', 'MCP の作業ディレクトリが、プラグインのルートの外に出る', root => editJson(root, `${core()}/mcp.json`, data => { data.mcpServers['local-inspector'].cwd = '${PLUGIN_ROOT}/../x' }), 'MCP_CWD'],
  ['V100-04', 'MCP の command に、空白で区切った引数がある', root => editJson(root, `${core()}/mcp.json`, data => { data.mcpServers['local-inspector'].command = 'node serve.mjs' }), 'MCP_SCHEMA'],
  ['V100-05', 'MCP のヘッダーの値に、制御文字がある', root => editJson(root, `${core()}/mcp.json`, data => { data.mcpServers['local-inspector'] = { type: 'streamable-http', url: 'https://example.com/mcp', headers: { 'X-A': 'a\u0001b' } } }), 'MCP_HEADERS'],
  ['V100-02', '知らない拡張子の文字のファイルに、BOM がある', root => write(root, `${core()}/references/data.dat`, '\ufeffx\n'), 'TEXT_BOM'],
  ['V100-02', '知らない拡張子の文字のファイルに、CRLF がある', root => write(root, `${core()}/scripts/lib/tool.pl`, 'x\r\ny\r\n'), 'TEXT_NEWLINE'],
  ['V100-03', '知らない拡張子の文字のファイルに、見えない文字がある', root => write(root, `${core()}/references/data.dat`, 'x\u202ey\n'), 'INVISIBLE_TEXT'],
  ['V100-02', '文字のファイルに、NUL がある', root => write(root, `${core()}/references/x.md`, 'a\0b\n'), 'TEXT_ENCODING'],
  ['V100-02', 'README が UTF-8 でない', root => write(root, `${core()}/README.md`, Buffer.from([0x23, 0x20, 0x82, 0xa0, 0x0a])), 'TEXT_ENCODING'],
  ['V100-02', 'SKILL.md が UTF-8 でない', root => write(root, skillFile, Buffer.concat([Buffer.from('---\nname: inspect\ndescription: '), Buffer.from([0x82, 0xa0]), Buffer.from('\n---\n\n本文。\n')])), 'TEXT_ENCODING'],
  ...['`AskUserQuestion` で尋ねる。', '`~/.claude/settings.json` を読む。', '`Skill(skill: "x")` で起こす。', '`CODEX_HOME` を見る。', '`.codex/config.toml` を読む。', '`COPILOT_PLUGIN_ROOT` を使う。']
    .map(text => ['V100-03', `共通の本文に、特定のホストの前提がある: ${text}`, root => editText(root, skillFile, before => before + `\n${text}\n`), 'HOST_SPECIFIC']),
  ...['[資料](none.md "題名")', '[資料](<none.md>)', '[資料][x]\n\n[x]: none.md', '<a href="none.md">資料</a>', '![図](assets/none.png)', '[資料](references/checks.md#a) と [別](references/none.md)']
    .map(text => ['V100-03', `切れたリンク: ${text.replaceAll('\n', ' ')}`, root => editText(root, skillFile, before => before + `\n${text}\n`), 'REFERENCE_BROKEN'])
]
describe('知らせずに合格にしない（不合格にするもの）', { concurrency: 6 }, () => {
  for (const [id, title, change, codes, more] of rejected) test(`${id}(a) ${title}`, async t => {
    const root = await source(t)
    change(root)
    more?.(root)
    assertRejected(await plan(root), codes, { message: title })
  })
})

// [番号, 題名, 正本の変え方, 警告か報告の理由コード]
const reported = [
  ['V100-03', '許可一覧に無い Skill', root => placeSkill(root, 'extra', { listed: false }), 'SKILL_UNLISTED'],
  ['V100-04', '許可一覧に無い MCP サーバー', root => editJson(root, `${core()}/mcp.json`, data => { data.mcpServers.extra = { type: 'stdio', command: 'node' } }), 'MCP_UNLISTED'],
  ['V100-06', '許可一覧に無い機能', root => editJson(root, `${core()}/features.json`, data => { data.features.extra = data.features['edit-advice'] }), 'FEATURE_UNLISTED'],
  ['V100-06', '配布物に出ない extensions', root => editJson(root, `${core()}/plugin.json`, data => { data.extensions = { 'com.example': { a: 1 } } }), 'EXTENSION_IGNORED'],
  ['V100-06', 'targets.json に無い配布先のアダプター', root => list(root, data => { delete data.targets.copilot }), 'ADAPTER_UNUSED'],
  ['V100-06', '入口が、登録した機能を読み込んでいない', root => editText(root, `${adapter('codex')}/run.mjs`, text => text.replaceAll('edit-advice', 'other-advice')), 'HOOK_ENTRY'],
  ['V100-06', '同じ機能の 2 つの matcher が、どちらも正規表現', root => editJson(root, `${adapter('claude-code')}/hooks.json`, data => {
    const [group] = data.features['edit-advice'].PreToolUse
    data.features['edit-advice'].PreToolUse = [{ ...group, matcher: 'mcp__.*' }, { ...group, matcher: '.*__write' }]
  }), 'HOOK_OVERLAP'],
  ['V100-03', '同梱スクリプトを使うのに、ランタイムを書いていない Skill', root => placeSkill(root, 'probe', { body: '# 検体\n\n`scripts/run.mjs` を動かす。\n', files: { 'scripts/run.mjs': "console.log('x')\n" } }), 'SKILL_RUNTIME'],
  ['V100-03', '同梱資料に、特定のホストの前提がある', root => editText(root, `${core()}/skills/inspect/references/checks.md`, text => text + '\n`AskUserQuestion` は、Claude Code の道具である。\n'), 'HOST_SPECIFIC_NOTE'],
  ['V100-05', '標準の配布先では展開されない、URL の ${…}', root => {
    editJson(root, `${core()}/mcp.json`, data => { data.mcpServers.remote = { type: 'streamable-http', url: 'https://example.com/${NAME}' } })
    list(root, data => { data.mcpServers.push('remote'); for (const [target, entry] of Object.entries(data.targets)) target === 'claude-code' ? entry.unsupported = { 'mcp:remote': '試験のため' } : entry.required.push('mcp:remote') })
  }, 'MCP_NOT_EXPANDED']
]
describe('知らせて続けるもの', { concurrency: 6 }, () => {
  for (const [id, title, change, code] of reported) test(`${id}(a) ${title}`, async t => {
    const root = await source(t)
    change(root)
    const result = await plan(root)
    assertPassed(result, title)
    assert.ok(noted(result, code), `${code} が出ていない\n${(result.data.notes ?? []).join('\n')}`)
  })

  // 2 進のファイルには、文字の検査を当てない。
  test('V100-02(a) 画像などの 2 進のファイルは、そのまま入る', async t => {
    const root = await source(t)
    const data = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0xef, 0xbb, 0xbf, 0x0d, 0x0a, 0x00, 0xff])
    write(root, `${core()}/skills/inspect/assets/logo.png`, data)
    assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
    for (const target of allTargets) assert.deepEqual(readBytes(root, `${output(target)}/skills/inspect/assets/logo.png`), data, target)
  })
})

test('V100-13(a) 見つかる数が多すぎて全部を確かめられなければ、秘密値が無いとは言わない', async t => {
  const root = await built(t)
  // 個人の値の形をした行だけを、上限より多く並べる。それだけなら不合格にはならない（知らせるだけ）。
  write(root, `${core()}/references/many.md`, Array.from({ length: 1100 }, (_, i) => `C:\\\\Users\\\\person${i}\\\\x`).join('\n') + '\n')
  const result = await cli(root, ['validate', '--name', 'example'])
  assert.ok(result.items.some(item => item.code === 'SECRET_UNCHECKED'), explain(result))
  assert.notEqual(result.code, 0)
})

describe('中身の無い設定', { concurrency: 6 }, () => {
  for (const [file, name] of [[`${core()}/plugin.json`, 'plugin.json'], [targetsFile(), 'targets.json'], [`${core()}/mcp.json`, 'mcp.json'], [`${core()}/features.json`, 'features.json']]) test(`V100-01(a) ${name} の中身が null などなら、合格にしない`, async t => {
    const root = await source(t)
    for (const content of ['null', '0', 'false', '""', '[]', '']) {
      write(root, file, content + '\n')
      for (const command of ['plan', 'validate']) {
        const result = await cli(root, [command, '--name', 'example'])
        assert.equal(result.code, 1, `${name} が ${JSON.stringify(content)} の ${command}\n${explain(result)}`)
        assert.ok(result.errors.length || result.data?.message, '理由を示す')
      }
    }
  })
})

// --- Skill の名前と、配布しない種類 --------------------------------------------------------------------------

test('V100-03(a) test・tests・evals という名前の Skill も、全ての配布先に入る。除いた種類は対応表に残る', async t => {
  const root = await source(t)
  for (const skill of ['test', 'tests', 'evals']) placeSkill(root, skill)
  assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
  for (const target of allTargets) for (const skill of ['test', 'tests', 'evals']) assert.ok(has(root, `${output(target)}/skills/${skill}/SKILL.md`), `${target} の ${skill}`)
  for (const target of allTargets) assert.ok(readJson(root, mapFile()).outputs[target].excluded.some(item => item.id === 'files:evals'), `${target} の、除いた種類`)
  commit(root)
  assert.equal(categoriesOf(await validate(root)).includes('generated'), false)
})

test('V100-06(a) 項目を重ねた配布先だけが 200 行を超えても、Skill の長さの超過とはしない', async t => {
  const root = await source(t)
  editText(root, skillFile, text => { const lines = text.trimEnd().split('\n'); return [...lines, ...Array(200 - lines.length).fill('')].join('\n') + '\n' })
  assert.equal(readText(root, skillFile).split('\n').length, 201, '検体の確かめ: 200 行')
  assertPassed(await plan(root))
  editText(root, skillFile, text => text + '行。\n')
  assertRejected(await plan(root), 'SKILL_LINES')
})

// --- 区分 ----------------------------------------------------------------------------------------------------

test('V100-01(a) この設計だけの決まりの違反を、規格の違反と示さない。規格のファイルの誤りは、規格の違反と示す', async t => {
  const cases = [
    ['正本の allowed-tools', root => editText(root, skillFile, text => text.replace('---\n\n#', 'allowed-tools: Read\n---\n\n#')), false],
    ['役割定義の model', root => editText(root, `${core()}/agents/inspector.md`, text => text.replace('---\n\n#', 'model: sonnet\n---\n\n#')), false],
    ['mcp.json の JSON の誤り', root => write(root, `${core()}/mcp.json`, '{\n'), true],
    ['plugin.json の JSON の誤り', root => write(root, `${core()}/plugin.json`, '{\n'), true]
  ]
  for (const [title, change, standard] of cases) {
    const root = await source(t)
    change(root)
    const result = await plan(root)
    assert.equal(result.code, 1, title)
    assert.equal(categoriesOf(result).includes('standard'), standard, `${title}: ${categoriesOf(result).join('・')}`)
  }
})

// --- 置いてある配布物 ----------------------------------------------------------------------------------------

test('V100-01(a) 置いてある配布物でも、固定の場所の種類の違いを、規格の違反として示す', async t => {
  const root = await built(t)
  remove(root, `${output('codex')}/skills`)
  write(root, `${output('codex')}/skills`, 'x\n')
  const result = await validate(root)
  assertRejected(result, 'LOCATION_KIND', { where: output('codex') })
  assert.ok(categoriesOf(result).includes('standard'))
})

test('V100-02(a) 取り出すときの設定で全ての改行が変わったら、1 件ずつ並べずにまとめて示す', async t => {
  const root = await built(t)
  const files = git(root, 'ls-files', output('codex')).split('\n').filter(path => /\.(md|mjs|json)$/.test(path))
  for (const path of files) write(root, path, readText(root, path).replaceAll('\n', '\r\n'))
  const result = await validate(root)
  const found = result.errors.filter(item => item.where.startsWith(output('codex')))
  assert.deepEqual(found.map(item => item.code), ['TEXT_NEWLINE'], explain(result))
  assert.match(found[0].detail, new RegExp(`^${files.length} 件`))
})

test('V100-06(a) 配置だけの検査（layout.mjs）が、配布物の中のリンクと、使わない配布先のアダプターの余計なファイルを見逃さない', async t => {
  const root = await built(t)
  const layout = path => launch(process.execPath, [join(native, 'layout.mjs'), at(root, path)])
  assert.equal((await layout(output('codex'))).code, 0)
  assert.equal((await layout(adapter('copilot'))).code, 0)
  symlinkSync(at(root, `${core()}/skills`), at(root, `${output('codex')}/scripts/linked`), windows ? 'junction' : 'dir')
  assert.equal((await layout(output('codex'))).code, 1, 'リンク')
  list(root, data => { delete data.targets.copilot })
  write(root, `${adapter('copilot')}/extra.txt`, 'x\n')
  assert.equal((await layout(adapter('copilot'))).code, 1, '使わない配布先のアダプター')
})

test('V100-06(a) 同梱すると宣言した試験は、置いてある配布物を調べるときも、誤りに数えない', async t => {
  const root = await source(t)
  write(root, `${core()}/scripts/lib/doctor.test.mjs`, '// 自己診断\n')
  editJson(root, targetsFile(), data => { data.bundle = { tests: ['scripts/lib/doctor.test.mjs'] } })
  assertPassed(await cli(root, ['build', '--name', 'example', '--apply']))
  const place = output('codex'), layout = async () => (await launch(process.execPath, [join(native, 'layout.mjs'), at(root, place)])).code
  assert.equal(await layout(), 0, 'そのままの配布物')
  // 1 か所だけ手で変えると、置いてあるもの全体を調べ直す。見せるのは、変えた所だけでよい。
  write(root, `${place}/README.md`, readText(root, `${place}/README.md`) + '手直し\n')
  const result = await validate(root)
  assert.deepEqual(result.errors.filter(item => item.where.startsWith(place)).map(item => [item.code, item.where]), [['OUTPUT_CHANGED', `${place}/README.md`]], explain(result))
  // 宣言していない試験は、今までどおり誤り。
  write(root, `${place}/scripts/lib/other.test.mjs`, '// 試験\n')
  assert.equal(await layout(), 1, '宣言していない試験')
  assertRejected(await validate(root), 'LAYOUT_FORBIDDEN', { where: `${place}/scripts/lib/other.test.mjs` })
})

// --- Git が無視するファイル ----------------------------------------------------------------------------------

test('V100-06(a) Git が無視するファイルは、配布物に入れずに知らせる。きれいに取り出した先と同じ結果になる', async t => {
  const root = await source(t)
  write(root, '.gitignore', '/.agent/.local/\n*.log\nnode_modules/\n')
  commit(root, '除外の設定')
  write(root, `${core()}/scripts/debug.log`, '手元の記録\n')
  write(root, `${core()}/scripts/node_modules/x/index.js`, 'x\n')
  write(root, `${adapter('codex')}/note.log`, '手元の記録\n')
  const result = await cli(root, ['build', '--name', 'example', '--apply', '--verbose'])
  assertPassed(result)
  assert.ok(noted(result, 'SOURCE_IGNORED'), '知らせる')
  const clean = temporary(t)
  git(root, 'clone', '-q', '--no-hardlinks', root, clean)
  const again = await cli(clean, ['build', '--name', 'example', '--apply'])
  assertPassed(again)
  assert.deepEqual(result.data.outputs, again.data.outputs, '要約値と件数')
  for (const target of allTargets) assert.ok(!has(root, `${output(target)}/scripts/debug.log`))
})

// --- 比較の基準 ----------------------------------------------------------------------------------------------

test('V100-10(a) 内容の一部だけを取得した複製では、比べられないことを、未検査として示す', async t => {
  const root = await built(t)
  const base = git(root, 'rev-parse', 'HEAD')
  assertPassed(await cli(root, ['record', '--name', 'example', '--type', 'release', '--apply']))
  commit(root, '台帳に足す')
  git(root, 'config', 'uploadpack.allowFilter', 'true')
  const partial = temporary(t)
  const env = { ...process.env, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null' }
  execFileSync('git', ['clone', '-q', '--filter=blob:none', '--branch', 'work', pathToFileURL(root).href, partial], { windowsHide: true, stdio: 'pipe', env })
  // 基準の台帳は、取り出した内容に無いので、取得していない。
  assert.throws(() => execFileSync('git', ['-C', partial, 'cat-file', 'blob', `${base}:docs/releases/example.json`], { windowsHide: true, stdio: 'pipe', env: { ...env, GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1' } }), '検体の確かめ: 基準の内容が無い')
  const result = await cli(partial, ['validate', '--name', 'example', '--base', base])
  assert.equal(result.code, 2, explain(result))
  assert.ok(result.items.some(item => item.code === 'LEDGER_UNCHECKED'), explain(result))
  // 全部を取得していれば、同じ内容が合格になる。
  assertPassed(await cli(root, ['validate', '--name', 'example', '--base', base]))
})

// --- frontmatter の読み方 ------------------------------------------------------------------------------------

test('V100-03(a) 作る側の frontmatter の読み方が、YAML として読む側と違う値にならない', () => {
  const bodies = [['  一', '  二'], ['  一', '', '  二'], ['  一', '    深い', '  二'], ['', '  一'], ['  一', '', ''], ['    一', '    二'], ['  一', ' 浅い'], ['  - 並び', '  - 二'], ['  # 注釈でない', '  一'], ['']]
  const blocks = ['|', '>'].flatMap(style => ['', '-', '+'].flatMap(chomp => bodies.map(lines => [`description: ${style}${chomp}`, ...lines].join('\n'))))
  const scalars = ['a: b', 'a #b', 'a # b', '"a: b"', "'a''b'", '"a\\nb"', '"a\\x41"', '[a, b]', '{a: b}', '&a b', '*a', '!a b', '@a', '`a`', '- a', '? a', '1', '1.0', 'true', 'yes', 'null', '~', '2026-01-01', '0x1f', '', '# 注釈', '"閉じない', 'a:', 'a :b', '%a', '日本語、読点。', 'a, b', '[a: b]', '| a', '|2'].map(value => `description: ${value}`)
  let agreed = 0
  for (const text of [...blocks, ...scalars]) {
    const header = `name: probe\n${text}\nlicense: MIT`
    let ours, theirs
    try { ours = parseFrontmatter(`---\n${header}\n---\n\n本文。\n`) } catch { continue /* 読まない書き方として断るのは、よい */ }
    try { theirs = parseYaml(header + '\n') } catch (error) { assert.fail(`読む側が断る書き方を、受け付けた: ${JSON.stringify(text)}（${error.message}）`) }
    const other = typeof theirs.description !== 'string' && !Array.isArray(theirs.description)
    if (other) assert.ok(ours.others.includes('description'), `文字列でない値を、文字列とした: ${JSON.stringify(text)}`)
    else assert.deepEqual(ours.fields.description, theirs.description, JSON.stringify(text))
    assert.equal(ours.fields.license, 'MIT')
    agreed++
  }
  assert.ok(agreed > 40, `比べた書き方が少ない: ${agreed}`)
})

// --- 実行属性 ------------------------------------------------------------------------------------------------

test('V100-10(a) 権限を持たない置き場（core.fileMode が false）では、実行属性を誤りにしない', { skip: windows && 'Windows のファイルには、実行の権限が無い' }, async t => {
  const root = await source(t)
  chmodSync(at(root, `${core()}/README.md`), 0o755)
  assertRejected(await plan(root), 'MODE_EXECUTABLE')
  git(root, 'config', 'core.fileMode', 'false')
  assertPassed(await plan(root))
})
