// meeting-minutes に同梱のスクリプト。期待値は、手順書（references/ の work.md と local-minutes.md、各スキルの資料と評価例）と、
// 旧構成の試験の期待から決める。命令は、できるだけ手順書から取り出して、書いてあるとおりに動かす。
// Python を使う試験は、環境変数 V100_PLUGIN_PYTHON に、python-docx の入った Python の絶対パスがあるときだけ動く。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { copyFileSync, cpSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { basename, delimiter, dirname, join, resolve } from 'node:path'
import { after, describe, test } from 'node:test'
import { linkDirectory } from '../support/links.mjs'
import { otherOwnerItems } from '../support/owner.mjs'
import { packaged, project } from '../support/packaged.mjs'
import { assertUnchanged, commit, filesUnder, git, initialize, launch, snapshot, temporary, windows, write } from '../support/repo.mjs'

const plugin = packaged('meeting-minutes')
const at = (...parts) => join(plugin, ...parts)
const slashed = path => path.replaceAll('\\', '/')
const python = process.env.V100_PLUGIN_PYTHON
const skip = python ? false : '環境変数 V100_PLUGIN_PYTHON（python-docx の入った Python の絶対パス）が無い'
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
const gitRoot = windows ? resolve(execFileSync('git', ['--exec-path'], { encoding: 'utf8' }).trim(), '../../..') : null
const bash = windows ? join(gitRoot, 'bin/bash.exe') : '/bin/bash'

// 利用者の設定に左右されないように、ホームを使い捨ての場所に向ける。
const home = temporary(null, 'v100-home-')
const isolated = { HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: undefined, PIP_CONFIG_FILE: windows ? 'NUL' : '/dev/null' }
const py = (script, args, { cwd = home, env } = {}) => launch(python, ['-I', '-B', script, ...args], { cwd, env: { ...isolated, ...env } })
const node = (script, args, { cwd = home, env } = {}) => launch(process.execPath, [script, ...args], { cwd, env: { ...isolated, ...env } })
const sha = data => createHash('sha256').update(data).digest('hex')
const work = at('scripts/_shared/work/work.mjs')

// 手順書のコードのうち、words を全て含む塊を 1 つ取り出す。
function commands(document, ...words) {
  const blocks = [...readFileSync(at(document), 'utf8').matchAll(/```(?:bash|sh)\n([\s\S]*?)```/g)].map(([, code]) => code.trimEnd())
  const found = blocks.filter(code => words.every(word => code.includes(word)))
  assert.equal(found.length, 1, `${document} に、${words.join('・')} の命令が 1 つだけ要る`)
  return found[0]
}
// 取り出した命令を、変数に値を入れて Bash で動かす。
function shell(code, variables, { cwd = home, env } = {}) {
  const lines = Object.entries(variables).map(([name, value]) => { assert.ok(!value.includes("'")); return `${name}='${slashed(value)}'` })
  return launch(bash, ['--noprofile', '--norc', '-c', ['set -eu', ...lines, code].join('\n')], { cwd, env: { ...isolated, ...env } })
}
async function succeeds(promise) {
  const result = await promise
  assert.equal(result.code, 0, `${result.stdout}\n${result.stderr}`)
  return result
}

// 作ったプラグインの印だけを置いた、中身の無い環境。準備のスクリプトは、これを残す。
function environment(workspace, owner = 'meeting-minutes', place = join(workspace, '.venv')) {
  mkdirSync(join(workspace, '.venv'), { recursive: true })
  writeFileSync(join(workspace, '.venv/pyvenv.cfg'), 'home = x\n')
  if (owner) writeFileSync(join(workspace, '.venv/.agent-venv-owner'), JSON.stringify([owner, place]))
}

after(() => assert.deepEqual(filesUnder(plugin).filter(path => /__pycache__|\.pyc$/.test(path)), [], '導入先にキャッシュを書いた'))

