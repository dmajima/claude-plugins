// coding に同梱の規約の読み取り、作業フォルダの手順、配布先ごとの役割定義とコマンド。期待値は、旧構成の試験（tests/wave2/coding.mjs、
// tests/validation/conventions-read.mjs）と、手順の文面（project-conventions の SKILL.md、references/ の conventions-resolution.md・work.md）から決める。
import assert from 'node:assert/strict'
import { copyFileSync, cpSync, linkSync, mkdirSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { linkDirectory } from '../support/links.mjs'
import { splitSkill } from '../support/oracle.mjs'
import { otherOwnerProperties } from '../support/owner.mjs'
import { packaged } from '../support/packaged.mjs'
import { allTargets, assertUnchanged, at, commit, editText, git, has, initialize, launch, readText, remove, snapshot, temporary, windows, write } from '../support/repo.mjs'

const plugin = packaged('coding')

describe('coding 規約の読み取り', { concurrency: 4 }, () => {
  const reader = 'scripts/conventions/read.mjs'
  const languages = ['csharp', 'css', 'html', 'javascript', 'php', 'python', 'sql', 'typescript']
  const rules = '.agent/references/conventions'
  const [project, references] = ['.agent/project.md', '.agent/references/README.md']
  const index = { [project]: '[索引](references/README.md)\n', [references]: '[規約](conventions/README.md)\n' }

  // 空白と日本語を含むルート。Git のリポジトリにはしない。area は、その外側のディレクトリ。
  function place(t, files) {
    const area = temporary(t, 'v100-coding-'), root = join(area, '日本語 試験')
    mkdirSync(root)
    for (const [path, content] of Object.entries(files)) write(root, path, content)
    const run = (args, { from = plugin, cwd = area, env } = {}) => launch(process.execPath, [join(from, reader), ...args], { cwd, env: { HOME: area, USERPROFILE: area, ...env } })
    const passed = async (args, options) => {
      const { code, stdout, stderr } = await run(args, options)
      assert.deepEqual([code, stderr], [0, ''], JSON.stringify(args))
      return JSON.parse(stdout)
    }
    // 断るときは、理由だけを標準エラー出力に出す。
    const refused = async (reason, args, options) => {
      const { code, stdout, stderr } = await run(args, options)
      assert.deepEqual([code, stdout], [1, ''], JSON.stringify(args))
      assert.match(stderr, reason)
    }
    const ask = (language, ...more) => ['--root', root, '--language', language, ...more]
    return { area, root, passed, refused, ask }
  }
  const paths = ({ documents }) => documents.map(document => document.path)

  test('共通の索引は、どちらが欠けても止まる。そろっていれば、規約が無くても読める', async t => {
    const { root, passed, refused, ask } = place(t, { [project]: index[project] })
    await refused(/Missing document/, ask('csharp'))
    remove(root, project)
    write(root, references, index[references])
    await refused(/Missing document/, ask('csharp'))
    write(root, project, index[project])
    assert.deepEqual(paths(await passed(ask('csharp'))), [project, references])
  })

  test('8 言語のどれでも、索引・共通の規約・その言語の規約の順に返し、同梱の規約を添える。リンクはたどらず、何も書かない', async t => {
    const { area, root, passed, ask } = place(t, {
      ...index, [`${rules}/README.md`]: '[命名](命名.md) [外部](../../../../outside.md)\n', [`${rules}/common.md`]: '原則は4スペース\n',
      [`${rules}/csharp.md`]: 'private は m_ から始める\n', [`${rules}/命名.md`]: '動詞から始める\n', '.editorconfig': '[*.cs]\nindent_size = 2\n'
    })
    write(area, 'outside.md', 'OUTSIDE\n')
    const before = snapshot(area)
    assert.deepEqual(readdirSync(join(plugin, 'skills')).filter(name => name.startsWith('coding-')).sort(), languages.map(language => `coding-${language}`), '読み取れない言語のスキルがある')
    const common = [project, references, `${rules}/README.md`, `${rules}/common.md`]
    for (const language of languages) {
      const { documents, profile, ...rest } = await passed(ask(language))
      assert.deepEqual(rest, { language })
      assert.deepEqual(paths({ documents }), language === 'csharp' ? [...common, `${rules}/csharp.md`] : common)
      for (const { path, text } of documents) assert.equal(text, readText(root, path))
      const source = `skills/coding-${language}/references/conventions.md`
      assert.deepEqual(profile, { path: source, text: readText(plugin, source) })
    }
    assertUnchanged(before, snapshot(area))
  })

  test('どの配布物でも、その配布物に同梱の規約を読む', async t => {
    const { passed, ask } = place(t, index)
    for (const target of allTargets) {
      const from = packaged('coding', target)
      const { profile } = await passed(ask('sql'), { from })
      assert.equal(profile.text, readText(from, 'skills/coding-sql/references/conventions.md'), target)
    }
  })

  test('追加の規約は、規約のフォルダの直下を名前で指定した分だけを足す', async t => {
    const { area, passed, refused, ask } = place(t, { ...index, [`${rules}/csharp.md`]: 'private は m_ から始める\n', [`${rules}/命名.md`]: '動詞から始める\n', [`${rules}/sub/link.md`]: '下の階層\n' })
    write(area, 'outside.md', 'OUTSIDE\n')
    const { documents } = await passed(ask('csharp', '--document', '命名.md'))
    assert.deepEqual(documents.slice(2), [{ path: `${rules}/csharp.md`, text: 'private は m_ から始める\n' }, { path: `${rules}/命名.md`, text: '動詞から始める\n' }])
    for (const name of ['../outside.md', 'C:\\outside.md', '/outside.md', 'sub\\link.md', 'sub/link.md', 'nul.md']) await refused(/Expected a Markdown filename/, ask('csharp', '--document', name))
  })

  test('知らない言語と、文字化けした規約を断る', async t => {
    const { refused, ask } = place(t, { ...index, [`${rules}/invalid.md`]: Buffer.from([0xfe, 0xff]), [`${rules}/php.md`]: Buffer.from([0x8b, 0x4b, 0x96, 0xf1]) })
    for (const language of ['../outside', '../csharp', 'go']) await refused(/Specify --language/, ask(language))
    await refused(/utf-8/i, ask('csharp', '--document', 'invalid.md'))
    await refused(/utf-8/i, ask('php'))
  })

  test('大文字と小文字の違う名前の索引、空の規約、NUL を含む規約を断る', async t => {
    const { root, passed, refused, ask } = place(t, { '.agent/PROJECT.md': index[project], [references]: index[references] })
    // 区別しない場所では別名として、区別する場所では無いものとして断る。
    await refused(has(root, project) ? /Link or path alias/ : /Missing document/, ask('sql'))
    remove(root, '.agent/PROJECT.md')
    write(root, project, index[project])
    for (const text of ['', ' \n', '原則は\0 4スペース\n']) {
      write(root, `${rules}/common.md`, text)
      await refused(/Invalid document/, ask('sql'))
    }
    write(root, `${rules}/common.md`, '原則は4スペース\n')
    assert.equal((await passed(ask('sql'))).documents.length, 3)
  })

  test('リンクを通る規約と、リンクで示したルートを断る', async t => {
    const { area, root, refused, ask } = place(t, { ...index, [`${rules}/common.md`]: '原則は4スペース\n' })
    write(area, 'other/csharp.md', 'OUTSIDE\n')
    linkDirectory(at(root, rules), 'python.md', join(area, 'other'))
    await refused(/Link or path alias/, ask('python'))
    linkSync(join(area, 'other/csharp.md'), at(root, `${rules}/css.md`))
    await refused(/unlinked file/, ask('css'))
    linkDirectory(area, 'alias', root)
    await refused(/root link/, ['--root', join(area, 'alias'), '--language', 'sql'])
  })

  test('ルートを指定すれば、Git の外でも、git が無くても読める。作業フォルダは作らない', async t => {
    const { area, root, passed, refused, ask } = place(t, index)
    mkdirSync(join(area, 'empty'))
    const env = { PATH: join(area, 'empty') }
    assert.deepEqual(paths(await passed(ask('python'), { env })), [project, references])
    assert.deepEqual(readdirSync(join(root, '.agent')).sort(), ['project.md', 'references'])
    // 指定が無いときは、ほかの場所を探さずに止まる。
    await refused(/Specify --root/, ['--language', 'python'], { cwd: root })
    await refused(/Specify --root/, ['--language', 'python'], { cwd: root, env })
  })

  test('ルートの指定が無ければ、今の作業ツリーのルートを読む。環境変数が指す、別の作業ツリーは読まない', async t => {
    const { area, root, passed } = place(t, { ...index, [`${rules}/python.md`]: '対象の規約\n', 'src/深い 場所/main.py': 'print()\n' })
    const other = join(area, '別')
    for (const [path, text] of Object.entries({ ...index, [`${rules}/python.md`]: '別の規約\n' })) write(other, path, text)
    for (const repository of [root, other]) { initialize(repository); commit(repository) }
    const { documents } = await passed(['--language', 'python'], { cwd: join(root, 'src/深い 場所'), env: { GIT_DIR: join(other, '.git'), GIT_WORK_TREE: other } })
    assert.equal(documents.at(-1).text, '対象の規約\n')
  })

  // SQL の規約の読み取りに要る分だけの写し。
  const repositoryScript = 'scripts/_shared/work/repository.mjs'
  function partOf(from) {
    for (const path of ['scripts/conventions', 'scripts/_shared/work', 'skills/coding-sql/references']) cpSync(join(plugin, path), join(from, path), { recursive: true })
    return from
  }

  test('ルートの指定が無くても、環境変数で信頼を渡されていれば、所有者の違う作業ツリーを読める', async t => {
    const { area, root, passed, refused } = place(t, index)
    initialize(root)
    commit(root)
    // 所有者の違いは、git の試験用の変数で起こす。
    const from = partOf(join(area, '所有者の違う写し')), last = "GIT_TERMINAL_PROMPT: '0' })"
    editText(from, repositoryScript, text => text.replace(last, `GIT_TERMINAL_PROMPT: '0', ${otherOwnerProperties} })`))
    const options = { cwd: root, from }
    await refused(/dubious ownership/, ['--language', 'sql'], options)
    const env = { GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory', GIT_CONFIG_VALUE_0: root.replaceAll('\\', '/') }
    assert.deepEqual(paths(await passed(['--language', 'sql'], { ...options, env })), [project, references])
  })

  test('Windows で、案件に置かれた git.exe を動かさない', { skip: !windows && 'Windows だけの動作' }, async t => {
    const { area, root, passed, refused } = place(t, index)
    initialize(root)
    commit(root)
    // where.exe は、git としての問い合わせに、必ず失敗する。変数は、この試験を起こしたホストが付けていると、わなが働かない。
    copyFileSync(join(process.env.SystemRoot, 'System32/where.exe'), join(root, 'git.exe'))
    const options = { cwd: root, env: { NoDefaultCurrentDirectoryInExePath: undefined } }
    assert.deepEqual(paths(await passed(['--language', 'sql'], options)), [project, references])
    const from = partOf(join(area, '弱めた写し'))
    editText(from, reader, text => text.replace('{ cwd: dirname(fileURLToPath(import.meta.url)), ', '{ '))
    editText(from, repositoryScript, text => text.replace("process.env.NoDefaultCurrentDirectoryInExePath = '1'\n", ''))
    await refused(/Specify --root/, ['--language', 'sql'], { ...options, from })
  })
})

describe('coding 作業フォルダの手順', { concurrency: 4 }, () => {
  const work = join(plugin, 'scripts/_shared/work/work.mjs')
  const start = ['start', '--topic', '並べ替え', '--goal', '一覧を並べ替えられる']
  const apply = ['--owner', 'test:0001', '--apply']
  function repository(t, prepare = root => { initialize(root); write(root, '.gitignore', 'dist/\n'); commit(root) }) {
    const area = temporary(t, 'v100-coding-'), root = join(area, '対象 repo')
    mkdirSync(root)
    prepare(root)
    const call = async (...args) => JSON.parse((await launch(process.execPath, [work, ...args, '--root', root], { cwd: area, env: { HOME: area, USERPROFILE: area } })).stdout)
    return { root, call }
  }

  test('除外の設定に入っていなくても、断られた答えを渡せば続き、フェーズの成果物を進捗に残せる', async t => {
    const { root, call } = repository(t)
    const preview = await call(...start)
    assert.deepEqual([preview.ok, preview.ignored], [true, false])
    assert.ok(!has(root, '.agent'), '確かめる前に書いた')
    const { ok, task, folder, sha } = await call(...start, '--gitignore', 'skip', ...apply)
    assert.equal(ok, true)
    write(root, `${folder}/implementation-plan.md`, '# 実装計画\n')
    const update = ['--done', '計画を作った', '--decision', '今のブランチで進める', '--next', '影響範囲を調べる', '--artifact', 'implementation-plan.md']
    assert.equal((await call('update', '--task', task, '--sha', sha, '--status', '保留', ...update, ...apply)).ok, true)
    const { contents, status, artifacts, gitignoreAnswer } = await call('resume', '--task', task)
    assert.deepEqual([status, artifacts, gitignoreAnswer], ['保留', ['implementation-plan.md'], 'skip'])
    for (const text of ['一覧を並べ替えられる', '- 完了　計画を作った\n', '- 決定・制約　今のブランチで進める\n', '- 次の作業　影響範囲を調べる\n']) assert.ok(contents.includes(text), text)
    assert.equal(readText(root, '.gitignore'), 'dist/\n')
  })

  test('下の階層のプロジェクトでは、Git のルートを渡して採番する。下の階層に残った作業は再開できない', async t => {
    const { root, call } = repository(t), nested = 'packages/web', old = '20261213_01_前の作業'
    write(root, `${nested}/.agent/.local/work/${old}/progress.md`, `# 前の作業\n\n- 対象ブランチ／基準コミット　main / ${git(root, 'rev-parse', 'HEAD')}\n- 状態　進行中\n`)
    const before = snapshot(at(root, nested))
    const below = (await launch(process.execPath, [work, ...start, '--root', at(root, nested)])).stdout
    assert.deepEqual([JSON.parse(below).reason, JSON.parse(below).message.includes('ルートは')], ['NOT_GIT_ROOT', true])
    const { ok, folder } = await call(...start, ...apply)
    assert.equal(ok, true)
    assert.ok(has(root, `${folder}/progress.md`))
    assert.equal((await call('resume', '--task', old)).reason, 'TASK_NOT_FOUND')
    assertUnchanged(before, snapshot(at(root, nested)))
  })

  // 設計だけを済ませた作業の続きで、実装のブランチを切る（orchestrator-coding の workflow.md の Phase 1 の手順 1）。
  test('再開した後にブランチを切ると止まり、対象ブランチの 1 行を直せば、同じ作業を続けられる', async t => {
    const { root, call } = repository(t)
    const { task, folder } = await call(...start, ...apply)
    git(root, 'switch', '-q', '-c', 'feature/sort')
    assert.equal((await call('resume', '--task', task)).reason, 'BRANCH_MISMATCH')
    editText(root, `${folder}/progress.md`, text => text.replace(/^- 対象ブランチ／基準コミット　.*$/m, `- 対象ブランチ／基準コミット　feature/sort / ${git(root, 'rev-parse', 'HEAD')}`))
    const { ok, sha, branch } = await call('resume', '--task', task)
    assert.deepEqual([ok, branch], [true, 'feature/sort'])
    assert.equal((await call('update', '--task', task, '--sha', sha, '--status', '進行中', '--done', '設計を読み直した', '--next', '実装する', ...apply)).ok, true)
  })

  test('非対話では、答えを渡さずに続き、.gitignore を変えずに、未除外であることが分かる', async t => {
    const { root, call } = repository(t)
    const { ok, ignored, gitignoreAnswer } = await call(...start, ...apply)
    assert.deepEqual([ok, ignored, gitignoreAnswer], [true, false, null])
    assert.equal(readText(root, '.gitignore'), 'dist/\n')
  })

  async function refusedStart(t, reason, prepare) {
    const { root, call } = repository(t, prepare)
    const before = snapshot(root)
    const result = await call(...start, ...apply)
    assert.deepEqual([result.ok, result.reason], [false, reason])
    assertUnchanged(before, snapshot(root))
    return root
  }

  test('追跡済みのファイルがある作業領域では、理由を返して、何も作らずに止まる', t => refusedStart(t, 'TRACKED_FILES', root => {
    initialize(root)
    write(root, '.agent/.local/work/note.md', '第三者\n')
    git(root, 'add', '-f', '.agent')
    commit(root)
  }))

  // 作業 ID を採れない場所では、手順は止まらず、記録をせずに続ける（references/work.md の 5 節）。次に要るのは、規約の読み取り。
  const places = {
    'Git の外': ['NOT_GIT_ROOT', () => {}],
    'コミットの無いリポジトリ': ['NO_COMMIT', root => initialize(root)],
    'ブランチの上にいないリポジトリ': ['DETACHED_HEAD', root => { initialize(root); commit(root); git(root, 'checkout', '-q', '--detach') }]
  }
  const index = ['.agent/project.md', '.agent/references/README.md']
  for (const [name, [reason, prepare]] of Object.entries(places)) test(`${name}では、採番だけが断られて何も作られず、規約の読み取りは動く`, async t => {
    const root = await refusedStart(t, reason, root => { for (const path of index) write(root, path, '索引\n'); prepare(root) })
    const { code, stdout } = await launch(process.execPath, [join(plugin, 'scripts/conventions/read.mjs'), '--root', root, '--language', 'python'], { cwd: root })
    assert.equal(code, 0)
    assert.deepEqual(JSON.parse(stdout).documents.map(document => document.path), index)
  })
})

test('coding の役割定義は、Claude Code 版だけが道具とモデルの指定を持ち、本文はどの配布先でも同じ', () => {
  const [reading, project] = ['Read, Grep, Glob', { memory_scope: 'project' }]
  const roles = {
    architect: { model: 'opus', tools: reading, ...project },
    'code-implementer': { model: 'sonnet', tools: `${reading}, Edit, Write, Bash`, ...project },
    'impl-reviewer': { model: 'sonnet', tools: reading, ...project },
    'test-engineer': { model: 'sonnet', tools: `${reading}, Bash`, ...project }
  }
  for (const target of allTargets) {
    const place = packaged('coding', target)
    assert.deepEqual(readdirSync(join(place, 'agents')).sort(), Object.keys(roles).map(name => `${name}.md`), target)
    for (const [name, granted] of Object.entries(roles)) {
      const { lines, body } = splitSkill(readText(place, `agents/${name}.md`))
      const { description, ...fields } = Object.fromEntries(lines.map(line => line.split(/: (.*)/)))
      assert.ok(description, name)
      assert.deepEqual(fields, target === 'claude-code' ? { name, ...granted } : { name }, `${target} の ${name}`)
      assert.equal(body, splitSkill(readText(plugin, `agents/${name}.md`)).body, `${target} の ${name}`)
    }
  }
})

// 雛形は全ての欄を埋める決まりなので、目印が食い違うと、設計だけの記録が、実装のブランチを確かめた記録に見える。
test('coding の設計だけの作業の目印は、雛形・設計の手順・実装の手順で同じ', () => {
  for (const path of ['references/template/implementation-plan.md', 'skills/orchestrator-design/references/workflow.md', 'skills/orchestrator-coding/references/workflow.md']) assert.ok(readText(plugin, path).includes('「未確認（設計だけ）」'), path)
})

test('coding のコマンドは、Claude Code 版だけにあり、実装と設計のスキルへ渡す', () => {
  for (const target of allTargets) assert.equal(has(packaged('coding', target), 'commands'), target === 'claude-code', target)
  assert.deepEqual(readdirSync(join(plugin, 'commands')).sort(), ['coding.md', 'design.md'])
  for (const name of ['coding', 'design']) assert.ok(readText(plugin, `commands/${name}.md`).includes(`\`coding:orchestrator-${name}\``), name)
})
