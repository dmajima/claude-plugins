// convert-doc に同梱のスクリプトと資料。期待値は、手順書（references/ と各スキルの資料・評価例）と、旧構成の試験の期待から決める。
// 除外の設定に入っていないときと、Git の外での扱いは、利用者の決定に合わせる。
// Python を使う試験は、環境変数 V100_PLUGIN_PYTHON に、scripts/setup/requirements.txt を入れた Python の絶対パスがあるときだけ動く。
// PDF と、ブラウザで開いて確かめる試験は、さらに V100_PLUGIN_CHROMIUM に、Chromium 系のブラウザの実行ファイルの絶対パスがあるときだけ動く。
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { basename, join, resolve } from 'node:path'
import { after, describe, test } from 'node:test'
import { Script } from 'node:vm'
import { linkDirectory } from '../support/links.mjs'
import { packaged, project } from '../support/packaged.mjs'
import { allTargets, assertUnchanged, at, commit, filesUnder, git, has, initialize, launch, readText, snapshot, temporary, windows, write } from '../support/repo.mjs'

const name = 'convert-doc'
const plugin = packaged(name)
const python = process.env.V100_PLUGIN_PYTHON
const skip = python ? false : '環境変数 V100_PLUGIN_PYTHON（scripts/setup/requirements.txt を入れた Python の絶対パス）が無い'
const browser = process.env.V100_PLUGIN_CHROMIUM
const skipBrowser = skip || (browser ? false : '環境変数 V100_PLUGIN_CHROMIUM（Chromium 系のブラウザの実行ファイルの絶対パス）が無い')
// 環境を新しく作れる Python。venv の部品を別に入れる OS もある。
const maker = windows ? 'python' : 'python3'
const skipMaking = spawnSync(maker, ['-I', '-c', 'import ensurepip, sys, venv; sys.exit(sys.version_info < (3, 11))']).status === 0 ? false : `${maker}（3.11 以上で、venv を作れるもの）が無い`
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
const gitRoot = windows ? resolve(execFileSync('git', ['--exec-path'], { encoding: 'utf8' }).trim(), '../../..') : null
const bash = windows ? join(gitRoot, 'bin/bash.exe') : '/bin/bash'
const slashed = path => path.replaceAll('\\', '/')
// 1 件ずつ飛ばす。まとまりごと飛ばすと、飛ばした件数が集計に出ない。
const testPython = (title, options, body) => typeof options === 'function' ? test(title, { skip }, options) : test(title, { ...options, skip: skip || options.skip }, body)

// 利用者の設定を読まないように、ホームと一時ファイルの置き場を使い捨ての場所に向ける。Windows のブラウザは、AppData が無いと起動しない。
const home = temporary(null, 'v100-home-')
const [local, roaming, scratch] = ['AppData/Local', 'AppData/Roaming', 'tmp'].map(path => join(home, path))
for (const path of [local, roaming, scratch]) mkdirSync(path, { recursive: true })
const isolated = {
  HOME: home, USERPROFILE: home, LOCALAPPDATA: local, APPDATA: roaming, XDG_CONFIG_HOME: undefined, TEMP: scratch, TMP: scratch, TMPDIR: scratch,
  PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: undefined, CONVERT_HTML_SCRIPT: undefined, CONVERT_PPTX_PYTHON: undefined, CONVERT_FROM_PPTX_PYTHON: undefined
}
const py = (script, args, { from = plugin, cwd = home, env, input } = {}) => launch(python, ['-B', join(from, 'scripts', script), ...args], { cwd, env: { ...isolated, ...env }, input })
const helper = (script, args, input) => launch(python, ['-I', '-B', join(import.meta.dirname, name, script), ...args], { cwd: home, env: isolated, input: JSON.stringify(input) })
const explain = ({ stdout, stderr }) => `${stdout}\n${stderr}`
async function ends(code, promise, reason) {
  const result = await promise
  assert.equal(result.code, code, explain(result))
  if (reason) assert.match(explain(result), reason)
  return result
}
// 配布物の Python の関数を順に呼ぶ。
async function call(...calls) { return JSON.parse((await ends(0, helper('probe.py', [join(plugin, 'scripts')], calls))).stdout) }

// 導入先を書き換えない。試験のどれかが __pycache__ などを残せば、ここで分かる。
const before = snapshot(plugin)
after(() => assertUnchanged(before, snapshot(plugin), '配布物の中に書いた'))