describe('meeting-minutes ローカルの議事録', { concurrency: 4, skip }, () => {
  const tool = at('scripts/minutes/local_minutes.py')
  const input = 'inputs/議題 一覧.vtt'
  const cue = 'WEBVTT\n\n00:00:00.000 --> 00:00:08.000\n<v 青木>次回までに資料を共有します。</v>\n'
  const prepare = ['prepare', '--input', input]
  const outputs = ['workspace/transcript.txt', 'workspace/metadata.json']
  const log = 'workspace/verification-log.md', result = 'workspace/review-result.json'
  const header = (minutes, transcript) => `# 突合検証ログ\n\n- transcriptSHA256 ${transcript}\n- minutesSHA256 ${sha(minutes)}\n`
  const evidence = '\n青木の発言で資料の共有と期限を確認。開催日は不明。\n'
  // 手順書に書いてある、独立査読が必要なことの記録。単独の行と、「決定・制約」の値。
  function recorded() {
    const guide = readFileSync(at('references/local-minutes.md'), 'utf8')
    const alone = /```markdown\n(- 独立査読.*)\n```/.exec(guide)?.[1], decision = /`--decision "([^"]+)"`/.exec(guide)?.[1]
    assert.ok(alone && decision, '手順書に、独立査読の記録の 2 つの形が要る')
    return { alone, decision }
  }

  function meeting(t, options) {
    const { root, task, folder } = project(t, options)
    const put = (path, data) => { mkdirSync(dirname(join(folder, path)), { recursive: true }); writeFileSync(join(folder, path), data) }
    const bytes = path => readFileSync(join(folder, path))
    const read = path => bytes(path).toString('utf8')
    put(input, cue)
    const call = (args, { place = root, id = task, cwd = dirname(root), env } = {}) => py(tool, [...args, '--root', place, '--task', id], { cwd, env })
    const passes = async (args, where) => JSON.parse((await succeeds(call(args, where))).stdout)
    // 止まるときは、結果を出さず、何も書かない。
    const refused = async (args, where) => {
      const before = snapshot(root)
      const { code, stdout, stderr } = await call(args, where)
      assert.deepEqual([code, stdout], [1, ''], JSON.stringify([args, where?.id]))
      assert.match(stderr, /Check Git workspace/)
      assertUnchanged(before, snapshot(root), JSON.stringify(args))
    }
    const never = async args => { await refused(args); await refused([...args, '--apply']) }
    // 作業 ID の手順で、進捗を更新する。
    const record = async (...more) => {
      const { stdout } = await succeeds(node(work, ['resume', '--root', root, '--task', task]))
      await succeeds(node(work, ['update', '--root', root, '--task', task, '--sha', JSON.parse(stdout).sha, '--status', '進行中', '--done', '確認した', '--next', '次の工程', '--owner', 'codex:test', ...more, '--apply']))
    }
    // 整形まで済ませ、構造化した議事録の検体を返す。
    const composed = async () => {
      await passes([...prepare, '--apply'])
      const transcript = JSON.parse(read('workspace/metadata.json')).transcriptSHA256
      const data = {
        version: '2.0', metadata: { title: '定例', date: '不明', transcriptSHA256: transcript, participants: [{ name: '青木', role: 'host' }] },
        agendas: [{ id: 1, title: '共有', discussions: ['青木が資料の共有を予定'] }],
        actionItems: [{ id: 1, assignee: '青木', deadline: '次回まで', content: '資料を共有する' }]
      }
      return { transcript, data }
    }
    // 突合まで済ませ、出力できる状態にする。
    const ready = async () => {
      const { transcript, data } = await composed()
      const minutes = JSON.stringify(data)
      put('workspace/minutes.json', minutes)
      put(log, header(minutes, transcript) + evidence)
      return { transcript, minutes }
    }
    // 独立査読が必要なことを、手順書のとおり、2 つの形で残す。
    const demand = async () => { const { alone, decision } = recorded(); put('progress.md', `${read('progress.md')}${alone}\n`); await record('--decision', decision) }
    return { root, task, folder, put, bytes, read, call, passes, refused, never, record, composed, ready, demand }
  }
  // 中身を細工できる、スクリプトと変換・出力の処理の写し。
  function copied(t) {
    const place = join(temporary(t, 'v100-minutes-'), 'copy')
    for (const path of ['scripts/minutes', 'skills']) cpSync(at(path), join(place, path), { recursive: true })
    return { copy: join(place, 'scripts/minutes/local_minutes.py'), converter: join(place, 'skills/transcript-converter/scripts/convert/convert_transcript.py') }
  }
  // リポジトリの設定に書く、動けば印を残すだけの命令。
  function trap(root, name) {
    const mark = join(dirname(root), `動いた ${name}`), script = join(root, '.git', `${name}.sh`)
    writeFileSync(script, `echo x >> '${slashed(mark)}'\nexit 1\n`)
    const armed = () => { try { git(root, 'ls-files') } catch { /* 見るのは印だけ */ } assert.ok(existsSync(mark), 'わなが働いていないので、試験になっていない'); rmSync(mark) }
    return { command: `sh '${slashed(script)}'`, armed, silent: () => assert.ok(!existsSync(mark), `リポジトリの設定が決める命令が動いた: ${name}`) }
  }

  test('プレビューは何も書かず、--apply で文字起こしと会議の情報を書く。既にあれば書き直さない', async t => {
    const { root, task, bytes, read, passes, refused } = meeting(t)
    const before = snapshot(root)
    assert.deepEqual(await passes(prepare), { preview: true, task, outputs, ignored: true })
    assertUnchanged(before, snapshot(root))
    assert.deepEqual(await passes([...prepare, '--apply']), { preview: false, task, outputs, ignored: true })
    assert.equal(read(outputs[0]), '[00:00:00 - 00:00:08] 青木: 次回までに資料を共有します。')
    const metadata = JSON.parse(read(outputs[1]))
    assert.deepEqual([metadata.duration, metadata.title, metadata.transcriptSHA256], [8, '議題 一覧', sha(bytes(outputs[0]))])
    assert.equal(read(input), cue)
    await refused([...prepare, '--apply'])
  })

  test('除外の設定に入っていないだけなら、止めずに ignored で知らせる。答えは作業 ID の手順と同じで、.gitignore は変えない', async t => {
    const { root, task, folder, passes } = meeting(t)
    const personal = temporary(t, 'v100-home-')
    mkdirSync(join(personal, '.config/git'), { recursive: true })
    writeFileSync(join(personal, '.config/git/ignore'), '.agent/\n')
    // 別の形の行や、利用者の全体の設定で除外していてもよい（中のファイルが、全てコミットの対象から外れる）。一部だけの除外と、
    // 後の行での取り消しは、除外ではない。
    const line = '/.agent/.local/\n'
    for (const [text, expected, env] of [
      [line, true], ['.agent/\n', true], ['/.agent/.local/*\n', true], ['', true, { HOME: personal, USERPROFILE: personal }],
      ['', false], ['/.agent/.local/work/probe\n', false], ['progress.md\n', false], [`${line}!${line}`, false],
      // この工程で使うファイルは全て除外されていても、ほかの資料はコミットに入る。
      ['*.md\n*.vtt\n*.txt\n*.json\n', false]
    ]) {
      writeFileSync(join(root, '.gitignore'), text)
      assert.equal((await passes(prepare, { env })).ignored, expected, JSON.stringify(text))
      const { stdout } = await succeeds(node(work, ['resume', '--root', root, '--task', task], { env }))
      assert.equal(JSON.parse(stdout).ignored, expected, `作業 ID の手順: ${JSON.stringify(text)}`)
      assert.equal(readFileSync(join(root, '.gitignore'), 'utf8'), text)
    }
    writeFileSync(join(root, '.gitignore'), '')
    assert.equal((await passes([...prepare, '--apply'])).ignored, false)
    assert.deepEqual(readdirSync(join(folder, 'workspace')).sort(), ['metadata.json', 'transcript.txt'])
  })

  test('除外を一部だけ取り消した設定では、その工程で使うファイルが 1 つでもコミットに入り得れば、ignored が false になる', async t => {
    const { root, task, put, bytes, folder, passes, ready } = meeting(t)
    await ready()
    const made = outputs.map(path => [path, bytes(path)]), seen = new Set()
    const direct = '/.agent/.local/work/*/*\n'
    for (const text of ['*.md\n', '/.agent/.local/*\n!/.agent/.local/work/\n', direct, ...['progress.md', 'inputs/', 'workspace/', 'minutes.md'].map(name => `${direct}!/.agent/.local/work/*/${name}\n`)]) {
      writeFileSync(join(root, '.gitignore'), text)
      // 期待値は、出力まで済んだ形で、git add が実際に入れるものから決める。
      put('minutes.md', '出力した後の形')
      const added = git(root, 'add', '-A', '-n').split('\n')
      rmSync(join(folder, 'minutes.md'))
      const expected = (...used) => !used.some(path => added.includes(`add '.agent/.local/work/${task}/${path}'`))
      const check = async (args, ...used) => { const { ignored } = await passes(args); assert.equal(ignored, expected('progress.md', ...outputs, ...used), `${args[0]} ${JSON.stringify(text)}`); seen.add(`${args[0]} ${ignored}`) }
      await check(['render'], 'workspace/minutes.json', log, 'minutes.md')
      for (const path of outputs) rmSync(join(folder, path))
      await check(prepare, input)
      for (const [path, data] of made) put(path, data)
    }
    assert.equal(seen.size, 4, '両方の工程で、両方の答えを見る')
  })

  test('作業領域に追跡済みのファイルがあれば、除外していても、整形も出力も止まる。綴りの違う名前と、短い名前も数える', async t => {
    const started = meeting(t), checked = meeting(t)
    await checked.ready()
    for (const [{ root, task, passes, refused, never }, args] of [[started, prepare], [checked, ['render']]]) {
      const blob = git(root, 'hash-object', '-w', 'README.md')
      const track = (name, mode = '100644') => git(root, 'update-index', '--add', '--cacheinfo', `${mode},${blob},${name}`)
      for (const [name, mode] of [[`.agent/.local/work/${task}/progress.md`], ['.AGENT/.Local/x'], ['AGENT~1/LOCAL~1/x'], ['.agent', '120000']]) {
        track(name, mode)
        await refused([...args, '--apply'])
        git(root, 'update-index', '--force-remove', '--', name)
      }
      track('.agent/.local/x')
      await never(args)
      git(root, 'update-index', '--force-remove', '--', '.agent/.local/x')
      // 領域の外の、似た名前では止まらない。
      for (const name of ['.agent/project.md', '.agent/.localized/x', '.agents/.local/x', 'agenda~1']) track(name)
      assert.equal((await passes(args)).preview, true)
    }
  })

  test('Git が読めないときは、追跡済みのファイルが無いとはみなさず止まる', async t => {
    const { root, never } = meeting(t)
    writeFileSync(join(root, '.git/index'), '壊れた索引')
    await never(prepare)
  })

  test('リポジトリの設定に書かれた、変更を見張る命令を動かさない', async t => {
    const { root, passes } = meeting(t)
    const { command, armed, silent } = trap(root, 'monitor')
    git(root, 'config', 'core.fsmonitor', command)
    armed()
    assert.equal((await passes(prepare)).preview, true)
    silent()
  })

  // 索引でフォルダを 1 つにまとめていて（sparse index）、その木が足りないと、git は取得先へ取りに行く。取れなければ、誤りを書いて、
  // 一覧から落としたまま 0 で終わる。
  test('足りないものを、リポジトリの設定が決める取得先へ取りに行かず、追跡済みが無いともみなさない', async t => {
    const { root, put, read, never } = meeting(t)
    const progress = read('progress.md')
    write(root, 'src/a.txt', 'a\n')
    write(root, '.agent/.local/kept.txt', '第三者が入れたファイル\n')
    git(root, 'add', '-f', '--', '.agent/.local/kept.txt')
    commit(root)
    git(root, 'sparse-checkout', 'init', '--cone', '--sparse-index')
    git(root, 'sparse-checkout', 'set', 'src')
    assert.ok(git(root, 'ls-files', '--sparse').split('\n').includes('.agent/'), '.agent が 1 つにまとまっていないので、試験になっていない')
    // 範囲から外れたフォルダは、除外されたファイルごと消えるので、置き直す。
    put('progress.md', progress)
    put(input, cue)
    await never(prepare)
    const lost = git(root, 'rev-parse', 'HEAD:.agent')
    rmSync(join(root, '.git/objects', lost.slice(0, 2), lost.slice(2)), { force: true })
    const { command, armed, silent } = trap(root, 'fetch')
    for (const [key, value] of [['core.repositoryformatversion', '1'], ['extensions.partialClone', 'origin'], ['remote.origin.promisor', 'true'], ['remote.origin.url', 'ssh://example.invalid/x'], ['core.sshCommand', command]]) git(root, 'config', key, value)
    armed()
    await never(prepare)
    await never(['render'])
    silent()
  })

  test('範囲の外、違う綴りの作業 ID、リンクを通る入力では止まる', async t => {
    const { root, task, folder, put, refused, never } = meeting(t)
    const works = dirname(folder)
    // どの指定も、読める中身のある所を指している。
    put('../other.vtt', cue)
    put('inputs/資料.pdf', cue)
    linkSync(join(folder, input), join(folder, 'inputs/写し.vtt'))
    for (const bad of ['inputs/../progress.md', '../other.vtt', 'C:/outside', '/outside', 'inputs/sub\\file.vtt', 'inputs/aux.txt', 'inputs/資料.pdf', 'inputs/写し.vtt', 'inputs/無い.vtt']) await refused(['prepare', '--input', bad, '--apply'])
    rmSync(join(folder, 'inputs/写し.vtt'))
    for (const id of ['20261213_00_確認', '確認', '../outside']) { put(`../${id}/progress.md`, '本文\n'); put(`../${id}/${input}`, cue); await refused([...prepare, '--apply'], { id }) }
    put('../20261213_02_link/progress.md', '本文\n')
    linkDirectory(works, '20261213_02_link/inputs', join(folder, 'inputs'))
    await refused([...prepare, '--apply'], { id: '20261213_02_link' })
    linkDirectory(dirname(root), '別名', root)
    await refused([...prepare, '--apply'], { place: join(dirname(root), '別名') })
    // リポジトリの中の、ルートでない場所。
    const nested = join(root, 'packages/app')
    for (const [path, data] of [['progress.md', '本文\n'], [input, cue]]) { const file = join(nested, '.agent/.local/work', task, path); mkdirSync(dirname(file), { recursive: true }); writeFileSync(file, data) }
    await refused([...prepare, '--apply'], { place: nested })
    rmSync(join(folder, 'progress.md'))
    await never(prepare)
  })

  test('呼び出し元の Git の環境変数に従わない', async t => {
    const { passes } = meeting(t)
    const other = meeting(t, { ignored: false })
    const env = { GIT_DIR: join(other.root, '.git'), GIT_WORK_TREE: other.root, GIT_INDEX_FILE: join(other.root, 'alternate-index') }
    assert.equal((await passes(prepare, { env })).ignored, true)
  })

  test('環境変数で信頼を渡されていれば、所有者の違うリポジトリでも進む。ほかの設定は引き継がない', async t => {
    const { root, task } = meeting(t, { ignored: false })
    const { copy } = copied(t), listed = join(temporary(t, 'v100-minutes-'), '除外の一覧')
    writeFileSync(listed, '.agent/\n')
    // 所有者の違いは、git の試験用の変数で起こす。
    const text = readFileSync(tool, 'utf8'), tail = '    return env\n'
    assert.equal(text.split(tail).length, 2)
    writeFileSync(copy, text.replace(tail, `    return {**env, ${otherOwnerItems}}\n`))
    const ask = env => py(copy, [...prepare, '--root', root, '--task', task], { env })
    assert.equal((await ask({})).code, 1)
    const given = { GIT_CONFIG_COUNT: '2', GIT_CONFIG_KEY_0: 'core.excludesFile', GIT_CONFIG_VALUE_0: listed, GIT_CONFIG_KEY_1: 'safe.directory', GIT_CONFIG_VALUE_1: slashed(root) }
    assert.equal(JSON.parse((await succeeds(ask(given))).stdout).ignored, false)
  })

  test('開いたリポジトリに置かれた git を、PATH に「.」があっても動かさない', async t => {
    const { root, passes } = meeting(t)
    if (windows) copyFileSync(join(process.env.SystemRoot, 'System32/whoami.exe'), join(root, 'git.exe'))
    else writeFileSync(join(root, 'git'), '#!/bin/sh\nexit 3\n', { mode: 0o755 })
    // 起こす側が、作業ディレクトリを探させない指定を持っていない場合。
    for (const PATH of [process.env.PATH, ['.', process.env.PATH].join(delimiter)]) assert.equal((await passes(prepare, { place: '.', cwd: root, env: { PATH, NoDefaultCurrentDirectoryInExePath: undefined } })).ignored, true)
  })

  test('変換している間に、進捗か追跡の状態が変わったら、書かずに止まる', async t => {
    const { root, task, folder, put, read } = meeting(t)
    const { copy, converter } = copied(t)
    const original = readFileSync(converter, 'utf8'), progress = read('progress.md'), place = `.agent/.local/work/${task}/progress.md`
    const run = () => py(copy, [...prepare, '--root', root, '--task', task, '--apply'])
    // 変換の処理が動いたときに、ほかの担当の操作が割り込んだ形を作る。
    for (const change of [
      `with open(${JSON.stringify(slashed(join(folder, 'progress.md')))}, 'a', encoding='utf-8') as f:\n    f.write('- 次の作業　割り込み\\n')`,
      `import subprocess\nsubprocess.run(['git', '-C', ${JSON.stringify(slashed(root))}, 'add', '-f', '--', ${JSON.stringify(place)}], check=True)`
    ]) {
      writeFileSync(converter, `${original}\n${change}\n`)
      const { code, stdout, stderr } = await run()
      assert.deepEqual([code, stdout], [1, ''], change)
      assert.match(stderr, /Check Git workspace/)
      assert.ok(!existsSync(join(folder, 'workspace')), change)
      assert.ok(read('progress.md') !== progress || git(root, 'ls-files', '--', place), '割り込みが起きていないので、試験になっていない')
      put('progress.md', progress)
      git(root, 'update-index', '--force-remove', '--', place)
    }
    writeFileSync(converter, original)
    assert.equal(JSON.parse((await succeeds(run())).stdout).preview, false)
  })

  test('Git の外に既にある作業フォルダでは、Git の確かめを省き、ignored を null にする', async t => {
    const { folder } = meeting(t)
    const plain = join(temporary(t, 'v100-minutes-'), '資料 置き場')
    const task = '20261213_01_確認'
    for (const path of ['progress.md', input]) { const file = join(plain, '.agent/.local/work', task, path); mkdirSync(dirname(file), { recursive: true }); copyFileSync(join(folder, path), file) }
    const { stdout } = await succeeds(py(tool, [...prepare, '--root', plain, '--task', task, '--apply']))
    assert.deepEqual(JSON.parse(stdout), { preview: false, task, outputs, ignored: null })
  })

  test('Teams の時刻が前に戻っていれば、日付と発話順の確認を求めて止まる', async t => {
    const { folder, put, call } = meeting(t)
    put('inputs/reversed.txt', '青木 23:59\n会議開始\n岡田 0:01\n会議終了')
    const { code, stderr } = await call(['prepare', '--input', 'inputs/reversed.txt', '--apply'])
    assert.equal(code, 1)
    assert.match(stderr, /日付と発話順を確認/)
    assert.ok(!existsSync(join(folder, 'workspace')))
  })

  test('原文・議事録・突合ログの版がそろったときだけ出力し、既にある minutes.md を書き直さない', async t => {
    const { root, folder, put, read, passes, refused, never, composed } = meeting(t)
    await refused(['render', '--apply'])
    const { transcript, data } = await composed()
    await never(['render'])
    put('workspace/minutes.json', '{}')
    await never(['render'])
    // 突合した後に保存し直しても、BOM と CRLF を含むファイルの全体で照合する。
    const minutes = '\ufeff' + JSON.stringify(data, null, 2).replaceAll('\n', '\r\n')
    put('workspace/minutes.json', minutes)
    await refused(['render', '--apply'])
    const elsewhere = sha('別会議')
    const other = JSON.stringify({ ...data, metadata: { title: '別会議', transcriptSHA256: elsewhere } })
    const old = JSON.stringify({ ...data, metadata: { title: '定例' } })
    const unknown = JSON.stringify({ ...data, version: '3.0' })
    for (const [name, json, text] of [
      ['定義の版が違う議事録', unknown, header(unknown, transcript) + evidence],
      ['原文の値が無い議事録', old, header(old, transcript) + evidence],
      ['別の会議の議事録', other, header(minutes, transcript) + evidence],
      ['別の会議の議事録に合わせたログ', other, header(other, transcript) + evidence],
      ['別の原文のログ', minutes, header(minutes, elsewhere) + evidence],
      ['根拠の無いログ', minutes, header(minutes, transcript)],
      ['突合の後に直した議事録', minutes.replace('定例', '別会議'), header(minutes, transcript) + evidence]
    ]) await t.test(name, async () => { put('workspace/minutes.json', json); put(log, text); await never(['render']) })
    put('workspace/minutes.json', minutes)
    put(log, header(minutes, transcript) + evidence)
    const source = read('workspace/transcript.txt')
    for (const changed of ['変更済み', '\ufeff' + source, source + '\r\n']) { put('workspace/transcript.txt', changed); await refused(['render', '--apply']) }
    put('workspace/transcript.txt', source)
    const before = snapshot(root)
    assert.deepEqual((await passes(['render'])).outputs, ['minutes.md'])
    assertUnchanged(before, snapshot(root))
    assert.equal((await passes(['render', '--apply'])).preview, false)
    const text = read('minutes.md')
    for (const part of [/【会議議事録】定例/, /場所: 不明/, /担当: 青木\s+期限: 次回まで\s+内容: 資料を共有する/]) assert.match(text, part)
    rmSync(join(folder, 'minutes.md'))
    assertUnchanged(before, snapshot(root), '出力のほかを変えた')
    put('minutes.md', '既存の記録')
    await refused(['render', '--apply'])
  })

  test('独立査読を求めたら、同じ版で指摘の無い査読結果がそろうまで出力しない', async t => {
    const { folder, put, read, passes, refused, never, composed } = meeting(t)
    const { transcript, data } = await composed()
    const minutes = JSON.stringify(data)
    put('workspace/minutes.json', minutes)
    put(log, header(minutes, transcript) + evidence)
    const gate = ['render', '--require-review']
    const progress = read('progress.md')
    assert.equal((await passes(['render'])).preview, true)
    await never(gate)
    for (const line of ['- 独立査読　必須', '- 決定・制約　出力は Markdown。独立査読　必須']) { put('progress.md', `${progress}${line}\n`); await never(['render']) }
    put('progress.md', progress + '- 決定・制約　独立査読は不要\n')
    assert.equal((await passes(['render'])).preview, true)
    put('progress.md', progress)
    const inputHashes = { transcriptSHA256: transcript, minutesSHA256: sha(minutes) }
    const clean = { inputHashes, corrections: [], additions: [] }
    for (const [name, review] of Object.entries({
      空の結果: {}, 追加の欄が無い: { inputHashes, corrections: [] }, 追加が配列でない: { ...clean, additions: null },
      別の版の議事録: { ...clean, inputHashes: { ...inputHashes, minutesSHA256: sha('old') } },
      別の版の原文: { ...clean, inputHashes: { ...inputHashes, transcriptSHA256: sha('other') } },
      外部取得の応答の値がある: { ...clean, inputHashes: { ...inputHashes, responseSHA256: sha('external') } },
      訂正が残る: { ...clean, corrections: [{ problem: '要修正' }] }, 追加が残る: { ...clean, additions: [{ problem: '要追加' }] }
    })) await t.test(name, async () => { put(result, JSON.stringify(review)); await refused(gate); await refused(['render', '--apply']) })
    put(result, JSON.stringify(clean))
    put(log, `${header(minutes, transcript)}- responseSHA256 ${sha('external')}\n${evidence}`)
    await refused(gate)
    put(log, header(minutes, transcript) + evidence)
    assert.equal((await passes(gate)).preview, true)
    assert.ok(!existsSync(join(folder, 'minutes.md')))
  })

  // 前の版（2.0.27）のスクリプトは、写しの検体から起こす。
  test('独立査読の記録を手順書のとおりに残せば、前の版が続きを受け持っても、査読なしでは出力できない', async t => {
    const { root, task, put, read, passes, never, record, demand, ready } = meeting(t)
    const { transcript, minutes } = await ready()
    const former = () => py(join(import.meta.dirname, 'meeting-minutes/former/references/scripts/minutes/local_minutes.py'), ['render', '--root', root, '--task', task])
    const progress = read('progress.md')
    // 前の版は、「決定・制約」の行を読まない。単独の行も残すのは、このため。
    await record('--decision', recorded().decision)
    await succeeds(former())
    await never(['render'])
    put('progress.md', progress)
    await demand()
    assert.equal((await former()).code, 1)
    await never(['render'])
    put(result, JSON.stringify({ inputHashes: { transcriptSHA256: transcript, minutesSHA256: sha(minutes) }, corrections: [], additions: [] }))
    await succeeds(former())
    assert.equal((await passes(['render'])).preview, true)
  })

  test('独立査読つきの作業で、反対の理由と保留の経緯、年の無い期限が Markdown まで残る', async t => {
    const { put, read, passes, never, demand } = meeting(t, { task: '20271227_01_年末会議' })
    await demand()
    for (const line of ['- 独立査読　必須', '- 決定・制約　独立査読　必須']) assert.ok(read('progress.md').includes(`\n${line}\n`), line)
    put('inputs/年末会議.vtt', `WEBVTT

00:00:00.000 --> 00:00:05.000
<v 青木>即日配布を提案します。</v>

00:00:05.000 --> 00:00:12.000
<v 岡田>管理者の承認が必要なので反対です。保留にしませんか。</v>

00:00:12.000 --> 00:00:19.000
<v 青木>保留に同意します。1月5日までに確認します。</v>
`)
    await passes(['prepare', '--input', 'inputs/年末会議.vtt', '--apply'])
    assert.deepEqual(read('workspace/transcript.txt').split('\n'), [
      '[00:00:00 - 00:00:05] 青木: 即日配布を提案します。',
      '[00:00:05 - 00:00:12] 岡田: 管理者の承認が必要なので反対です。保留にしませんか。',
      '[00:00:12 - 00:00:19] 青木: 保留に同意します。1月5日までに確認します。'
    ])
    const transcript = JSON.parse(read('workspace/metadata.json')).transcriptSHA256
    const discussions = ['青木が即日配布を提案した。', '岡田が管理者の承認が必要と説明し、反対した。', '青木が保留に同意した。']
    const minutes = JSON.stringify({
      version: '2.0', metadata: { title: '年末会議', date: '2027-12-27', transcriptSHA256: transcript, participants: [{ name: '青木' }, { name: '岡田' }] },
      agendas: [{ id: 1, title: '配布', discussions, conclusions: ['配布は保留'] }],
      actionItems: [{ id: 1, assignee: '青木', deadline: '1月5日', content: '承認を確認する' }], nextMeeting: null
    })
    put('workspace/minutes.json', minutes)
    put(log, header(minutes, transcript) + '\n配布の経緯と確認期限を照合\n')
    await never(['render'])
    put(result, JSON.stringify({ inputHashes: { transcriptSHA256: transcript, minutesSHA256: sha(minutes) }, corrections: [], additions: [] }))
    await passes(['render', '--require-review', '--apply'])
    const text = read('minutes.md')
    assert.ok(text.includes(discussions.map(line => `- ${line}`).join('\n')))
    assert.ok(text.includes('### 結論・合意事項:\n- 配布は保留'))
    assert.ok(text.includes('担当: 青木\n   期限: 1月5日\n   内容: 承認を確認する'))
  })

  test('手順書の命令のまま、単独の変換の結果から続けて出力できる', async t => {
    const { root, task, folder, put, bytes, read, refused, record } = meeting(t)
    environment(join(folder, 'workspace'))
    put('inputs/会議.vtt', (cue + '\n00:00:08.000 --> 00:00:10.000\n<v 青木>以上です。</v>\n').replaceAll('\n', '\r\n'))
    const variables = { PLUGIN: plugin, SESSION_DIR: folder, PY: python, TOOL: tool, ROOT: root, ID: task }
    // 環境が既にあれば残し、整形のプレビューへ進む。
    const first = await succeeds(shell(commands('references/local-minutes.md', 'prepare'), variables))
    assert.match(first.stdout, /既にある環境を残した/)
    assert.deepEqual(JSON.parse(first.stdout.trim().split('\n').at(-1)), { preview: true, task, outputs, ignored: true })
    const convert = code => shell(code.replace('inputs/transcript_raw.txt', 'inputs/会議.vtt'), { ...variables, SKILL_DIR: at('skills/transcript-converter') })
    await succeeds(convert(commands('skills/transcript-converter/references/procedures.md', 'convert_transcript.py')))
    const transcript = bytes(outputs[0]), metadata = bytes(outputs[1])
    assert.ok(transcript.includes(10) && !transcript.includes(13), '改行は LF')
    assert.equal(JSON.parse(metadata).transcriptSHA256, sha(transcript))
    await refused(['prepare', '--input', 'inputs/会議.vtt', '--apply'])
    const minutes = JSON.stringify({ version: '2.0', metadata: { title: '定例', transcriptSHA256: sha(transcript) }, agendas: [{ id: 1, title: '共有' }], actionItems: [] })
    put('workspace/minutes.json', minutes)
    put(log, header(minutes, sha(transcript)) + evidence)
    const second = await succeeds(shell(commands('references/local-minutes.md', 'render') + ' --apply', variables))
    assert.deepEqual(JSON.parse(second.stdout), { preview: false, task, outputs: ['minutes.md'], ignored: true })
    assert.deepEqual([bytes(outputs[0]), bytes(outputs[1])], [transcript, metadata])
    // 出力したら、同じ作業の進捗に成果物を残せる。
    await record('--artifact', 'minutes.md')
    assert.ok(read('progress.md').includes('[成果](minutes.md)'))
    await refused(['render', '--apply'])
  })
})

describe('meeting-minutes 文字起こしの整形', { concurrency: 4, skip }, () => {
  const tool = at('skills/transcript-converter/scripts/convert/convert_transcript.py')
  function bench(t) {
    const place = temporary(t, 'v100-minutes-')
    const convert = (name, text, { out = 'workspace', more = [] } = {}) => {
      mkdirSync(join(place, 'inputs'), { recursive: true })
      writeFileSync(join(place, 'inputs', name), text)
      return py(tool, ['--input', join(place, 'inputs', name), '--output', join(place, out), ...more], { cwd: place })
    }
    const read = path => readFileSync(join(place, path), 'utf8')
    return { place, convert, read }
  }

  const tanaka = 'こんにちは、本日もよろしくお願いします。', suzuki = 'よろしくお願いいたします。', look = 'それでは、まず前回の振り返りから始めましょう。'
  const priced = [
    '[00:00:05 - 00:00:12] 田中太郎: 本日の議題は新サービスの価格設定です。',
    '[00:00:13 - 00:00:20] 鈴木花子: 月額プランと年額プランの2種類を検討しています。',
    '[00:00:21 - 00:00:35] 佐藤一郎: 月額1000円、年額10000円の案を提出します。',
    '[00:00:36 - 00:00:45] 田中太郎: 競合他社の価格帯と比較して妥当でしょうか。',
    '[00:00:46 - 00:01:00] 鈴木花子: 競合Aは月額1200円、競合Bは月額800円です。中間価格帯として1000円は妥当だと考えます。'
  ]
  for (const [label, name, text, lines, { source, system, duration, people }] of [
    ['VTT', 'meeting.vtt', `WEBVTT\n\n00:00:05.000 --> 00:00:10.000\n<v 田中太郎>${tanaka}</v>\n\n00:00:10.500 --> 00:00:15.000\n<v 鈴木花子>${suzuki}</v>`,
      [`[00:00:05 - 00:00:10] 田中太郎: ${tanaka}`, `[00:00:10 - 00:00:15] 鈴木花子: ${suzuki}`], { source: 'vtt', system: 'teams', duration: 10, people: ['田中太郎', '鈴木花子'] }],
    ['BOM の付いた VTT', 'bom.vtt', `\ufeffWEBVTT\n\n00:00:05.000 --> 00:00:10.000\n<v 田中太郎>${tanaka}</v>\n`,
      [`[00:00:05 - 00:00:10] 田中太郎: ${tanaka}`], { source: 'vtt', system: 'teams', duration: 5, people: ['田中太郎'] }],
    ['SRT', 'recording.srt', `1\n00:00:05,000 --> 00:00:10,000\n${tanaka}\n\n2\n00:00:10,500 --> 00:00:15,000\n${suzuki}`,
      [`[00:00:05 - 00:00:10] Unknown: ${tanaka}`, `[00:00:10 - 00:00:15] Unknown: ${suzuki}`], { source: 'srt', system: 'unknown', duration: 10, people: ['Unknown'] }],
    ['Teams の貼り付け', 'transcript_raw.txt', `田中太郎 15:00\n${tanaka}\n鈴木花子 15:00\n${suzuki}\n田中太郎 15:01\n${look}`,
      [`[15:00:00 - 15:00:00] 田中太郎: ${tanaka}`, `[15:00:00 - 15:00:00] 鈴木花子: ${suzuki}`, `[15:01:00 - 15:01:00] 田中太郎: ${look}`], { source: 'teams-paste', system: 'teams', duration: 60, people: ['田中太郎', '鈴木花子'] }],
    ['時刻で終わる Teams の発言', 'teams.txt', '青木 9:15\n次回は 10:00\n岡田 9:17\n締切は 17:30',
      ['[09:15:00 - 09:15:00] 青木: 次回は 10:00', '[09:17:00 - 09:17:00] 岡田: 締切は 17:30'], { source: 'teams-paste', system: 'teams', duration: 120, people: ['青木', '岡田'] }],
    ['1 発言だけの Teams の貼り付け', 'single.txt', '青木 9:15\n次回は 10:00', ['[09:15:00 - 09:15:00] 青木: 次回は 10:00'], { source: 'teams-paste', system: 'teams', duration: 0, people: ['青木'] }],
    ['形式の分からないテキスト', '通常.txt', `田中: ${tanaka}\n${suzuki}\n${look}`,
      [`[00:00:00 - 00:00:00] Unknown: 田中: ${tanaka}`, `[00:00:00 - 00:00:00] Unknown: ${suzuki}`, `[00:00:00 - 00:00:00] Unknown: ${look}`], { source: 'plain', system: 'unknown', duration: 0, people: ['Unknown'] }],
    ['ailead の形式のテキスト', 'transcript.txt', priced.join('\n'), priced, { source: 'ailead', system: 'unknown', duration: 55, people: ['佐藤一郎', '田中太郎', '鈴木花子'] }],
    // 時刻の行より後の数字は、連番ではなく発言。
    ['数字だけの発言がある VTT', '件数.vtt', 'WEBVTT\n\n1\n00:00:00.000 --> 00:00:01.000\n0123\n\n2\n00:00:01.000 --> 00:00:02.000\n合計\n2048\n件\n',
      ['[00:00:00 - 00:00:01] Unknown: 0123', '[00:00:01 - 00:00:02] Unknown: 合計 2048 件'], { source: 'vtt', system: 'teams', duration: 2, people: ['Unknown'] }],
    ['数字だけの発言がある SRT', '件数.srt', '1\n00:00:00,000 --> 00:00:01,000\n0123\n\n2\n00:00:01,000 --> 00:00:02,000\n合計\n2048\n件\n',
      ['[00:00:00 - 00:00:01] Unknown: 0123', '[00:00:01 - 00:00:02] Unknown: 合計 2048 件'], { source: 'srt', system: 'unknown', duration: 2, people: ['Unknown'] }]
  ]) {
    test(`${label}を、時刻・発話者・発言の行にそろえ、会議の情報を付ける`, async t => {
      const { place, convert, read } = bench(t)
      await succeeds(convert(name, text))
      assert.deepEqual(read('workspace/transcript.txt').split('\n'), lines)
      const metadata = JSON.parse(read('workspace/metadata.json'))
      assert.deepEqual({ source: metadata.source, system: metadata.system, duration: metadata.duration, people: metadata.participants.map(({ name }) => name).sort() }, { source, system, duration, people: [...people].sort() })
      // 会議名はファイル名から、日時は分からないまま。原本は変えない。
      assert.deepEqual([metadata.title, metadata.startDatetime], [name.replace(/\.\w+$/, ''), ''])
      assert.equal(metadata.transcriptSHA256, sha(readFileSync(join(place, 'workspace/transcript.txt'))))
      assert.equal(read(`inputs/${name}`), text)
      // 137 文字のうち、順に 40 文字・72 文字・25 文字。
      if (source === 'ailead') assert.deepEqual(Object.fromEntries(metadata.participants.map(({ name, talkRatio }) => [name, talkRatio])), { 田中太郎: 0.292, 鈴木花子: 0.5255, 佐藤一郎: 0.1825 })
    })
  }

  test('会議名を渡せば、ファイル名の代わりに使う', async t => {
    const { convert, read } = bench(t)
    await succeeds(convert('raw.txt', '発言', { more: ['--title', '方針会議'] }))
    assert.equal(JSON.parse(read('workspace/metadata.json')).title, '方針会議')
  })

  test('発言の無い入力と、時刻が前に戻る入力では、出力先を作らずに止まる', async t => {
    const { place, convert } = bench(t)
    for (const [name, text, reason] of [
      ['空.txt', ' \n\t', /empty transcript/], ['空.vtt', 'WEBVTT\n\n', /empty transcript/], ['空.srt', '1\n00:00:01,000 --> 00:00:02,000\n', /empty transcript/],
      ['逆転.txt', '青木 23:59\n会議開始\n岡田 0:01\n会議終了', /日付と発話順を確認/]
    ]) {
      const { code, stderr } = await convert(name, text)
      assert.equal(code, 1, name)
      assert.match(stderr, reason)
      assert.ok(!existsSync(join(place, 'workspace')), name)
    }
  })

  test('出力の片方でも既にあれば、どちらも書かない', async t => {
    const { place, convert } = bench(t)
    for (const name of ['metadata.json', 'transcript.txt']) {
      mkdirSync(join(place, name))
      writeFileSync(join(place, name, name), '既存')
      const { code, stderr } = await convert('raw.txt', '発言', { out: name })
      assert.equal(code, 1)
      assert.match(stderr, /Output already exists/)
      assert.deepEqual(filesUnder(join(place, name)), [name])
      assert.equal(readFileSync(join(place, name, name), 'utf8'), '既存')
    }
  })
})