describe('convert-doc 手順書と配布物', () => {
  const documents = target => filesUnder(packaged(name, target)).filter(path => path.endsWith('.md')).map(path => [path, readText(packaged(name, target), path)])

  test('手順書の命令が指すスクリプトと一覧が、どの配布先にもある。Python は、導入先に書かない形で起動する', () => {
    for (const target of allTargets) {
      let found = 0
      for (const [path, text] of documents(target)) {
        for (const [, file] of text.matchAll(/\$PLUGIN\/([\w./-]*\w)/g)) { found++; assert.ok(has(packaged(name, target), file), `${target} の ${path}: ${file}`) }
        for (const [line] of text.matchAll(/\$PY"?\s(?:[^"\n]|\\\n)*"\$PLUGIN\/[^"]+"/g)) assert.match(line, / -B\s/, `${target} の ${path}`)
      }
      assert.ok(found > 20, `${target} の命令が少なすぎる: ${found}`)
    }
  })

  test('起動の書き方は、配布先ごとの補足と README にだけある。コマンドは Claude Code 版の 7 つ', () => {
    const own = { 'claude-code': '`/convert-doc:<スキル名>`', codex: '`$convert-doc:<スキル名>`', copilot: '`/<スキル名>`', portable: 'クライアントの方法に従う' }
    for (const target of allTargets) {
      const texts = Object.fromEntries(documents(target))
      assert.ok(texts['references/host.md'].includes(own[target]), target)
      const commands = Object.keys(texts).filter(path => path.startsWith('commands/'))
      assert.equal(commands.length, target === 'claude-code' ? 7 : 0, target)
      for (const path of commands) {
        const [, skill] = /Skill\(skill: "convert-doc:([\w-]+)"/.exec(texts[path])
        assert.ok(texts[`skills/${skill}/SKILL.md`], `${path} の ${skill}`)
        assert.ok(texts['references/host.md'].includes(`/convert-doc:${path.slice('commands/'.length, -3)}\``), path)
      }
      for (const [path, text] of Object.entries(texts)) if (!['references/host.md', 'README.md', ...commands].includes(path)) assert.doesNotMatch(text, /[/$]convert-doc:/, `${target} の ${path}`)
    }
  })

  test('追加デザインの置き場は、どの配布先でも、案件ごとの同じ場所。旧い置き場を探さない', () => {
    for (const target of allTargets) {
      const policy = readText(packaged(name, target), 'references/design-locations.md')
      assert.ok(policy.includes('.agent/.local/plugins/convert-doc/designs/'), target)
      assert.doesNotMatch(policy, /\.claude\/\.local\/|~\//, target)
      assert.match(policy, /旧ディレクトリの走査.*移行は行わない/, target)
    }
  })

  test('Python を使わない所と使う所の依存の一覧は、どれも版と SHA-256 を固定している', () => {
    const packages = file => [...readText(plugin, `scripts/setup/${file}`).matchAll(/^([A-Za-z][\w.-]*)==([\w.]+) \\\n((?: {4}--hash=sha256:[0-9a-f]{64}(?: \\)?\n)+)/gm)].map(([, id, version]) => `${id.toLowerCase()} ${version}`)
    const [all, html] = [packages('requirements.txt'), packages('requirements-html.txt')]
    for (const [file, list] of [['requirements.txt', all], ['requirements-html.txt', html]]) assert.equal(list.length, [...readText(plugin, `scripts/setup/${file}`).matchAll(/==/g)].length, file)
    assert.deepEqual(html.map(item => item.split(' ')[0]).sort(), ['markdown', 'pillow', 'pygments'])
    for (const item of html) assert.ok(all.includes(item), `2 つの一覧で版が違う: ${item}`)
    for (const id of ['playwright', 'python-pptx', 'lxml', 'requests']) assert.ok(all.some(item => item.startsWith(`${id} `)), id)
  })
})

describe('convert-doc 作業用の環境', { concurrency: 4 }, () => {
  const run = (script, args) => launch(bash, [slashed(join(plugin, 'scripts/_shared/venv', `${script}_venv.sh`)), ...args], { cwd: home, env: isolated })
  // 作った人の印を付けた、空の環境。
  function environment(workspace, owner) {
    const venv = join(workspace, '.venv')
    mkdirSync(venv, { recursive: true })
    writeFileSync(join(venv, 'pyvenv.cfg'), 'home = x\n')
    if (owner) writeFileSync(join(venv, '.agent-venv-owner'), JSON.stringify([owner, venv]))
    return venv
  }

  test('手順書のとおりに呼ぶと、自分の環境は残して使い、--apply のときだけ消す', async t => {
    const { folder } = project(t)
    const workspace = join(folder, 'workspace')
    const venv = environment(workspace, name)
    // 命令を手順書から取り出し、変数に値を入れて、そのまま動かす。
    const shell = (document, word) => {
      const found = [...readText(plugin, document).matchAll(/```bash\n([\s\S]*?)```/g)].map(([, text]) => text).filter(text => text.includes(word))
      assert.equal(found.length, 1, `${document} の ${word}`)
      return launch(bash, ['--noprofile', '--norc', '-c', `set -eu\nPLUGIN='${slashed(plugin)}'\nSESSION_DIR='${slashed(folder)}'\n${found[0]}`], { cwd: home, env: isolated })
    }
    for (const skill of ['doc-convert-html', 'doc-convert-pdf', 'doc-convert-pptx', 'doc-convert-from-pptx', 'doc-add-design-html', 'doc-add-design-pptx']) {
      await ends(0, shell(`skills/${skill}/references/setup.md`, 'setup_venv.sh'), /既にある環境を残した/)
    }
    await ends(0, shell('skills/doc-convert-pdf/references/setup.md', 'teardown_venv.sh'), /プレビュー/)
    assert.ok(existsSync(venv))
    await ends(0, run('teardown', ['-WorkDir', workspace, '--apply']), /消した:/)
    assert.ok(!existsSync(venv))
  })

  test('ほかの担当の環境は使わず、消さない。同じ作業の中の、自分の名前の場所なら使える', async t => {
    const { folder } = project(t)
    const workspace = join(folder, 'workspace')
    const venv = environment(workspace, 'connector')
    const kept = snapshot(folder)
    await ends(1, run('setup', ['-WorkDir', workspace]), /convert-doc\/workspace を指定する/)
    await ends(1, run('setup', ['-WorkDir', workspace, '--install-existing']), /作った環境でない/)
    await ends(1, run('teardown', ['-WorkDir', workspace, '--apply']), /作った環境でない/)
    assertUnchanged(kept, snapshot(folder))
    const own = join(workspace, name, 'workspace')
    environment(own, name)
    await ends(0, run('setup', ['-WorkDir', own]), /既にある環境を残した/)
    await ends(1, run('setup', ['-WorkDir', join(workspace, 'other/workspace')]), /でない/)
    await ends(0, run('teardown', ['-WorkDir', own, '--apply']), /消した:/)
    assert.ok(existsSync(join(venv, 'pyvenv.cfg')))
  })

  test('Git の外では、指定されたフォルダの下に、--outside-git を付けて用意する', async t => {
    const folder = join(temporary(t), '資料 置き場')
    mkdirSync(folder)
    environment(join(folder, 'workspace'), name)
    await ends(1, run('setup', ['-WorkDir', join(folder, 'workspace')]))
    await ends(0, run('setup', ['-WorkDir', join(folder, 'workspace'), '-MinPythonVersion', '3.11', '--outside-git']), /既にある環境を残した/)
    const { root } = project(t)
    await ends(1, run('setup', ['-WorkDir', join(root, 'workspace'), '--outside-git']), /Git の管理下/)
  })

  test('Git の外でも、ほかの担当の環境があれば、自分の名前の場所を使う', async t => {
    const folder = join(temporary(t), '資料 置き場')
    mkdirSync(folder)
    const venv = environment(join(folder, 'workspace'), 'connector')
    await ends(1, run('setup', ['-WorkDir', join(folder, 'workspace'), '--outside-git']), /convert-doc\/workspace を指定する/)
    const own = join(folder, 'workspace', name, 'workspace')
    await ends(0, run('teardown', ['-WorkDir', own, '--outside-git']), /環境は無い/)
    environment(own, name)
    await ends(0, run('setup', ['-WorkDir', own, '--outside-git']), /既にある環境を残した/)
    await ends(0, run('teardown', ['-WorkDir', own, '--apply', '--outside-git']), /消した:/)
    assert.ok(existsSync(join(venv, 'pyvenv.cfg')))
  })

  // 資料に、検査は標準ライブラリだけで動くと書いてある。ライブラリの入っていない、作ったばかりの環境で確かめる。
  test('HTML と PDF のデザインの検査は、依存を入れていない新しい環境で動く', { skip: skipMaking }, async t => {
    const { folder } = project(t)
    const workspace = join(folder, 'workspace')
    await ends(0, run('setup', ['-WorkDir', workspace, '-MinPythonVersion', '3.11', '--no-packages']), /依存は入れていない/)
    const made = join(workspace, '.venv', windows ? 'Scripts/python.exe' : 'bin/python')
    const check = (...args) => launch(made, ['-B', ...args], { cwd: folder, env: isolated })
    await ends(1, check('-c', 'import markdown'), /No module named 'markdown'/)
    for (const [script, design] of [['validate_css.py', 'css/template.css'], ['validate_css.py', 'css/warm-paper.css'], ['validate_html.py', 'html/template.html']]) {
      await ends(0, check(join(plugin, 'scripts/add-design-html', script), join(plugin, 'assets', design)), /PASS/)
    }
  })
})

describe('convert-doc HTML の変換', { concurrency: 4 }, () => {
  const script = 'convert-html/convert.py'
  const convert = (input, output, { args = ['--offline', '--no-clobber'], ...options } = {}) => py(script, [input, output, ...args], options)
  function place(t) {
    const { root, folder } = project(t)
    const input = join(root, '資料.md')
    writeFileSync(input, '# 検査\n')
    return { root, folder, input, output: join(folder, '資料.html') }
  }

  testPython('除外の設定に入っていないだけなら、1 回だけ知らせて続ける。.gitignore は変えない', async t => {
    const { root, folder, input } = place(t)
    // 子だけの除外と、打ち消しは、ディレクトリの除外に当たらない。
    const patterns = ['', '/.agent/.local/work/probe\n', '/.agent/.local/*\n', '/.agent/.local/\n!/.agent/.local/\n*.html\n']
    for (const [index, pattern] of patterns.entries()) {
      write(root, '.gitignore', pattern)
      const output = join(folder, `${index}.html`)
      const { stderr } = await ends(0, convert(input, output))
      assert.equal(stderr.match(/ignored: false/g)?.length, 1, JSON.stringify(pattern) + stderr)
      assert.match(readFileSync(output, 'utf8'), /<title>検査<\/title>/)
      assert.equal(readText(root, '.gitignore'), pattern)
    }
    write(root, '.gitignore', '/.agent/.local/\n')
    // 呼び出した側の Git の指定に、検査をそらさせない。
    const { stderr } = await ends(0, convert(input, join(folder, 'ignored.html'), { env: { GIT_INDEX_FILE: join(home, 'other-index'), GIT_DIR: join(home, 'other-git') } }))
    assert.equal(stderr, '')
  })

  testPython('利用者の設定で除外していれば、共有の部品と同じく、除外されているとみなす', async t => {
    const { root, folder, input } = place(t)
    write(root, '.gitignore', '')
    const own = join(temporary(t), 'home')
    write(own, 'ignore', '/.agent/.local/\n')
    write(own, '.gitconfig', `[core]\n\texcludesFile = "${slashed(join(own, 'ignore'))}"\n`)
    const env = { HOME: own, USERPROFILE: own }
    assert.equal((await ends(0, convert(input, join(folder, '資料.html'), { env }))).stderr, '')
    const shared = await launch(process.execPath, [join(plugin, 'scripts/_shared/venv/check-workspace.mjs'), join(folder, 'workspace')], { cwd: home, env: { ...isolated, ...env } })
    assert.deepEqual([shared.code, shared.stdout], [0, ''], explain(shared))
  })

  testPython('追跡済みのファイル・リンク・確かめられないリポジトリでは、書く前に 2 で止まる', async t => {
    const { root, folder, input, output } = place(t)
    const refused = async out => { await ends(2, convert(input, out), /Cannot verify \.agent\/\.local\//); assert.ok(!has(root, 'outside.html')) }
    linkDirectory(folder, 'alias', root)
    await refused(join(folder, 'alias/outside.html'))
    const hard = join(folder, 'hard.html')
    linkSync(input, hard)
    await refused(hard)
    assert.equal(readFileSync(input, 'utf8'), '# 検査\n')
    // ルートの直下でない作業領域。
    write(root, 'packages/app/.agent/.local/work/x/keep', '')
    await refused(join(root, 'packages/app/.agent/.local/work/x/a.html'))
    // 除外の設定に行があっても、追跡済みなら止まる。
    git(root, 'add', '-f', '--', `.agent/.local/work/${basename(folder)}/progress.md`)
    await refused(output)
    write(root, '.gitignore', '')
    await refused(output)
    assert.ok(!existsSync(output))
    const broken = join(temporary(t), '壊れた repo')
    write(broken, '.git', 'gitdir: 無い\n')
    write(broken, '.agent/.local/work/x/keep', '')
    await refused(join(broken, '.agent/.local/work/x/a.html'))
  })

  testPython('Git の外と、作業フォルダの外への出力では、Git について知らせない', async t => {
    const { root, input } = place(t)
    write(root, '.gitignore', '')
    const plain = join(temporary(t), '資料 置き場')
    write(plain, '.agent/.local/work/x/keep', '')
    for (const output of [join(plain, 'a.html'), join(plain, '.agent/.local/work/x/a.html'), join(root, 'a.html')]) {
      assert.equal((await ends(0, convert(input, output))).stderr, '', output)
      assert.ok(existsSync(output))
    }
  })

  testPython('開いたプロジェクトに置かれた git.exe を起動しない', { skip: windows ? false : 'Windows だけの探し方' }, async t => {
    const { root, input, output } = place(t)
    // どんな引数でも失敗するプログラム。起動すれば、検査が失敗して 2 で終わる。
    copyFileSync(join(process.env.SystemRoot, 'System32/hostname.exe'), join(root, 'git.exe'))
    const env = Object.fromEntries(Object.keys(process.env).filter(key => /^NoDefaultCurrentDirectoryInExePath$/i.test(key)).map(key => [key, undefined]))
    await ends(0, convert(input, output, { cwd: root, env }))
  })

  // 1 × 1 の PNG。
  const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='

  testPython('手順書の命令で、外部に頼らない 1 つの HTML ができる。配布先が違っても同じ内容になる', async t => {
    const { folder } = place(t)
    const source = '# 動作確認\n\n## 明細\n\n|項目|値|\n|---|---|\n|状態|完了|\n\n![印](印.png)\n'
    write(folder, 'inputs/仕様 サンプル.md', source)
    write(folder, 'inputs/印.png', Buffer.from(png, 'base64'))
    const input = join(folder, 'inputs/仕様 サンプル.md')
    const [command] = /^"\$PY" .*$/m.exec(readText(plugin, 'skills/doc-convert-html/references/procedures.md'))
    const make = (target, output) => launch(bash, ['--noprofile', '--norc', '-c', `set -eu\nPY='${slashed(python)}'\nPLUGIN='${slashed(packaged(name, target))}'\nMD='${slashed(input)}'\nOUT='${slashed(output)}'\n${command}`], { cwd: home, env: isolated })
    const output = join(folder, '仕様 サンプル.html')
    await ends(0, make('claude-code', output), /Generated:/)
    const html = readFileSync(output, 'utf8')
    for (const token of ['<title>動作確認</title>', '<aside id="toc-sidebar"', '明細', '<table>', '<td>完了</td>', '<style>', '<script>', `data:image/png;base64,${png}`]) assert.ok(html.includes(token), token)
    assert.doesNotMatch(html, /@import|(?:src=|href=|url\()\s*["']?(?:https?:|\/\/)|\{\{[A-Z_]+\}\}|\r/i)
    assert.equal(readFileSync(input, 'utf8'), source)
    await ends(2, make('claude-code', output), /Output already exists/)
    assert.equal(readFileSync(output, 'utf8'), html)
    for (const target of allTargets.filter(target => target !== 'claude-code')) {
      await ends(0, make(target, join(folder, `${target}.html`)))
      assert.equal(readFileSync(join(folder, `${target}.html`), 'utf8'), html, target)
    }
  })

  testPython('許可の無い図は、送らずに 2 で止まり、出力を作らない', async t => {
    const { folder } = place(t)
    write(folder, 'inputs/図.md', '```mermaid\ngraph TD\nA-->B\n```\n')
    await ends(2, convert(join(folder, 'inputs/図.md'), join(folder, '図.html')), /No diagram sent/)
    // 指定を省いても、送らない。
    await ends(2, convert(join(folder, 'inputs/図.md'), join(folder, '図.html'), { args: [] }), /No diagram sent/)
    assert.ok(!has(folder, '図.html'))
  })

  testPython('資料のフォルダの外の画像を埋め込まない', async t => {
    const { root, folder } = place(t)
    write(root, '秘密.png', Buffer.from(png, 'base64'))
    write(root, '入力/資料.md', '# 題\n\n![外](../秘密.png)\n')
    await ends(0, convert(join(root, '入力/資料.md'), join(folder, '外.html')))
    const html = readText(folder, '外.html')
    assert.ok(html.includes('src="../秘密.png"'))
    assert.ok(!html.includes(png))
  })

  testPython('題名はコードの中の行から取らず、コードの中身を書き換えない。デザインと JS の指定に従う', async t => {
    const folder = temporary(t)
    write(folder, 'sample.md', '```bash\n# コード内コメント\necho "~~not strikethrough~~"\n```\n\n# デモ資料\n\n## セクション1\n\n本文と ~~取り消し~~。\n\n- [x] 完了\n')
    const [input, out] = [join(folder, 'sample.md'), file => join(folder, file)]
    await ends(0, convert(input, out('default.html')))
    const html = readText(folder, 'default.html')
    assert.ok(html.includes('<title>デモ資料</title>'))
    assert.match(html.replace(/<[^>]+>/g, ''), /~~not strikethrough~~/)
    assert.ok(html.includes('<del>取り消し</del>'))
    await ends(0, convert(input, out('warm.html'), { args: ['--css-template', join(plugin, 'assets/css/warm-paper.css')] }))
    assert.ok(readText(folder, 'warm.html').includes('#FAF6EF') && !html.includes('#FAF6EF'))
    await ends(0, convert(input, out('nojs.html'), { args: ['--js-features='] }))
    assert.doesNotMatch(readText(folder, 'nojs.html'), /<script>|<aside id="toc-sidebar"/)
    await ends(0, convert(input, out('light.html'), { args: ['--js-features', 'lightbox.js'] }))
    assert.match(readText(folder, 'light.html'), /lb-overlay[\s\S]*<script>/)
    await ends(1, convert(join(folder, 'missing.md'), out('x.html')), /Input file not found/)
    await ends(1, convert(input, out('x.html'), { args: ['--css-template', join(folder, 'nope.css')] }), /CSS template is empty or not found/)
    assert.ok(!has(folder, 'x.html'))
  })
})

describe('convert-doc CSS と JavaScript の縮小', () => {
  const minify = (kind, sources) => call(...sources.map(source => ['convert-html/convert.py', `minify_${kind}`, [source]]))
  // [元, 期待]。期待を省いたものは、そのまま残るべきもの。
  const css = [
    ['/* 説明 */\n a , b {\n  color : red ;\n\tmargin:0 }\n\n', 'a , b{color : red;margin:0}'],
    ['a{width:calc( 100%  +  2px )}', 'a{width:calc( 100% + 2px )}'],
    ['a   :hover{}a:hover{}', 'a :hover{}a:hover{}'],
    ['@media screen and (max-width: 1024px) {\n  a { b: c }\n}', '@media screen and (max-width: 1024px){a{b: c}}'],
    ['a::before{content:"  /* x */  ; }  \\"  "}'],
    ["a::before{content:'一  \\\n  二'}"],
    ['a[title="a  b"]{}'],
    ['a{background:url( data:image/svg+xml;utf8,<svg>/*x*/  {}</svg> )}'],
    ['a{background:URL(//example.invalid/a  b.png)}'],
    ['a{background:url(  "a  b.png"  )}', 'a{background:url( "a  b.png" )}'],
    ['/*! MIT  License */a{}'],
    ['/* Copyright (c)  例 */a{}'],
    ['/* @license  X */a{}'],
    ['.\\31  a{}'],
    ['.\\31 {}'],
    ['a\\ \\{b{}'],
    ['a/* x */b{}', 'a/**/b{}'],
    ['a{margin:1px/**/2px}'],
    ['a /* x */ /* y */ b{}', 'a b{}'],
    ['a{--x:  ;--y: 1  2 /* 値の一部 */ ;}'],
    ['a { --z : {  b : c ;  } ; color : red }', 'a{--z : {  b : c ;  } ;color : red}'],
    ['@container style( --x: 1  2 )  { a  b { c : d } }', '@container style( --x: 1  2 ){a b{c : d}}'],
    ['.全\u3000角\u00a0{}'],
    ['a { content: "閉じない\n}'],
    ['a { } /* 閉じない  '],
    ['a { background: url(閉じない  '],
    ['a { background: \\75rl(  x  /* y */ ) }'],
    ['', '']
  ]
  const js = [
    ['  var a = 1;  \n\n\n\tfoo();\t\n', 'var a = 1;\nfoo();'],
    ["  var s = '  a  // b  ';  // 説明  \n", "var s = '  a  // b  ';  // 説明"],
    ['  x.split(/\\s+ /);\n  return\n  y\n', 'x.split(/\\s+ /);\nreturn\ny'],
    ['/*! MIT  License */\r\n  a()\r\n', '/*! MIT  License */\na()'],
    ['  const t = `\n    字下げ  \n\n`;\n'],
    ["  var s = '一 \\\n    二';\n"],
    ["  var s = '一 \\\r\n    二';\r\n"]
  ]

  testPython('CSS は、コメントと余分な空白だけを除く。文字列・url()・calc()・エスケープ・ライセンスのコメントは変えない', async () => {
    assert.deepEqual(await minify('css', css.map(([source]) => source)), css.map(([source, wanted = source]) => wanted))
  })

  testPython('JavaScript は、字下げ・行末の空白・空行だけを除く。改行を含み得る文字列があれば、何も変えない', async () => {
    assert.deepEqual(await minify('js', js.map(([source]) => source)), js.map(([source, wanted = source]) => wanted))
  })

  testPython('同梱のデザインと JS の機能は、縮めても読める。もう一度縮めても変わらない', async () => {
    const [designs, features] = [['assets/css/template.css', 'assets/css/warm-paper.css'], ['skills/doc-convert-html/assets/js/lightbox.js', 'skills/doc-convert-html/assets/js/toc-toggle.js']].map(files => files.map(file => readText(plugin, file)))
    for (const [kind, sources] of [['css', designs], ['js', features]]) {
      const small = await minify(kind, sources)
      small.forEach((text, i) => { assert.ok(text.length < sources[i].length); if (kind === 'js') new Script(text); else assert.doesNotMatch(text, /\/\*| {2}|\n/) })
      assert.deepEqual(await minify(kind, small), small)
    }
  })

  testPython('ブラウザが読み取る規則は、縮める前と後で同じ。目次と拡大表示の JS が動く', { skip: skipBrowser }, async t => {
    const [pygments] = await call(['convert-html/convert.py', 'get_pygments_css', []])
    const sources = [...['template', 'warm-paper'].map(file => readText(plugin, `assets/css/${file}.css`)), pygments, ...css.map(([source]) => source)]
    const small = await minify('css', sources)
    const folder = temporary(t)
    write(folder, '資料.md', '# 題\n\n## 章\n\n本文\n\n![印](印.png)\n')
    write(folder, '印.png', Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64'))
    await ends(0, py('convert-html/convert.py', [join(folder, '資料.md'), join(folder, '資料.html')]))
    const seen = JSON.parse((await ends(0, helper('browser.py', [browser], { css: [...sources, ...small], html: join(folder, '資料.html') }))).stdout)
    const rules = seen.rules.slice(0, sources.length)
    assert.ok(rules[0].length > 50 && rules[1].length > 50 && rules[2].length > 20, '規則を読めていない')
    assert.deepEqual(seen.rules.slice(sources.length), rules)
    assert.deepEqual(seen.toc, [false, true])
    assert.deepEqual(seen.lightbox, ['none', 'flex', 'none'])
    assert.deepEqual(seen.errors, [])
  })
})

describe('convert-doc PDF の変換', { concurrency: 4 }, () => {
  const script = 'convert-pdf/convert_pdf.py'
  function place(t, text = '# 共通資料\n\n## 引き継ぎ\n\n|列A|列B|\n|---|---|\n|1|2|\n') {
    const folder = temporary(t)
    write(folder, '日本語 仕様.md', text)
    return { folder, make: (output, ...more) => py(script, ['日本語 仕様.md', output, ...more], { cwd: folder }) }
  }

  testPython('HTML の変換は、明示されたファイルか、同梱のものだけを使う。ホストの変数には従わない', async t => {
    const folder = temporary(t)
    const other = 'other-host/scripts/convert-html/convert.py'
    write(folder, other, 'raise AssertionError("unexpected execution")\n')
    for (const [explicit, expected] of [['', join(plugin, 'scripts/convert-html/convert.py')], [folder, join(plugin, 'scripts/convert-html/convert.py')], [join(folder, '無い.py'), join(plugin, 'scripts/convert-html/convert.py')], [at(folder, other), at(folder, other)]]) {
      const env = { ...isolated, CLAUDE_PLUGIN_ROOT: join(folder, 'other-host'), CONVERT_HTML_SCRIPT: explicit }
      const result = await launch(python, ['-I', '-B', join(import.meta.dirname, name, 'probe.py'), join(plugin, 'scripts')], { cwd: folder, env, input: JSON.stringify([[script, 'locate_convert_html_script', []]]) })
      assert.equal(result.code, 0, explain(result))
      assert.equal(resolve(JSON.parse(result.stdout)[0]), expected, explicit)
    }
  })

  testPython('入力・余白・既存の出力の誤りと、許可の無い図は、ブラウザを起動する前に止まる', async t => {
    const { folder, make } = place(t)
    const nowhere = ['--chromium', join(folder, '無い.exe')]
    await ends(1, py(script, ['missing.md', 'x.pdf', ...nowhere], { cwd: folder }), /Input file not found/)
    await ends(1, make('x.pdf', '--margin', '10mm 20mm 30mm', ...nowhere), /--margin must be/)
    write(folder, 'old.pdf', '前の内容')
    await ends(2, make('old.pdf', ...nowhere), /already exists/)
    assert.equal(readText(folder, 'old.pdf'), '前の内容')
    write(folder, '日本語 仕様.md', '# 題\n\n```mermaid\ngraph TD\nA-->B\n```\n')
    const { stdout, stderr } = await ends(1, make('x.pdf', ...nowhere), /No diagram sent/)
    assert.doesNotMatch(stdout + stderr, /launching chromium/)
    assert.ok(!has(folder, 'x.pdf'))
  })

  testPython('Chromium が無ければ、入れ方を示して止まる。勝手に取得しない', async t => {
    const { folder } = place(t)
    const env = { PLAYWRIGHT_BROWSERS_PATH: join(folder, 'browsers') }
    await ends(1, py(script, ['日本語 仕様.md', 'x.pdf'], { cwd: folder, env }), /PDF rendering failed[\s\S]*playwright install/)
    assert.deepEqual(readdirSync(folder), ['日本語 仕様.md'])
  })

  testPython('端末のブラウザを指定して、用紙・向き・デザインを選んだ PDF ができる。上書きしない', { skip: skipBrowser }, async t => {
    const { folder, make } = place(t)
    const sizes = {}
    for (const [output, ...more] of [['a4.pdf'], ['yoko.pdf', '--landscape'], ['warm.pdf', '--css-template', join(plugin, 'assets/css/warm-paper.css'), '--no-background']]) {
      await ends(0, make(output, '--chromium', browser, ...more), /Generated:/)
      const data = readFileSync(join(folder, output))
      assert.equal(data.subarray(0, 5).toString(), '%PDF-')
      const [, width, height] = /\/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]/.exec(data.toString('latin1')) ?? []
      sizes[output] = [width, height].map(points => Math.round(points / 72 * 25.4))
    }
    // A4 は 210 × 297 mm。
    assert.deepEqual(sizes, { 'a4.pdf': [210, 297], 'yoko.pdf': [297, 210], 'warm.pdf': [210, 297] })
    const kept = readFileSync(join(folder, 'a4.pdf'))
    await ends(2, make('a4.pdf', '--chromium', browser), /already exists/)
    assert.deepEqual(readFileSync(join(folder, 'a4.pdf')), kept)
    assert.deepEqual(readdirSync(folder).sort(), ['a4.pdf', 'warm.pdf', 'yoko.pdf', '日本語 仕様.md'].sort(), '中間のファイルが残った')
  })
})

describe('convert-doc PowerPoint', { concurrency: 4 }, () => {
  const make = (args, options) => py('convert-pptx/convert_pptx.py', args, options)
  const read = (args, options) => py('convert-from-pptx/convert_from_pptx.py', args, options)
  const theme = join(plugin, 'assets/pptx-themes/dark-console.json')
  const sample = '# 共通資料\n\n概要文\n\n## 引き継ぎ\n\n動作確認と **強調**。\n\n| 列A | 列B |\n|---|---|\n| 1 | 2 |\n\n```python\nprint("hello")\n```\n'
  // 資料と、それを変換したスライドを 1 組だけ作り、試験ごとに写す。
  let made
  function slides(t) {
    made ??= (async () => {
      const folder = temporary(null, 'v100-slides-')
      write(folder, '日本語 仕様.md', sample)
      await ends(0, make(['日本語 仕様.md', 'out.pptx', '--theme', theme], { cwd: folder }), /Generated:/)
      return folder
    })()
    return made.then(from => {
      const folder = temporary(t)
      for (const file of ['日本語 仕様.md', 'out.pptx']) copyFileSync(join(from, file), join(folder, file))
      return folder
    })
  }

  testPython('Markdown からスライドを作り、Markdown に戻しても、本文と表が残る。検証に合格する', async t => {
    const folder = await slides(t)
    await ends(0, read(['out.pptx', 'back.md'], { cwd: folder }), /Wrote:/)
    const back = readText(folder, 'back.md')
    for (const text of ['共通資料', '引き継ぎ', '動作確認', '| 1 | 2 |', 'print("hello")']) assert.ok(back.includes(text), text)
    await ends(0, py('convert-from-pptx/verify_md.py', ['out.pptx', 'back.md', '--report', 'coverage_report.json', '--threshold', '0.85'], { cwd: folder }), /RESULT: PASSED/)
    assert.equal(JSON.parse(readText(folder, 'coverage_report.json')).passed, true)
  })

  testPython('テーマは、既定の値の書き出しからも作れる。知らない項目・色・入力の誤りは、出力を作らずに止まる', async t => {
    const folder = await slides(t)
    const run = (...args) => make(['日本語 仕様.md', ...args], { cwd: folder })
    write(folder, 'default.json', (await ends(0, make(['--dump-default-theme'], { cwd: folder }))).stdout)
    assert.equal(JSON.parse(readText(folder, 'default.json')).colors.primary, '#003879')
    await ends(0, run('round.pptx', '--theme', 'default.json', '--aspect', '4:3'))
    write(folder, 'bad.json', { colors: { primaryy: '#112233' } })
    await ends(1, run('x.pptx', '--theme', 'bad.json'), /unknown key 'colors\.primaryy'/)
    await ends(2, run('x.pptx', '--primary-color', 'not-a-color'), /invalid hex color/)
    await ends(1, make(['missing.md', 'x.pptx'], { cwd: folder }), /Input file not found/)
    await ends(2, make([], { cwd: folder }), /required: input/)
    assert.ok(!has(folder, 'x.pptx'))
  })

  testPython('入力が無い・PPTX でないときは、理由を示して 1 で終わる', async t => {
    const folder = temporary(t)
    write(folder, 'fake.pptx', 'not a pptx')
    write(folder, '資料.txt', 'x')
    await ends(1, read(['無い.pptx', 'x.md'], { cwd: folder }), /Error: Input file not found/)
    await ends(1, read(['fake.pptx', 'x.md'], { cwd: folder }), /not a valid PPTX/)
    await ends(1, read(['資料.txt', 'x.md'], { cwd: folder }), /not PPTX/)
    assert.ok(!has(folder, 'x.md'))
  })

  // Windows の PowerShell から起動すると終わらなくなるのを避けるための入口。.exe だけを受け付ける。
  testPython('時間切れ付きの入口は、引数と終了コードをそのまま渡す。時間切れは 124、Python が無ければ 2', { skip: windows ? false : 'Windows の Bash 用の入口' }, async t => {
    const folder = await slides(t)
    const wrap = (script, args, env) => launch(bash, [slashed(join(plugin, 'scripts', script)), ...args], { cwd: folder, env: { ...isolated, ...env } })
    const from = 'convert-from-pptx/run_via_job.sh'
    await ends(0, wrap(from, ['out.pptx', 'a.md', '-PythonExe', python]), /Wrote:/)
    await ends(0, wrap('convert-from-pptx/run_verify_via_job.sh', ['out.pptx', 'a.md', '-PythonExe', python, '--report', 'r.json']), /RESULT: PASSED/)
    await ends(0, wrap(from, ['-InputPath', 'out.pptx', '-OutputPath', 'b.md', '--no-first-slide-as-title'], { CONVERT_FROM_PPTX_PYTHON: python }), /Wrote:/)
    assert.match(readText(folder, 'b.md'), /^## /)
    await ends(0, wrap('convert-pptx/run_via_job.sh', ['日本語 仕様.md', 'c.pptx', '--python-exe', python, '--', '--aspect', '4:3']), /Generated:/)
    await ends(1, wrap(from, ['無い.pptx', 'x.md', '-PythonExe', python]), /Error: Input file not found/)
    for (const script of [from, 'convert-from-pptx/run_verify_via_job.sh', 'convert-pptx/run_via_job.sh']) {
      await ends(2, wrap(script, ['out.pptx', 'x.md', '-PythonExe', join(folder, '無い.exe')]), /PythonExe not found/)
      await ends(2, wrap(script, ['out.pptx', 'x.md', '-PythonExe', join(folder, 'out.pptx')]), /must be a \.exe/)
    }
    // Python が起動の途中で待つようにして、時間切れを確かに起こす。
    write(folder, 'slow/sitecustomize.py', 'import time\ntime.sleep(20)\n')
    await ends(124, wrap(from, ['out.pptx', 'x.md', '-PythonExe', python, '-TimeoutSec', '1'], { PYTHONPATH: join(folder, 'slow') }), /timed out after 1 sec/)
    assert.ok(!has(folder, 'x.md'))
  })

  // PowerShell から usr/bin/bash.exe を直接起動すると、道具が PATH に無いか、System32 の timeout.exe（待つだけの別の命令）が先に見つかる。
  const bare = (folder, tools, spell) => (script, ...args) => launch(join(gitRoot, 'usr/bin/bash.exe'), ['--noprofile', '--norc', spell(join(plugin, 'scripts', script)), ...args, '-PythonExe', spell(resolve(python))],
    { cwd: folder, env: { ...isolated, PATH: [join(process.env.SystemRoot, 'System32'), ...tools.map(path => join(gitRoot, path))].join(';') } })

  testPython('どの区切りのパスで起こされても、作業ディレクトリに置かれた同じ名前のスクリプトを動かさない', { skip: windows ? false : 'Windows だけの区切り' }, async t => {
    const folder = await slides(t)
    for (const file of ['convert_pptx.py', 'convert_from_pptx.py', 'verify_md.py']) write(folder, file, "raise SystemExit('置かれたものが動いた')\n")
    const spellings = [path => path, slashed, path => path.replace(/\\([^\\]+)$/, '/$1'), path => slashed(path).replace(/\/([^/]+)$/, '\\$1')]
    for (const [i, spell] of spellings.entries()) await ends(0, bare(folder, [], spell)('convert-from-pptx/run_via_job.sh', 'out.pptx', `${i}.md`), /Wrote:/)
    const run = bare(folder, [], path => path)
    await ends(0, run('convert-from-pptx/run_verify_via_job.sh', 'out.pptx', '0.md'), /RESULT: PASSED/)
    await ends(0, run('convert-pptx/run_via_job.sh', '日本語 仕様.md', 'b.pptx'), /Generated:/)
  })

  for (const [title, tools] of [['Windows の timeout.exe が先に見つかっても、変換できる', ['usr/bin']], ['Git Bash の道具が PATH に無くても、変換できる', []]]) testPython(title, { skip: windows ? false : 'Windows だけの命令' }, async t => {
    const folder = await slides(t)
    const run = bare(folder, tools, slashed)
    await ends(0, run('convert-from-pptx/run_via_job.sh', 'out.pptx', 'a.md'), /Wrote:/)
    await ends(0, run('convert-from-pptx/run_verify_via_job.sh', 'out.pptx', 'a.md'), /RESULT: PASSED/)
    await ends(0, run('convert-pptx/run_via_job.sh', '日本語 仕様.md', 'b.pptx'), /Generated:/)
  })
})

describe('convert-doc デザインの検査', { concurrency: 4 }, () => {
  const css = args => py('add-design-html/validate_css.py', args)
  const html = args => py('add-design-html/validate_html.py', args)
  const theme = args => py('add-design-pptx/validate_theme.py', args)

  testPython('HTML と PDF のデザインは、JS の頼る約束を満たすものだけを合格にする', async t => {
    const folder = temporary(t)
    for (const file of ['template', 'warm-paper']) await ends(0, css([join(plugin, `assets/css/${file}.css`)]), /RESULT: PASS/)
    await ends(0, html([join(plugin, 'assets/html/template.html')]), /RESULT: PASS/)
    write(folder, 'fake.css', '#wrapper { color: red; }\n#lb-overlay { display: flex; }\n@media (max-width: 768px) { body { font-size: 90%; } }\n')
    const { stdout } = await ends(1, css([join(folder, 'fake.css')]), /RESULT: FAIL/)
    for (const reason of ['#wrap (template.html skeleton)', "#lb-overlay has top-level 'display: none'", 'max-width: 1024px']) assert.ok(stdout.split('\n').some(line => line.startsWith('[FAIL]') && line.includes(reason)), reason)
    write(folder, 'fake.html', '<html><head><title>{{TITLE}}</title><style>{{CSS}}{{PYGMENTS_CSS}}</style></head>\n<body><div id="wrap">{{TOC_SIDEBAR}}<div id="main-content">\n<span class="doc-title-badge">x</span><div class="article-body">{{BODY_HTML}}</div>\n</div></div>{{JS_BLOCK}}</body></html>\n')
    await ends(1, html([join(folder, 'fake.html')]), /\[FAIL\] skeleton: element with class "doc-title" exists/)
    write(folder, 'binary.css', Buffer.from([0xff, 0xfe, 0x00, 0x62]))
    await ends(2, css([]), /Usage/)
    await ends(2, css([join(folder, 'binary.css')]), /cannot read/)
  })

  testPython('PowerPoint のテーマは、変換と同じ読み取りで検査する。構図の見本は、資料と一致している', async t => {
    const folder = temporary(t)
    const save = (file, value) => { write(folder, file, value); return join(folder, file) }
    await ends(0, theme([join(plugin, 'assets/pptx-themes/dark-console.json')]), /RESULT: PASS/)
    await ends(0, py('add-design-pptx/check_default_composition.py', []), /RESULT: PASS/)
    const composition = {
      cover: { shapes: [{ x: 0, y: 7.0, w: 'full', h: 0.3, color: 'accent' }], title: { x: 1.0, y: 2.4, w: 'sym', h: 1.8, color: 'primary' }, subtitle: { x: 1.0, y: 4.4, w: 'sym', h: 1.2, color: 'text' } },
      content_header: { shapes: [{ x: 0.5, y: 1.0, w: 'sym', h: 0.02, color: 'hr' }], title: { x: 0.5, y: 0.2, w: 'sym', h: 0.7, color: 'primary', anchor: 'middle' }, content_top: 1.2 }
    }
    const good = save('good.json', { name: 'demo', composition })
    await ends(0, theme([good]), /overrides 1 field\(s\): composition/)
    write(folder, 'sample.md', '# T\n\n## S\n\nbody\n')
    await ends(0, py('convert-pptx/convert_pptx.py', ['sample.md', 'sample.pptx', '--theme', good], { cwd: folder }))
    await ends(0, theme([save('unused.json', { composition, layout_in: { title_band_height: 1.2 } })]), /title_band_height is not used/)
    await ends(1, theme([save('empty.json', { composition: {} })]), /at least one of/)
    await ends(1, theme([save('typo.json', { colors: { primaryy: '#112233' } })]), /unknown key/)
    await ends(2, theme([join(folder, '無い.json')]), /file not found/)
  })
})

describe('convert-doc 引き継ぎ', () => {
  testPython('採番した作業フォルダへの変換を、別の配布物から同じ作業 ID で引き継ぐ', async t => {
    const root = join(temporary(t), '対象 repo')
    mkdirSync(root)
    initialize(root)
    write(root, '仕様.md', '# 動作確認\n\n## 明細\n\n完了\n')
    commit(root)
    const work = async (target, ...args) => JSON.parse((await ends(0, launch(process.execPath, [join(packaged(name, target), 'scripts/_shared/work/work.mjs'), ...args, '--root', root], { cwd: root, env: isolated }))).stdout)
    for (const [first, second] of [['codex', 'claude-code'], ['claude-code', 'copilot']]) {
      const { task, folder, sha, ignored } = await work(first, 'start', '--topic', 'convert_html', '--goal', '仕様を HTML にする', '--owner', `${first}:test`, '--apply')
      assert.match(task, /^\d{8}_\d{2}_convert_html$/)
      assert.equal(ignored, true)
      await ends(0, py('convert-html/convert.py', [join(root, '仕様.md'), join(root, folder, '仕様.html'), '--offline', '--no-clobber'], { from: packaged(name, first) }))
      const saved = await work(first, 'update', '--task', task, '--sha', sha, '--status', '引き継ぎ待ち', '--done', '変換し、見出しと表を確かめた', '--next', '検収', '--decision', '標準のデザイン、機能は全部', '--artifact', '仕様.html', '--owner', `${first}:test`, '--apply')
      const resumed = await work(second, 'resume', '--task', task)
      assert.deepEqual([resumed.sha, resumed.artifacts], [saved.sha, ['仕様.html']])
      assert.match(resumed.contents, /決定・制約.*標準のデザイン、機能は全部/)
      assert.match(readText(join(root, folder), resumed.artifacts[0]), /完了/)
      await work(second, 'update', '--task', task, '--sha', resumed.sha, '--status', '完了', '--done', '検収した', '--next', 'なし', '--owner', `${second}:test`, '--apply')
      assert.match((await work(first, 'resume', '--task', task)).contents, /検収した/)
    }
    git(root, 'add', '-A')
    assert.equal(git(root, 'ls-files', '.agent'), '', '進捗と成果物が、追跡の対象になった')
  })
})

describe('convert-doc Python の部品', () => {
  testPython('上限・通信・リンクを差し替えて確かめる部品の試験', async t => {
    const { stdout } = await ends(0, launch(python, ['-I', '-B', join(import.meta.dirname, name, 'unit.py'), join(plugin, 'scripts')], { cwd: home, env: isolated }))
    const rows = JSON.parse(stdout)
    // 数が減ったら、読み込めなかった試験がある。
    assert.equal(rows.length, [...readFileSync(join(import.meta.dirname, name, 'unit.py'), 'utf8').matchAll(/^ {4}def test_/gm)].length)
    for (const { name: title, result, detail } of rows) await t.test(title, { skip: result === 'skip' ? detail : false }, () => assert.equal(result, 'pass', detail))
  })
})