describe('meeting-minutes Markdown と Word の出力', { concurrency: 4, skip }, () => {
  const markdown = at('skills/md-renderer/scripts/output/generate_md.py'), word = at('skills/docx-renderer/scripts/output/generate_docx.py')
  const template = at('skills/docx-renderer/assets/template/minutes-template.docx'), wrapper = slashed(at('scripts/output/run_docx_via_job.sh'))
  const minutes = {
    version: '2.0',
    metadata: {
      title: '定例報告', date: '2026-05-27', startTime: '09:00', endTime: '09:30', durationMinutes: 30, location: '会議室A',
      participants: [
        { name: '青木', organization: '七浜株式会社', role: 'host' }, { name: '池田', organization: '空野株式会社', role: 'participant' },
        { name: '録音Bot', organization: '録音', role: 'bot' }, { name: '小川', organization: '', role: 'participant' },
        { name: '岡田', organization: '夕庭株式会社', role: 'participant' }, { name: '石川', organization: '七浜株式会社', role: 'participant' }
      ]
    },
    agendas: [{ id: 1, title: '資料配布', background: '資料の配布時期を確認する。', conclusions: ['次回に配布する'] }],
    actionItems: [{ id: 1, label: '準備', content: '資料を準備する', assignee: '青木', deadline: '次回まで' }],
    nextMeeting: { date: '2026-06-03', plannedAgendas: ['進捗確認'] }
  }
  // 顧客が先、組織の分からない人、自社の順。「様」は顧客だけに付け、bot は載せない。
  const people = ['空野株式会社 / 池田 様', '夕庭株式会社 / 岡田 様', '小川', '七浜株式会社 / 青木', '七浜株式会社 / 石川']

  // 作業フォルダと同じ並びの置き場。
  function session(t, data = minutes) {
    const folder = join(temporary(t, 'v100-minutes-'), '議事録 出力')
    mkdirSync(join(folder, 'workspace'), { recursive: true })
    if (data) writeFileSync(join(folder, 'workspace/minutes.json'), JSON.stringify(data))
    return folder
  }
  const reader = `import sys
sys.stdout.reconfigure(encoding="utf-8")
import json
from docx import Document
doc = Document(sys.argv[1])
font = lambda name: [doc.styles[name].font.name, doc.styles[name].font.size.pt]
title = next(p for p in doc.paragraphs if p.style.name == "Title")
print(json.dumps({
    "paragraphs": [[p.style.name, p.text] for p in doc.paragraphs],
    "tables": [[t.style.name, [[c.text for c in r.cells] for r in t.rows]] for t in doc.tables],
    "fonts": {name: font(name) for name in ("Heading 1", "Heading 2", "Normal", "List Bullet")},
    "title": [title.runs[0].font.name, title.runs[0].font.size.pt],
}, ensure_ascii=False))
`
  async function opened(t, file) {
    const script = join(temporary(t, 'v100-reader-'), 'read.py')
    writeFileSync(script, reader)
    return JSON.parse((await succeeds(py(script, [file]))).stdout)
  }

  test('手順書の命令で、日時・場所・出席者・議題・アクション・次回予定をひな形の順に Markdown へ出す', async t => {
    const folder = session(t)
    for (const document of ['skills/md-renderer/SKILL.md', 'skills/md-renderer/references/procedures.md']) {
      rmSync(join(folder, 'minutes.md'), { force: true })
      await succeeds(shell(commands(document, 'generate_md.py'), { PY: python, SKILL_DIR: at('skills/md-renderer'), SESSION_DIR: folder }))
      const text = readFileSync(join(folder, 'minutes.md'), 'utf8').replaceAll('\r\n', '\n')
      assert.ok(text.startsWith('# 【会議議事録】定例報告\n\n日時: 2026-05-27  09:00 - 09:30（30分）\n\n場所: 会議室A\n\n出席者:\n'))
      assert.deepEqual(text.split('出席者:\n')[1].split('\n\n')[0].split('\n'), people.map(line => `- ${line}`))
      const order = ['## 1. 資料配布\n\n### 背景・目的:\n資料の配布時期を確認する。', '### 結論・合意事項:\n- 次回に配布する',
        '## アクションまとめ\n\n1. 準備\n   担当: 青木\n   期限: 次回まで\n   内容: 資料を準備する', '## 次回予定\n\n日時: 2026-06-03\n議題（予定）: 進捗確認'].map(part => text.indexOf(part))
      assert.ok(order[0] > 0 && order.every((position, index) => !index || position > order[index - 1]), JSON.stringify(order))
      assert.ok(!text.includes('録音Bot'))
    }
  })

  test('手順書の命令で、同じ内容を、同梱のひな形の書式で Word へ出す', async t => {
    for (const document of ['skills/docx-renderer/SKILL.md', 'skills/docx-renderer/references/procedures.md']) {
      const folder = session(t)
      const { stdout } = await succeeds(shell(commands(document, 'run_docx_via_job.sh'), { PLUGIN: plugin, PY: python, SKILL_DIR: at('skills/docx-renderer'), SESSION_DIR: folder }))
      assert.match(stdout, /Done\./)
      const { paragraphs, tables, fonts, title } = await opened(t, join(folder, 'minutes.docx'))
      assert.deepEqual(title, ['Meiryo', 18])
      assert.deepEqual(fonts, { 'Heading 1': ['Meiryo', 14], 'Heading 2': ['Meiryo', 12], Normal: ['Meiryo', 10.5], 'List Bullet': ['Meiryo', 10.5] })
      const position = (style, text) => { const found = paragraphs.findIndex(row => row[0] === style && row[1] === text); assert.ok(found >= 0, `${style}: ${text}`); return found }
      const order = [['Title', '定例報告'], ['Heading 1', '議事内容'], ['Heading 2', '1. 資料配布'], ['Normal', '資料の配布時期を確認する。'], ['List Bullet', '次回に配布する'], ['Heading 1', 'アクションまとめ'], ['Heading 1', '次回予定']].map(row => position(...row))
      assert.deepEqual(order, [...order].sort((a, b) => a - b))
      assert.deepEqual(tables.map(([style]) => style), ['Table Grid', 'Table Grid', 'Table Grid'])
      const [meta, actions, next] = tables.map(([, rows]) => rows)
      const facts = Object.fromEntries(meta)
      assert.deepEqual([facts.日時, facts.場所, facts.出席者.split('\n')], ['2026-05-27  09:00 - 09:30（30分）', '会議室A', people])
      assert.deepEqual(actions[1], ['1', '青木', '次回まで', '資料を準備する'])
      assert.deepEqual(Object.fromEntries(next), { 日時: '2026-06-03', '議題（予定）': '進捗確認' })
      assert.ok(!JSON.stringify([paragraphs, tables]).includes('録音Bot'))
    }
  })

  test('構造化した議事録が無いか壊れていれば、何も出さずに止まる', async t => {
    const folder = session(t, null)
    const input = join(folder, 'workspace/minutes.json')
    const tries = async reason => {
      for (const [script, name, args] of [[markdown, 'minutes.md', []], [word, 'minutes.docx', ['--template', template]]]) {
        const { code, stderr } = await py(script, ['--input', input, '--output', join(folder, name), ...args])
        assert.equal(code, 1)
        assert.match(stderr, reason)
        assert.ok(!existsSync(join(folder, name)))
      }
      const { code, stderr } = await launch(bash, ['--noprofile', '--norc', wrapper, '--python-exe', slashed(python), '--script-path', slashed(word), '--input-json', slashed(input), '--output-docx', slashed(join(folder, 'minutes.docx'))], { env: isolated })
      assert.equal(code, 1, '起動のスクリプトは、失敗をそのまま返す')
      assert.match(stderr, reason)
    }
    await tries(/Input file not found/)
    writeFileSync(input, '{')
    await tries(/Invalid JSON/)
  })

  test('不明な時刻・場所・次回予定を、推測で埋めずに出す。Markdown と Word で同じ', async t => {
    const script = join(temporary(t, 'v100-reader-'), 'edges.py')
    writeFileSync(script, `import sys
sys.stdout.reconfigure(encoding="utf-8")
import json, runpy
from docx import Document
md, word = (runpy.run_path(path) for path in sys.argv[1:3])
given = json.loads(sys.stdin.buffer.read().decode("utf-8"))
def spoken(doc):
    return "\\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
def both(meta, following):
    doc = Document()
    word["add_meta_table"](doc, meta)
    word["add_next_meeting"](doc, following)
    return [md["render"]({"metadata": meta, "nextMeeting": following}), spoken(doc)]
print(json.dumps({
    "texts": [[both({**given["meta"], **time}, following) for following in given["following"]] for time in given["times"]],
    "people": [[module["arrange_participants"](people) for module in (md, word)] for people in given["people"]],
    "empty": both({**given["meta"], "participants": [{"name": "録音Bot", "role": "bot"}]}, None),
}, ensure_ascii=False))
`)
    const times = [[{}, '2027-12-27'], [{ startTime: '不明', endTime: '13:09' }, '2027-12-27  不明 - 13:09'], [{ startTime: '10:01' }, '2027-12-27  10:01 - 不明'], [{ durationMinutes: '不明' }, '2027-12-27'], [{ durationMinutes: 0.32 }, '2027-12-27（0.32分）']]
    const following = [['', [], '未定'], ['不明', [], '未定'], ['未定', ['調整'], '調整'], ['月曜', [], '月曜']]
    const mixed = [
      { name: '木戸隆', organization: '七浜株式会社', role: 'host' }, { name: '森由香', organization: '七浜株式会社', role: 'participant' }, { name: '島田 良', organization: '空野株式会社', role: 'participant' },
      { name: '谷 直樹', organization: '夕庭株式会社', role: 'participant' }, { name: '小川', organization: '', role: 'participant' }, { name: '議事録Bot', organization: '録音', role: 'bot' }
    ]
    const people = [
      [[{ name: '青木', role: 'host', organization: '不明' }, { name: '岡田' }], ['青木', '岡田']],
      [mixed, ['空野株式会社 / 島田 良 様', '夕庭株式会社 / 谷 直樹 様', '小川', '七浜株式会社 / 木戸隆', '七浜株式会社 / 森由香']],
      // 主催者の指定が無ければ、全員を顧客として扱う（敬称を落とさない側）。
      [mixed.map(person => ({ ...person, role: person.role === 'bot' ? 'bot' : 'participant' })), ['七浜株式会社 / 木戸隆 様', '七浜株式会社 / 森由香 様', '空野株式会社 / 島田 良 様', '夕庭株式会社 / 谷 直樹 様', '小川']]
    ]
    const given = { meta: { date: '2027-12-27', title: '会議', participants: people[0][0] }, times: times.map(([time]) => time), following: following.map(([date, plannedAgendas]) => ({ date, plannedAgendas, preparations: [] })), people: people.map(([list]) => list) }
    const { stdout } = await succeeds(launch(python, ['-I', '-B', script, markdown, word], { cwd: home, env: isolated, input: JSON.stringify(given) }))
    const found = JSON.parse(stdout)
    for (const [i, [time, shown]] of times.entries()) for (const [j, [, , marker]] of following.entries()) for (const [k, text] of found.texts[i][j].entries()) {
      const name = `${k ? 'Word' : 'Markdown'} ${JSON.stringify(time)} ${marker}`
      assert.ok(text.includes(shown) && text.includes(marker), `${name}\n${text}`)
      assert.ok(!text.includes('オンライン会議'), name)
      // 時刻の表示は、期待の文字で終わる（続けて開始や終了の時刻を足さない）。
      if (!k) assert.equal(text.split('\n').find(line => line.startsWith('日時: ')), `日時: ${shown}`, name)
    }
    assert.ok(found.texts[0][0][0].includes('場所: 不明'))
    for (const [i, [, expected]] of people.entries()) assert.deepEqual(found.people[i], [expected, expected])
    assert.ok(found.empty[0].includes('- （参加者情報なし）') && found.empty[1].includes('（参加者情報なし）'))
  })

  test('手順書の命令で作り直したひな形でも、同じ書式で Word を出せる。同梱のひな形は変えない', async t => {
    const folder = session(t)
    const before = sha(readFileSync(template))
    await succeeds(shell(commands('skills/docx-renderer/references/procedures.md', 'create_template.py'), { PY: python, SKILL_DIR: at('skills/docx-renderer'), SESSION_DIR: folder }))
    await succeeds(py(word, ['--input', join(folder, 'workspace/minutes.json'), '--template', join(folder, 'workspace/minutes-template.docx'), '--output', join(folder, 'minutes.docx')]))
    const { fonts, title } = await opened(t, join(folder, 'minutes.docx'))
    assert.deepEqual([title, fonts['Heading 1'], fonts['Heading 2'], fonts.Normal], [['Meiryo', 18], ['Meiryo', 14], ['Meiryo', 12], ['Meiryo', 10.5]])
    assert.equal(sha(readFileSync(template)), before)
  })

  test('Word の起動は、引数が足りなければ 2、時間切れなら 124 で終わる', async t => {
    const folder = session(t)
    const start = (...args) => launch(bash, ['--noprofile', '--norc', wrapper, ...args], { env: isolated })
    assert.equal((await start('--python-exe', slashed(python))).code, 2)
    const slow = join(folder, 'slow.py')
    writeFileSync(slow, 'import time\ntime.sleep(30)\n')
    const { code, stderr } = await start('-PythonExe', slashed(python), '-ScriptPath', slashed(slow), '-InputJson', 'x', '-OutputDocx', 'y', '-TimeoutSec', '1')
    assert.equal(code, 124)
    assert.match(stderr, /Timed out after 1s/)
  })

  // Git の Unix の道具を PATH に足した端末では、System32 の timeout.exe（待つだけの別の命令）が先に見つかる。
  test('Windows の timeout.exe が先に見つかっても、Word を出せる', { skip: !windows && 'Windows だけの命令' }, async t => {
    const folder = session(t)
    const PATH = [join(process.env.SystemRoot, 'System32'), join(gitRoot, 'usr/bin')].join(delimiter)
    await succeeds(launch(join(gitRoot, 'usr/bin/bash.exe'), ['--noprofile', '--norc', wrapper, '--python-exe', slashed(python), '--script-path', slashed(word), '--input-json', slashed(join(folder, 'workspace/minutes.json')), '--output-docx', slashed(join(folder, 'minutes.docx'))], { env: { ...isolated, PATH } }))
    assert.ok(existsSync(join(folder, 'minutes.docx')))
  })
})

describe('meeting-minutes Python の環境', { concurrency: 4 }, () => {
  test('依存は、Word の出力に要るものだけを、版と SHA-256 で固定する', () => {
    const text = readFileSync(at('scripts/setup/requirements.txt'), 'utf8').replaceAll('\\\n', ' ')
    const rows = text.split('\n').filter(line => line.trim() && !/^\s*(#|--)/.test(line))
    assert.deepEqual(rows.map(row => /^([a-z-]+)==\d[\w.]*\s/.exec(row)?.[1]), ['lxml', 'python-docx', 'typing-extensions'])
    for (const row of rows) assert.match(row, /--hash=sha256:[0-9a-f]{64}/)
  })

  test('手順書の Python の起動には、導入先にキャッシュを書かない指定を付ける', () => {
    const lines = filesUnder(plugin).filter(path => path.endsWith('.md')).flatMap(path => readFileSync(at(path), 'utf8').split('\n').filter(line => line.startsWith('"$PY"')).map(line => [path, line]))
    assert.ok(lines.length, '手順書に、Python の起動が見つからない')
    for (const [path, line] of lines) assert.match(line, /^"\$PY" -B /, path)
  })

  // 名前は配布物の manifest から決まるので、manifest の置き場が違う 2 つで確かめる。
  for (const target of ['claude-code', 'codex']) test(`${target} 版は、取得を担当したプラグインの環境に触れず、議事録用の環境を別に持つ`, async t => {
    const { folder } = project(t)
    const workspace = join(folder, 'workspace'), own = join(workspace, 'meeting-minutes/workspace')
    const variables = { PLUGIN: packaged('meeting-minutes', target), SESSION_DIR: folder }
    const code = {
      setup: commands('skills/md-renderer/references/setup.md', 'setup_venv.sh'),
      teardown: `MD_WORK="$SESSION_DIR/workspace/meeting-minutes/workspace"\n${commands('skills/md-renderer/references/setup.md', 'teardown_venv.sh')}`,
      direct: name => `bash "$PLUGIN/scripts/_shared/venv/${name}_venv.sh" -WorkDir "$SESSION_DIR/workspace"`
    }
    const refused = async text => { const { code: status, stderr } = await shell(text, variables); assert.equal(status, 1, text); assert.match(stderr, /作った環境でない/) }
    environment(workspace, 'connector')
    for (const file of ['metadata.json', 'transcript.txt', 'summary.md', 'response.json']) writeFileSync(join(workspace, file), `取得した ${file}`)
    environment(own)
    const acquired = snapshot(folder, { except: ['workspace/meeting-minutes'] })
    const intact = () => assertUnchanged(acquired, snapshot(folder, { except: ['workspace/meeting-minutes'] }), '取得した担当の環境か、入力が変わった')
    for (const text of [code.direct('setup'), `${code.direct('setup')} --install-existing`, `${code.direct('teardown')} --apply`]) await refused(text)
    intact()
    assert.match((await succeeds(shell(code.setup, variables))).stdout, /既にある環境を残した/)
    assert.match((await succeeds(shell(code.teardown, variables))).stdout, /プレビュー/)
    assert.ok(existsSync(join(own, '.venv')))
    await succeeds(shell(`${code.teardown} --apply`, variables))
    assert.ok(!existsSync(join(own, '.venv')))
    intact()
    // 印の無い環境と、別の場所の印を写した環境も、自分のものとはみなさない。
    for (const [owner, place] of [[null], ['meeting-minutes', join(folder, 'elsewhere/.venv')]]) {
      rmSync(join(workspace, '.venv'), { recursive: true })
      environment(workspace, owner, place)
      await refused(code.direct('setup'))
      await refused(`${code.direct('teardown')} --apply`)
      assert.ok(existsSync(join(workspace, '.venv/pyvenv.cfg')))
    }
  })

  test('環境の作業先は、Word と Markdown の手順書で同じ。指定の無い場所や、違う名前の場所では止まる', async t => {
    for (const skill of ['md-renderer', 'docx-renderer']) assert.match(readFileSync(at('skills', skill, 'references/setup.md'), 'utf8'), /workspace\/meeting-minutes\/workspace/, skill)
    const { folder } = project(t)
    const setup = (path, ...more) => shell(`bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir '${slashed(path)}' ${more.join(' ')}`, { PLUGIN: plugin })
    assert.equal((await setup(join(folder, 'workspace/wrong/workspace'))).code, 1)
    // Git の中では、作業 ID の無いフォルダを使わせない。
    const inside = await setup(join(folder, 'workspace'), '--outside-git')
    assert.equal(inside.code, 1)
    assert.match(inside.stderr, /Git の管理下/)
    assert.ok(!existsSync(join(folder, 'workspace')))
  })

  test('ローカルの Markdown の環境は、手順書の命令のまま、取得先へ接続せずに作れる。Word に進むときは、依存を足す指定が要る', { skip, timeout: 180_000 }, async t => {
    const { root, task, folder } = project(t)
    mkdirSync(join(folder, 'inputs'))
    writeFileSync(join(folder, 'inputs/会議.vtt'), 'WEBVTT\n\n00:00:00.000 --> 00:00:08.000\n<v 青木>資料を共有します。</v>\n')
    const made = join(folder, 'workspace/.venv', windows ? 'Scripts/python.exe' : 'bin/python')
    const variables = { PLUGIN: plugin, SESSION_DIR: folder, PY: made, TOOL: at('scripts/minutes/local_minutes.py'), ROOT: root, ID: task, WORD_WORK: join(folder, 'workspace') }
    // 依存を入れようとすれば、必ず失敗する。環境を作る Python は、この試験の Python にする。
    const env = { PIP_NO_INDEX: '1', PATH: [dirname(python), process.env.PATH].join(delimiter) }
    const { stdout } = await succeeds(shell(commands('references/local-minutes.md', 'prepare'), variables, { env }))
    assert.match(stdout, /依存は入れていない/)
    assert.equal(JSON.parse(stdout.trim().split('\n').at(-1)).preview, true)
    // Word の準備は、残っている環境に手を付けない。依存を足す指定を付けたときだけ、入れようとする。
    const word = commands('skills/docx-renderer/references/setup.md', 'setup_venv.sh')
    assert.match((await succeeds(shell(word, variables, { env }))).stdout, /既にある環境を残した/)
    assert.equal((await shell(`${word} --install-existing`, variables, { env })).code, 1)
    assert.ok(existsSync(made))
    await succeeds(shell(`${commands('skills/docx-renderer/references/setup.md', 'teardown_venv.sh')} --apply`, variables))
    assert.ok(!existsSync(join(folder, 'workspace/.venv')))
  })

  const guide = 'scripts/_shared/work/guide.md'
  const pointed = section => assert.ok(readFileSync(at('references/work.md'), 'utf8').includes(`](../${guide}#${section})`), `work.md が、共有の手順の「${section}」を指していない`)

  // 環境の準備は、リンクや短い名前（CI の Windows の一時フォルダなど）を通るパスでは止まる。
  test('一時フォルダを作る手順書の命令は、リンクを通る場所でも、環境の準備に使える実際のパスを返す', async t => {
    const real = temporary(t, 'v100-tmp-'), base = temporary(t, 'v100-minutes-')
    linkDirectory(base, '別名', real)
    const place = slashed(join(base, '別名'))
    const made = async code => (await succeeds(shell(`${code}\nprintf %s "$SESSION_DIR"`, {}, { env: { TMPDIR: place, TMP: place, TEMP: place } }))).stdout
    const setup = folder => shell('bash "$PLUGIN/scripts/_shared/venv/setup_venv.sh" -WorkDir "$SESSION_DIR/workspace" --no-packages --outside-git', { PLUGIN: plugin, SESSION_DIR: folder })
    const raw = await setup(await made('SESSION_DIR="$(mktemp -d)"'))
    assert.equal(raw.code, 1, '直さなくても使えるなら、この命令は要らない')
    assert.match(raw.stderr, /別の綴り/)
    pointed('一時フォルダを使うとき')
    const folder = await made(`SESSION_DIR="$(${commands(guide, 'mkdtempSync')})"`)
    assert.equal(dirname(folder), real)
    if (!windows) assert.equal(statSync(folder).mode & 0o077, 0, 'ほかの利用者が読める')
    environment(join(folder, 'workspace'))
    assert.match((await succeeds(setup(folder))).stdout, /既にある環境を残した/)
  })

  test('Node.js を使えなくても、リポジトリの中に手で作ったフォルダで、手順書の命令のまま、端末の Python だけで整形と Markdown の出力ができる。環境の準備は、何も作らない', { skip }, async t => {
    const root = join(temporary(t, 'v100-minutes-'), '対象 repo')
    mkdirSync(root)
    initialize(root)
    commit(root)
    const folder = join(root, '.agent/.local/work/no-id-by-hand')
    mkdirSync(join(folder, 'inputs'), { recursive: true })
    writeFileSync(join(folder, 'inputs/transcript_raw.txt'), '青木 9:15\n資料を共有します。\n岡田 9:17\n次回に確認します。\n')
    // bash はあり、node は無い PATH。Python は、依存を入れた環境でなく、その元になった端末のもの。
    const tools = windows ? join(gitRoot, 'bin') : temporary(t, 'v100-bin-')
    if (!windows) symlinkSync(bash, join(tools, 'bash'))
    const PY = execFileSync(python, ['-I', '-c', 'import sys; print(sys._base_executable)'], { encoding: 'utf8' }).trim()
    const run = (document, word, skill, more = '') => shell(commands(document, word) + more, { PLUGIN: plugin, SESSION_DIR: folder, PY, SKILL_DIR: at('skills', skill) }, { env: { PATH: tools } })
    const setup = await run('skills/transcript-converter/references/setup.md', 'setup_venv.sh', 'transcript-converter', ' --no-packages')
    assert.equal(setup.code, 127, setup.stderr)
    assert.match(setup.stderr, /node/)
    assert.deepEqual(readdirSync(folder), ['inputs'])
    await succeeds(run('skills/transcript-converter/references/procedures.md', 'convert_transcript.py', 'transcript-converter'))
    const { transcriptSHA256 } = JSON.parse(readFileSync(join(folder, 'workspace/metadata.json'), 'utf8'))
    assert.equal(transcriptSHA256, sha(readFileSync(join(folder, 'workspace/transcript.txt'))))
    writeFileSync(join(folder, 'workspace/minutes.json'), JSON.stringify({ version: '2.0', metadata: { title: '定例', transcriptSHA256 }, agendas: [{ id: 1, title: '資料', conclusions: ['次回に確認する'] }], actionItems: [] }))
    await succeeds(run('skills/md-renderer/references/procedures.md', 'generate_md.py', 'md-renderer'))
    assert.match(readFileSync(join(folder, 'minutes.md'), 'utf8'), /- 次回に確認する/)
  })

  // 作業先の決め方。リポジトリの中では、尋ねずに作るフォルダ。作れなければ、一時フォルダ。外では、指定されたフォルダ。
  const given = async t => ({ folder: join(temporary(t, 'v100-minutes-'), '会議 資料'), outside: ' --outside-git' })
  const inside = async (t, root) => {
    pointed('リポジトリの中のフォルダを使うとき')
    const { stdout } = await succeeds(shell(commands(guide, 'folder --root'), { WORK: work, ROOT: root }))
    return { folder: join(root, JSON.parse(stdout).folder), outside: '' }
  }
  const instead = async (t, root) => {
    const before = snapshot(root)
    const { code, stdout } = await shell(commands(guide, 'folder --root'), { WORK: work, ROOT: root })
    assert.deepEqual([code, JSON.parse(stdout).reason], [1, 'NOT_GIT_ROOT'])
    assertUnchanged(before, snapshot(root), 'フォルダを作れないのに、何かを作った')
    const place = slashed(temporary(t, 'v100-tmp-'))
    const made = await succeeds(shell(commands(guide, 'mkdtempSync'), {}, { env: { TMPDIR: place, TMP: place, TEMP: place } }))
    return { folder: made.stdout.trim(), outside: ' --outside-git' }
  }
  for (const [name, reason, prepare, choose] of [
    ['Git の外', 'NOT_GIT_ROOT', () => {}, given],
    ['コミットの無いリポジトリ', 'NO_COMMIT', initialize, inside],
    ['ブランチの上にいないリポジトリ', 'DETACHED_HEAD', root => { initialize(root); commit(root); git(root, 'checkout', '-q', '--detach') }, inside],
    ['.git の壊れたリポジトリ', 'NOT_GIT_ROOT', root => mkdirSync(join(root, '.git')), instead]
  ]) test(`${name}で作業 ID を採れなくても、決まったフォルダだけに書いて、手順書の命令のまま Markdown と Word まで作れる`, { skip }, async t => {
    const root = join(temporary(t, 'v100-minutes-'), '対象 repo')
    mkdirSync(root)
    prepare(root)
    const before = snapshot(root)
    const started = await node(work, ['start', '--root', root, '--topic', '定例', '--goal', '議事録を作る', '--owner', 'codex:test', '--apply'])
    assert.deepEqual([started.code, JSON.parse(started.stdout).reason], [1, reason])
    assertUnchanged(before, snapshot(root), '採番できないのに、何かを作った')
    const { folder, outside } = await choose(t, root)
    mkdirSync(join(folder, 'inputs'), { recursive: true })
    writeFileSync(join(folder, 'inputs/transcript_raw.txt'), '青木 9:15\n資料を共有します。\n岡田 9:17\n次回に確認します。\n')
    const variables = { PLUGIN: plugin, SESSION_DIR: folder, PY: python }
    const run = (document, word, skill, more = '') => shell(commands(document, word) + more, { ...variables, SKILL_DIR: at('skills', skill) })
    const setup = 'skills/transcript-converter/references/setup.md'
    // 作業先の場所に合わない指定では、準備が止まる。
    const wrong = await run(setup, 'setup_venv.sh', 'transcript-converter', ` --no-packages${outside ? '' : ' --outside-git'}`)
    assert.equal(wrong.code, 1)
    assert.match(wrong.stderr, outside ? /<作業 ID>\/workspace でない/ : /Git の管理下にある/)
    environment(join(folder, 'workspace'))
    assert.match((await succeeds(run(setup, 'setup_venv.sh', 'transcript-converter', ` --no-packages${outside}`))).stdout, /既にある環境を残した/)
    await succeeds(run('skills/transcript-converter/references/procedures.md', 'convert_transcript.py', 'transcript-converter'))
    const { transcriptSHA256 } = JSON.parse(readFileSync(join(folder, 'workspace/metadata.json'), 'utf8'))
    writeFileSync(join(folder, 'workspace/minutes.json'), JSON.stringify({ version: '2.0', metadata: { title: '定例', transcriptSHA256 }, agendas: [{ id: 1, title: '資料', conclusions: ['次回に確認する'] }], actionItems: [] }))
    await succeeds(run('skills/md-renderer/references/procedures.md', 'generate_md.py', 'md-renderer'))
    await succeeds(run('skills/docx-renderer/references/procedures.md', 'run_docx_via_job.sh', 'docx-renderer'))
    assert.match(readFileSync(join(folder, 'minutes.md'), 'utf8'), /【会議議事録】定例/)
    assert.equal(readFileSync(join(folder, 'minutes.docx')).subarray(0, 2).toString(), 'PK')
    // 外部から取得した会議で使う環境も、同じフォルダの中に持てる。
    environment(join(folder, 'workspace/meeting-minutes/workspace'))
    await succeeds(run('skills/md-renderer/references/setup.md', 'setup_venv.sh', 'md-renderer', outside))
    rmSync(join(folder, 'workspace/meeting-minutes'), { recursive: true })
    await succeeds(run(setup, 'teardown_venv.sh', 'transcript-converter', `${outside} --apply`))
    assert.deepEqual(filesUnder(dirname(folder)).sort(), ['inputs/transcript_raw.txt', 'minutes.docx', 'minutes.md', 'workspace/metadata.json', 'workspace/minutes.json', 'workspace/transcript.txt'].map(path => `${basename(folder)}/${path}`))
    assertUnchanged(before, snapshot(root, { except: outside ? [] : ['.agent'] }), '対象のプロジェクトの、ほかの所が変わった')
  })
})
