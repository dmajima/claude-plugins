// convert-doc に同梱のスクリプトと資料。期待値は、手順書（references/ と各スキルの資料・評価例）と、旧構成の試験の期待から決める。
// 除外の設定に入っていないときと、作業 ID を採れないときの扱いは、利用者の決定に合わせる。
// Python を使う試験は、環境変数 V100_PLUGIN_PYTHON に、scripts/setup/requirements.txt を入れた Python の絶対パスがあるときだけ動く。
// PDF と、ブラウザで開いて確かめる試験は、さらに V100_PLUGIN_CHROMIUM に、Chromium 系のブラウザの実行ファイルの絶対パスがあるときだけ動く。
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { chmodSync, copyFileSync, cpSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { basename, delimiter, dirname, join, resolve } from 'node:path'
import { after, describe, test } from 'node:test'
import { Script } from 'node:vm'
import { linkDirectory } from '../support/links.mjs'
import { otherOwnerArguments } from '../support/owner.mjs'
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

  test('手順書の Python の -m には、どれも -I が付く。無いと、開いたプロジェクトに置かれた同じ名前の .py が動く', () => {
    for (const target of allTargets) {
      let found = 0
      for (const [path, text] of documents(target)) {
        for (const [line] of text.matchAll(/(?:\$PY(?:THON)?"?|\bpython3?)\s[^\n`]*?-m\s+[a-z]\w*/g)) { found++; assert.match(line, / -I\s/, `${target} の ${path}`) }
      }
      assert.ok(found > 5, `${target} の -m が少なすぎる: ${found}`)
    }
  })

  test('起動の書き方は、配布先ごとの補足と README にだけある。コマンドは Claude Code 版の 7 つ', () => {
    const own = { 'claude-code': '`/convert-doc:<スキル名>`', codex: '`$convert-doc:<スキル名>`', copilot: '`/<スキル名>`', portable: 'クライアントの方法に従う' }
    for (const target of allTargets) {
      const texts = Object.fromEntries(documents(target))
      assert.ok(texts['references/host.md'].includes(own[target]), target)
      const commands = Object.keys(texts).filter(path => path.startsWith('commands/'))
      assert.equal(commands.length, target === 'claude-code' ? 7 : 0, target)
      // コマンドの無い配布先では、convert-html-full の代わりに、この言い方で選択の質問を出さない。
      if (!commands.length) assert.ok(texts['references/host.md'].includes('「標準 CSS・全 JS・選択質問なし」（`convert-html-full` に当たる）'), target)
      for (const path of commands) {
        const [, skill] = /Skill\(skill: "convert-doc:([\w-]+)"/.exec(texts[path])
        assert.ok(texts[`skills/${skill}/SKILL.md`], `${path} の ${skill}`)
        assert.ok(texts['references/host.md'].includes(`/convert-doc:${path.slice('commands/'.length, -3)}\``), path)
      }
      for (const [path, text] of Object.entries(texts)) if (!['references/host.md', 'README.md', ...commands].includes(path)) assert.doesNotMatch(text, /[/$]convert-doc:/, `${target} の ${path}`)
    }
  })

  test('6 つのスキルの本文は、どれも、作業 ID を採れない 4 つの場所で止まらずに、続ける進め方へ導く', () => {
    for (const target of allTargets) {
      const texts = Object.fromEntries(documents(target))
      assert.match(texts['references/workspace.md'], /^## 作業 ID を採れないとき$/m)
      const skills = Object.keys(texts).filter(path => /^skills\/[\w-]+\/SKILL\.md$/.test(path))
      assert.equal(skills.length, 6)
      for (const path of skills) assert.match(texts[path], /Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node\.js 24 以上を使えない環境[^。]*止まらず、[^。]*「作業 ID を採れないとき」に従[^。]*続ける。/, `${target} の ${path}`)
    }
  })

  // 利用者の決定: 作業 ID を採れなくても、リポジトリの中では .agent/.local/work/ の下に置く。尋ねるのも、一時フォルダを使うのも、Git の外だけ。
  test('作業 ID を採れなくても、リポジトリの中なら、尋ねずに中のフォルダを使う。--outside-git は、Git の管理下にないフォルダだけに付ける', () => {
    const [shared, heading] = ['scripts/_shared/work/guide.md', 'リポジトリの中のフォルダを使うとき']
    for (const target of allTargets) {
      const texts = Object.fromEntries(documents(target))
      const [, whole] = /^## 作業 ID を採れないとき$([\s\S]*?)^## /m.exec(texts['references/workspace.md'])
      const [places, byHand] = ['作業先のフォルダ', 'Node.js を使えないとき'].map(title => whole.split(`\n### ${title}\n`)[1].split('\n### ')[0])
      assert.ok(texts[shared].includes(`\n### ${heading}\n`), target)
      for (const part of [places, byHand]) assert.ok(part.includes(`](../${shared}#${heading})`), `${target}: 共有の手順の節を指していない`)
      assert.match(whole, /^\| 作業先 \| リポジトリの中なら、指定が無くても尋ねずに/m, target)
      // 追跡済みのファイルとリンクでは、作業 ID を採れなくても止まる。一時フォルダで続けるのは、git がリポジトリを読めないときなど。共有の手順の文は、そちらで決める。
      assert.match(texts['references/workspace.md'], /^4\. `\.agent\/\.local\/` に追跡済みのファイルがあるとき、経路にリンクがあるとき、それを確かめられないときは止まる。`git` がリポジトリを読めず、作業 ID を採れないとき[^。]*だけは、[^。]*一時フォルダで続ける。$/m, target)
      assert.ok(texts[shared].split('\n').some(line => line.includes('止まる') && line.includes('一時フォルダを使う')), target)
      // 指定されたフォルダでも、尋ねられなければ、自分が作った環境だけを消す。対話では、承認を得る。
      assert.match(places, /^\| 利用者が指定したフォルダ \| [^|]*尋ねられないとき（非対話など）は、[^。|]*自分が作った環境だけを、承認を尋ねずに消す。対話では、[^。|]*承認を得る \|$/m, target)
      assert.match(texts['README.md'], /環境は、終わりに消します/, target)
      // 除外の設定について尋ねるのは、採番するときだけ。
      assert.match(whole, /^\| Git の除外の設定 \| [^|]*尋ねず、変えずに続ける。/m, target)
      assert.match(texts['skills/doc-convert-html/SKILL.md'], /`--topic convert_html` として採番し、`\.agent\/\.local\/` が[^。]*`\.gitignore` に足すかを利用者に確かめ、/, target)
      assert.match(texts['skills/doc-convert-html/references/procedures.md'], /`\.gitignore` に足すかは、[^。]*（作業 ID を採れないときは尋ねない）/, target)
      assert.match(texts['README.md'], /リポジトリの中では、[^。]*`\.agent\/\.local\/work\/`[^。]*尋ねずに作ります。/, target)
      // 中のフォルダに付けると、環境の準備が断る。付けないと、Git の外で断る。
      const told = Object.entries(texts).filter(([path, text]) => !path.startsWith('scripts/_shared/') && text.includes('`--outside-git`'))
      assert.deepEqual(told.map(([path]) => path.replace(/^skills\/[\w-]+\//, '')).sort(), ['references/workspace.md', ...Array(6).fill('references/setup.md'), 'scripts/CLAUDE.md'].sort(), target)
      for (const [path, text] of told) for (const [sentence] of text.matchAll(/[^。\n]*`--outside-git`[^。\n]*/g)) assert.match(sentence, /作業先が Git の管理下にないフォルダなら、/, `${target} の ${path}`)
    }
  })

  test('ほかのスキルから呼ばれたときは、どの変換も、選択を尋ねない', () => {
    for (const target of allTargets) {
      const texts = Object.fromEntries(documents(target))
      const mode = skill => /^## 実行モード判定$([\s\S]*?)^## /m.exec(texts[`skills/${skill}/SKILL.md`])[1]
      assert.match(mode('doc-convert-html'), /非対話では CSS と JS の選択を尋ねない。[\s\S]*^- ほかのスキルから呼ばれたとき。[\s\S]*^- 「標準 CSS・全 JS・選択質問なし」の指定があるとき$/m, target)
      for (const skill of ['doc-convert-pdf', 'doc-convert-pptx']) assert.match(mode(skill), /^\| 別スキルからの呼び出し \| 非対話 \| /m, target)
      assert.match(texts['skills/doc-convert-html/references/css-js-selection.md'], /非対話（各スキルの `SKILL.md` の「実行モード判定」）では、何も尋ねない。/)
    }
  })

  test('PowerShell の例は、bash.exe を絶対パスで起こす。名前だけだと、WSL のものが先に見つかる', () => {
    const blocks = documents('portable').flatMap(([, text]) => [...text.matchAll(/```powershell\n([\s\S]*?)```/g)].map(([, block]) => block))
    const lines = blocks.join('\n').split('\n').filter(line => line.includes('.sh'))
    assert.ok(lines.length)
    for (const line of lines) assert.match(line, /^& "<Git for Windows の bin\\bash\.exe の絶対パス>" /)
  })

  test('追加デザインの置き場は、どの配布先でも、案件ごとの同じ場所。旧い置き場を探さない', () => {
    for (const target of allTargets) {
      const policy = readText(packaged(name, target), 'references/design-locations.md')
      assert.ok(policy.includes('.agent/.local/plugins/convert-doc/designs/'), target)
      assert.doesNotMatch(policy, /\.claude\/\.local\/|~\//, target)
      assert.match(policy, /旧ディレクトリの走査.*移行は行わない/, target)
      assert.match(policy, /追跡済みのファイルが無いことを確かめられないとき[^。]*は、案件のデザインを使わず、[^。]*。変換では、同梱のデザインだけを使い、そのことを伝える。/, target)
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

  // 手順書の、その語を含む命令のまとまり。
  function commandsOf(document, word) {
    const found = [...readText(plugin, document).matchAll(/```bash\n([\s\S]*?)```/g)].map(([, text]) => text).filter(text => text.includes(word))
    assert.equal(found.length, 1, `${document} の ${word}`)
    return found[0]
  }

  // 命令を手順書から取り出し、変数に値を入れて、そのまま動かす。
  function shell(folder, document, word, { cwd = home, env } = {}) {
    return launch(bash, ['--noprofile', '--norc', '-c', `set -eu\nPLUGIN='${slashed(plugin)}'\nSESSION_DIR='${slashed(folder)}'\n${commandsOf(document, word)}`], { cwd, env: { ...isolated, ...env } })
  }

  test('手順書のとおりに呼ぶと、自分の環境は残して使い、--apply のときだけ消す', async t => {
    const { folder } = project(t)
    const workspace = join(folder, 'workspace')
    const venv = environment(workspace, name)
    for (const skill of ['doc-convert-html', 'doc-convert-pdf', 'doc-convert-pptx', 'doc-convert-from-pptx', 'doc-add-design-html', 'doc-add-design-pptx']) {
      await ends(0, shell(folder, `skills/${skill}/references/setup.md`, 'setup_venv.sh'), /既にある環境を残した/)
      await ends(0, shell(folder, `skills/${skill}/references/setup.md`, 'teardown_venv.sh'), /プレビュー/)
    }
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
    await ends(0, shell(folder, 'references/workspace.md', '--outside-git'), /既にある環境を残した/)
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

  // 資料と、案件に追加したデザインのあるリポジトリ。作業 ID は採れない。
  async function withoutTask(t, reason, prepare, ignored = true) {
    const root = join(temporary(t), '対象 repo')
    mkdirSync(root)
    initialize(root)
    if (!ignored) write(root, '.gitignore', '')
    write(root, 'docs/仕様.md', '# 動作確認\n\n本文\n')
    const design = '.agent/.local/plugins/convert-doc/designs/css/own.css'
    write(root, design, `${readText(plugin, 'assets/css/template.css')}\n.own-design { color: #123456; }\n`)
    prepare(root)
    const kept = snapshot(root)
    const work = async (...args) => JSON.parse((await launch(process.execPath, [join(plugin, 'scripts/_shared/work/work.mjs'), ...args, '--root', root, '--apply'], { cwd: root, env: isolated })).stdout)
    assert.equal((await work('start', '--topic', 'convert_html', '--goal', '確認', '--owner', 'test:1')).reason, reason)
    async function convert(folder) {
      const result = await ends(0, py('convert-html/convert.py', ['docs/仕様.md', join(folder, '仕様.html'), '--offline', '--no-clobber', '--css-template', at(root, design)], { cwd: root }))
      const html = readText(folder, '仕様.html')
      assert.match(html, /<title>動作確認<\/title>/)
      assert.ok(html.includes('.own-design'))
      return result
    }
    return { root, kept, work, convert }
  }

  for (const [place, reason, ignored, prepare] of [
    ['コミットの無いリポジトリ', 'NO_COMMIT', false, () => {}],
    ['ブランチの上にいないリポジトリ', 'DETACHED_HEAD', true, root => { commit(root); git(root, 'checkout', '-q', '--detach') }]
  ]) {
    testPython(`${place}では、中のフォルダを作業先にして、案件のデザインで変換できる。ほかの所は変えない`, async t => {
      const { root, kept, work, convert } = await withoutTask(t, reason, prepare, ignored)
      const made = await work('folder')
      assert.equal(made.ignored, ignored)
      const folder = at(root, made.folder)
      environment(join(folder, 'workspace'), name)
      // 環境の命令は、作業 ID があるときと同じ。除外の設定に入っていなければ、知らせるだけで続ける。
      const told = result => explain(result).includes('ignored: false')
      assert.equal(told(await ends(0, shell(folder, 'skills/doc-convert-html/references/setup.md', 'setup_venv.sh', { cwd: root }), /既にある環境を残した/)), !ignored)
      const converted = await convert(folder)
      assert.equal(told(converted), !ignored)
      // 中のフォルダでは、知らせの文も、.gitignore に足すかを尋ねるよう促さない。
      assert.equal(/Tell the user that the folder shows up as untracked/.test(converted.stderr), !ignored)
      assert.doesNotMatch(converted.stderr, /whether to add/)
      await ends(0, run('teardown', ['-WorkDir', join(folder, 'workspace'), '--apply']), /消した:/)
      // 残るのは、フォルダの直下の成果物だけ。進捗の記録は無い。除外の設定に入っていなければ、未追跡のファイルとして見える。
      assert.deepEqual(filesUnder(at(root, '.agent/.local/work')), [`${basename(folder)}/仕様.html`])
      assertUnchanged(kept, snapshot(root, { except: ['.agent/.local/work'] }))
      assert.equal(git(root, 'status', '--porcelain', '--', '.agent') === '', ignored)
    })

    testPython(`${place}でも、Git の管理下にないフォルダを指定されれば、そこを作業先にして変換できる。リポジトリには書かない`, async t => {
      const { root, kept, convert } = await withoutTask(t, reason, prepare)
      const folder = join(temporary(t), '資料 置き場')
      mkdirSync(folder)
      environment(join(folder, 'workspace'), name)
      await ends(0, shell(folder, 'references/workspace.md', '--outside-git', { cwd: root }), /既にある環境を残した/)
      await convert(folder)
      assertUnchanged(kept, snapshot(root))
    })
  }

  test('Git の外で、作業先を尋ねられないときの一時フォルダは、手順書の命令で作れば、綴りを直さずに使える', { skip: skipMaking }, async t => {
    const place = join(temporary(t), '長い名前の 一時フォルダ')
    mkdirSync(place)
    // Windows の一時フォルダは、短い名前で渡されることがある。短い名前を作らない端末では、同じ綴りになる。
    const short = windows ? execFileSync(bash, ['-c', 'cygpath -d "$0"', slashed(place)], { encoding: 'utf8' }).trim() : place
    for (const TMP of new Set([place, short])) {
      // /tmp/… の綴りを Windows の綴りへ直さない Git Bash でも使える。
      const env = { TMP, TEMP: TMP, TMPDIR: TMP, PYTHON: maker, MSYS_NO_PATHCONV: '1' }
      const { stdout } = await ends(0, shell(place, 'references/workspace.md', 'mkdtemp', { env }))
      const folder = stdout.trim()
      assert.equal(dirname(resolve(folder)), place, TMP)
      if (!windows) assert.equal(statSync(folder).mode & 0o777, 0o700)
      environment(join(resolve(folder), 'workspace'), name)
      await ends(0, run('setup', ['-WorkDir', `${folder}/workspace`, '--outside-git']), /既にある環境を残した/)
    }
  })

  test('Node.js を使えなくても、手順書の命令で環境を作り、依存を入れられる。終わりに、作った環境だけを消す。開いたプロジェクトに置かれたものは起こさない', { skip: skipMaking }, async t => {
    const [opened, links, decoys, source] = ['開いた repo', '配布物', '偽物', '検体 plugin'].map(label => { const path = join(temporary(t), label); mkdirSync(path); return path })
    // 作業先は、開いたプロジェクトの中に、手順書のとおりに手で作ったフォルダ。
    const folder = join(opened, '.agent/.local/work/no-id-by-hand')
    mkdirSync(folder, { recursive: true })
    const { stdout: digest } = await ends(0, launch(maker, ['-I', '-B', join(import.meta.dirname, name, 'traps.py'), opened, links], { cwd: home, env: isolated }))
    const fired = () => readdirSync(opened).filter(file => file.endsWith('.ran'))
    // 起こされると、跡を残して失敗する node を、PATH の先頭に置く。
    write(decoys, 'node', `#!/bin/sh\n: > '${slashed(join(opened, 'node.ran'))}'\nexit 127\n`)
    chmodSync(join(decoys, 'node'), 0o755)
    const list = hash => write(source, 'scripts/setup/requirements.txt', `sample-part==1.0${hash}\n`)
    // 取得先には接続しない。手元の検体だけから入れる。
    const env = { ...isolated, PATH: `${decoys}${delimiter}${process.env.PATH}`, PYTHON: maker, PIP_NO_INDEX: '1', PIP_FIND_LINKS: links }
    const use = (commands, { from = source, ...extra } = {}) => launch(bash, ['--noprofile', '--norc', '-c', `PLUGIN='${slashed(from)}'\nSESSION_DIR='${slashed(folder)}'\n${commands}`], { cwd: opened, env: { ...env, ...extra } })
    const block = commandsOf('references/workspace.md', '-m venv')

    // 前からある環境には触れずに、新しい名前で作る。
    const others = environment(join(folder, 'workspace'), 'connector')
    const kept = snapshot(others)
    list(` --hash=sha256:${digest.trim()}`)
    const shown = ({ stdout }) => Object.fromEntries([...stdout.matchAll(/^(VENV|PY)=(.*)$/gm)].map(([, key, value]) => [key, value]))
    const { VENV, PY } = shown(await ends(0, use(block)))
    assert.equal(dirname(resolve(VENV)), join(folder, 'workspace'))
    assertUnchanged(kept, snapshot(others))
    await ends(0, launch(PY, ['-I', '-B', '-c', 'import sample_part'], { cwd: home, env: isolated }))
    assert.deepEqual(fired(), [])
    // 途中で失敗したら、ほかの Python へ進まずに止まる。示すのは、作りかけの環境の場所だけ。
    const failed = await use(block, { PYTHON: 'false' })
    assert.notEqual(failed.code, 0)
    assert.deepEqual(Object.keys(shown(failed)), ['VENV'])

    // 守りは二重。片方ずつ外しても、起こさない。
    const [install, guard, move] = ['-m pip', 'export ', 'cd '].map(word => block.split('\n').filter(line => line.includes(word)).join('\n'))
    for (const commands of [`${guard}\n${install}`, `${move}\n${install.replace(' -I ', ' ')}`]) {
      await ends(0, use(commands, { PY }), /already satisfied/)
      assert.deepEqual(fired(), [], commands)
    }
    // 配布する一覧も、この形で読まれる。一覧に SHA-256 が無ければ、入れない。
    await ends(1, use(install, { from: plugin, PY }), /No matching distribution found for [\w.-]+==/)
    list('')
    await ends(1, use(install.replace('pip install', 'pip install --force-reinstall'), { PY }), /Hashes are required in --require-hashes mode/)
    // 守りを全部外すと起こす。わなが働いていることの確かめ。pip は rustc を 0.5 秒しか待たないので、何度か試す。
    for (let i = 0; windows && i < 8 && !fired().includes('rustc.exe.ran'); i++) await use(install, { PY })
    await use(install.replace(' -I ', ' '), { PY })
    await use('node --version')
    assert.deepEqual(fired().sort(), ['node.ran', 'pip.py.ran', ...(windows ? ['rustc.exe.ran'] : [])])

    // 終わりに、作った環境だけを消す。この手順で作った環境でないものを渡されたら、何も消さない。
    for (const file of ['pathlib.py', 'shutil.py']) write(opened, file, `open(r'${join(opened, `${file}.ran`)}', 'w').close()\n`)
    write(opened, '.venv-elsewhere/pyvenv.cfg', 'home = x\n')
    const similar = join(folder, 'workspace/.venv-3.12') // 利用者が作った、似た名前の環境
    write(similar, 'pyvenv.cfg', 'home = x\n')
    const before = [fired(), snapshot(opened)]
    const erase = commandsOf('references/workspace.md', 'rmtree')
    for (const wrong of [others, similar, join(opened, '.venv-elsewhere'), join(folder, 'workspace'), dirname(PY), '']) await ends(1, use(erase, { VENV: wrong }), /消さない/)
    assertUnchanged(before[1], snapshot(opened))
    // 作り始める所で失敗したものも、片付けられる。
    for (const made of [VENV, shown(failed).VENV]) await ends(0, use(erase, { VENV: made }), /消した: /)
    assert.deepEqual(readdirSync(join(folder, 'workspace')).sort(), [basename(others), basename(similar)].sort())
    assertUnchanged(kept, snapshot(others))
    assert.deepEqual(fired(), before[0])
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
    // ほかの場所だけの除外と、書く場所や書くファイルの打ち消しは、除外に当たらない。
    const patterns = ['', '/.agent/.local/plugins/\n', '/.agent/.local/*\n!/.agent/.local/work/\n*.html\n', '/.agent/.local/work/*/*\n!/.agent/.local/work/*/*.html\n']
    for (const [index, pattern] of patterns.entries()) {
      write(root, '.gitignore', pattern)
      const output = join(folder, `${index}.html`)
      const { stderr } = await ends(0, convert(input, output))
      assert.equal(stderr.match(/ignored: false/g)?.length, 1, JSON.stringify(pattern) + stderr)
      assert.match(stderr, /Ask the user whether to add \/\.agent\/\.local\/ to \.gitignore/)
      assert.match(readFileSync(output, 'utf8'), /<title>検査<\/title>/)
      assert.equal(readText(root, '.gitignore'), pattern)
    }
    write(root, '.gitignore', '/.agent/.local/\n')
    // 呼び出した側の Git の指定に、検査をそらさせない。
    const { stderr } = await ends(0, convert(input, join(folder, 'ignored.html'), { env: { GIT_INDEX_FILE: join(home, 'other-index'), GIT_DIR: join(home, 'other-git') } }))
    assert.equal(stderr, '')
  })

  testPython('除外の答えは、どの書き方でも、作業 ID と環境の共有スクリプトと同じ。違うと、同じことを 2 度尋ねる', async t => {
    const { root, folder, input } = place(t)
    commit(root)
    const own = async () => JSON.parse((await launch(process.execPath, [join(plugin, 'scripts/_shared/work/work.mjs'), 'resume', '--root', root, '--task', basename(folder)], { cwd: root, env: isolated })).stdout).ignored
    // 除外されているかは、作業領域の全体でなく、これから書くフォルダで決まる。
    const wanted = {
      '/.agent/.local/plugins/': false, '/.agent/.local/\n!/.agent/.local/': false, '/.agent/.local/*\n!/.agent/.local/work/': false, '/.agent/.local/work/*/workspace/': false,
      '/.agent/.local/work/*/*': true, '.agent/.local/**': true
    }
    for (const [i, [pattern, ignored]] of Object.entries(wanted).entries()) {
      write(root, '.gitignore', `${pattern}\n`)
      const venv = await launch(process.execPath, [join(plugin, 'scripts/_shared/venv/check-workspace.mjs'), join(folder, 'workspace')], { cwd: home, env: isolated })
      const { stderr } = await ends(0, convert(input, join(folder, `${i}.html`)))
      assert.deepEqual([stderr, venv.stdout].map(text => !text.includes('ignored: false')), [ignored, ignored], JSON.stringify(pattern) + stderr + explain(venv))
      assert.equal(await own(), ignored, JSON.stringify(pattern))
    }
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

  // 隔離したアカウントで命令を動かすホスト（Codex の Windows など）は、safe.directory を GIT_CONFIG_COUNT の組で渡す。
  // 所有者の違いは、git の試験用の変数で起こす。
  testPython('所有者の違うリポジトリでも、環境変数で信頼を渡されていれば変換できる。ほかの設定は引き継がない', async t => {
    const { root, folder, input } = place(t)
    write(root, '.gitignore', '')
    const other = join(temporary(t), 'plugin')
    cpSync(plugin, other, { recursive: true })
    const [before, after] = ['GIT_TERMINAL_PROMPT="0")', `GIT_TERMINAL_PROMPT="0", ${otherOwnerArguments})`]
    const source = readText(other, `scripts/${script}`)
    assert.equal(source.split(before).length, 2, '試験の準備が、今のスクリプトに合っていない')
    write(other, `scripts/${script}`, source.replace(before, after))
    const listed = join(temporary(t), '除外の一覧')
    writeFileSync(listed, '.agent/\n')
    const pairs = (...entries) => Object.fromEntries([['GIT_CONFIG_COUNT', String(entries.length)], ...entries.flatMap(([key, value], i) => [[`GIT_CONFIG_KEY_${i}`, key], [`GIT_CONFIG_VALUE_${i}`, value]])])
    const trusted = ['safe.directory', slashed(root)]
    const ask = (output, env) => convert(input, join(folder, output), { from: other, env })
    // 信頼の指定が無いか、別の場所のものか、組の形が崩れている。
    const refused = [{}, pairs(['safe.directory', slashed(home)]), { ...pairs(trusted), GIT_CONFIG_COUNT: 'x' }, { ...pairs(trusted), GIT_CONFIG_COUNT: undefined }, { GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'safe.directory' }]
    for (const env of refused) await ends(2, ask('x.html', env), /Cannot verify \.agent\/\.local\//)
    assert.ok(!has(folder, 'x.html'))
    for (const [i, env] of [pairs(trusted), pairs(['core.excludesFile', slashed(listed)], ['Safe.Directory', slashed(root)], ['core.worktree', slashed(home)])].entries()) {
      // 除外の一覧を足す設定まで引き継ぐと、「除外されている」とみなして、何も知らせない。
      assert.match((await ends(0, ask(`${i}.html`, env))).stderr, /ignored: false/)
    }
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

  // 索引でフォルダを 1 つにまとめていて（sparse index）、その木が足りないと、git は誤りを書き、一覧から落としたまま 0 で終わる。
  testPython('索引を読み切れないときは、追跡済みのファイルが無いとみなさずに止まる', async t => {
    const root = join(temporary(t), '対象 repo')
    mkdirSync(root)
    initialize(root)
    write(root, 'src/資料.md', '# 検査\n')
    write(root, '.agent/.local/kept.txt', '第三者が入れたファイル\n')
    git(root, 'add', '-f', '-A')
    commit(root)
    git(root, 'sparse-checkout', 'init', '--cone', '--sparse-index')
    git(root, 'sparse-checkout', 'set', 'src')
    assert.ok(git(root, 'ls-files', '--sparse').split('\n').includes('.agent/'), '.agent が 1 つにまとまっていないので、試験になっていない')
    write(root, '.agent/.local/work/x/keep', '')
    const run = () => convert(join(root, 'src/資料.md'), join(root, '.agent/.local/work/x/a.html'))
    await ends(2, run(), /Tracked files/)
    const lost = git(root, 'rev-parse', 'HEAD:.agent').trim()
    rmSync(join(root, '.git/objects', lost.slice(0, 2), lost.slice(2)), { force: true })
    await ends(2, run(), /git ls-files failed/)
    assert.ok(!has(root, '.agent/.local/work/x/a.html'))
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

  testPython('コメント・矢印・雛形の印を含む資料でも、題名と目次とデザインがそろう。コメントは出力に出ない', async t => {
    const folder = temporary(t)
    // [資料, 出力の題名]
    const cases = [
      ['# 題名\n\n<!-- 社内のメモ -->\n\n## 節\n\n本文 A\n\n<!--\n複数行の\n\n社内のメモ\n-->\n', '題名'],
      ['# 題名 <!-- 社内のメモ -->\n\n## 節 <!-- 社内のメモ -->\n\n本文 A <!-- 社内のメモ -->\n', '題名'],
      // 題名のコードの中は、コメントではない。画像の代わりの文や、画像とリンクの title には、跡も残さない。
      ['# `<!-- 見本 -->` の書き方 <!-- 社内のメモ -->\n\n## 節\n\n本文 A\n', '`&lt;!-- 見本 -->` の書き方'],
      ['# `<!--` と `-->` の間\n\n## 節\n\n本文 A\n', '`&lt;!--` と `-->` の間'],
      ['# 題名\n\n## 節\n\n本文 A\n\n![図 <!-- 社内のメモ -->](x.png "題 <!-- 社内のメモ -->") [先 <!-- 社内のメモ -->](https://example.invalid/ "題 <!-- 社内のメモ -->")\n', '題名'],
      // コメントの中の見出し・目次・図・表の区切り・空行は、資料の一部として読まない。
      ['<!--\n# 社内のメモ\n\n```mermaid\ngraph TD\n```\n-->\n\n# 題名\n\n<!--\n## 目次\n社内のメモ\n-->\n\n## 節\n\n本文 A\n', '題名'],
      ['# 題名\n\n## 節\n\n本文 A\n\n- 項目\n\n    <!--\n    社内のメモ\n\n    社内のメモ\n    -->\n\n|a|b|\n|---|---|\n|1 <!-- 社内のメモ | 社内のメモ -->|2|\n', '題名'],
      // 題がコメントだけなら、題は空にする。行の終わりのコメントの前の空白は、改行の印にしない。
      ['# <!-- 社内のメモ -->\n\n## 節\n\n本文 A  <!-- 社内のメモ -->\n続き <!-- 社内のメモ --> <!-- 社内のメモ -->\n続き\n', ''],
      ['# 画面 A --> 画面 B\n\n## 節 --> 次\n\n本文 A --> B と `x --> y`\n', '画面 A --> 画面 B'],
      ['# 題名 <!-- 閉じない\n\n## 節\n\n本文 A\n', '題名 &lt;!-- 閉じない'],
      ['# {{BODY_HTML}} の説明\n\n## {{JS_BLOCK}} と {{BODY_HTML}}\n\n本文 A と {{CSS}} と {{TITLE}}\n', '{{BODY_HTML}} の説明']
    ]
    for (const [i, [source, title]] of cases.entries()) {
      write(folder, `${i}.md`, source)
      await ends(0, convert(join(folder, `${i}.md`), join(folder, `${i}.html`)))
      const html = readText(folder, `${i}.html`)
      assert.match(html, /^\s*<!DOCTYPE html>/, source)
      for (const part of [`<title>${title}</title>`, `<span class="doc-title">${title}</span>`, '<style>', '<aside id="toc-sidebar">', '<script>', '本文 A', '</html>']) assert.equal(html.split(part).length, 2, `${source}\n${part}`)
      assert.doesNotMatch(html, /<!--|&lt;!-- --&gt;|社内のメモ|プレースホルダー|<br/, source)
      // 本文のコードと、資料が説明している雛形の印は、文字のまま残る。
      if (source.includes('`x --> y`')) assert.ok(html.includes('<code>x --&gt; y</code>'))
      if (source.includes('{{CSS}}')) for (const text of ['{{CSS}} と {{TITLE}}</p>', '{{JS_BLOCK}} と {{BODY_HTML}}</h2>', '{{JS_BLOCK}} と {{BODY_HTML}}</a>']) assert.ok(html.includes(text), text)
    }
  })

  // PDF も、デザインの指定が無ければ、同じ解決を通る。
  testPython('HTML のスキルに置いた標準の CSS と雛形は、共通のものより優先される', async t => {
    const folder = temporary(t)
    const other = join(folder, 'plugin')
    cpSync(plugin, other, { recursive: true })
    write(folder, '資料.md', '# 題\n\n本文\n')
    const make = async output => { await ends(0, convert(join(folder, '資料.md'), join(folder, output), { from: other })); return readText(folder, output) }
    const own = 'skills/doc-convert-html/assets'
    write(other, `${own}/css/template.css`, '.own { color : red }\n')
    const first = await make('css.html')
    assert.ok(first.includes('.own{color : red}') && first.includes('<div id="wrap">'))
    write(other, `${own}/html/template.html`, '<!DOCTYPE html><title>{{TITLE}}</title><style>{{CSS}}</style>{{BODY_HTML}}\n')
    assert.equal(await make('html.html'), '<!DOCTYPE html><title>題</title><style>.own{color : red}</style>\n<p>本文</p>\n')
  })

  testPython('JavaScript と CSS の中に終わりのタグがあっても、埋め込みは途中で終わらない。値は変わらない', async () => {
    const js = "(function () {\n  // 雛形の </script> の直前で動く。閉 --> 開\n  var text = '<b></script></b>';\n  seen = [text, /<\\/Script>/.test('</Script>')];\n})();"
    const style = '/*! </style> を含む使用許諾 */a::after{content:"</STYLE>"}'
    const template = '<html><style>{{CSS}}</style><body>{{BODY_HTML}}{{JS_BLOCK}}</body></html>'
    const [html] = await call(['convert-html/convert.py', 'build_html', ['題', '', '<p>本文</p>', style, '', js, template]])
    // ブラウザと同じく、最初の終わりのタグまでを中身とする。
    const inside = tag => new RegExp(`<${tag}>([\\s\\S]*?)</${tag}`, 'i').exec(html)[1]
    const context = { seen: null }
    new Script(inside('script')).runInNewContext(context)
    assert.deepEqual([...context.seen], ['<b></script></b>', true])
    assert.ok(inside('style').endsWith('a::after{content:"<\\/STYLE>"}'), inside('style'))
    assert.ok(html.includes('<body><p>本文</p><script>') && html.endsWith('</script></body></html>'), html)
  })

  testPython('許可の無い図は、送らずに 2 で止まり、出力を作らない', async t => {
    const { folder } = place(t)
    write(folder, 'inputs/図.md', '```mermaid\ngraph TD\nA-->B\n```\n')
    await ends(2, convert(join(folder, 'inputs/図.md'), join(folder, '図.html')), /No diagram sent/)
    // 指定を省いても、送らない。
    await ends(2, convert(join(folder, 'inputs/図.md'), join(folder, '図.html'), { args: [] }), /No diagram sent/)
    assert.ok(!has(folder, '図.html'))
  })

  testPython('画像とみなすのは、タグの中の src だけ。文字やコードに書いた src は変えず、フォルダを指していても止まらない', async t => {
    const folder = temporary(t)
    write(folder, '印.png', Buffer.from(png, 'base64'))
    mkdirSync(join(folder, 'images'))
    write(folder, '資料.md', ['# 題', '`<img src="...">` と `src="印.png"` と src="印.png" を書く', '```html\n<img src="印.png">\n```', `<img alt='src="印.png"' data-src="印.png" src="印.png">`, '<img src="images">', '![絵](印.png)'].join('\n\n'))
    await ends(0, convert(join(folder, '資料.md'), join(folder, 'a.html')))
    const html = readText(folder, 'a.html')
    for (const part of ['<code>&lt;img src="..."&gt;</code>', '<code>src="印.png"</code>', ' src="印.png" を書く', `alt='src="印.png"'`, '<img src="images">']) assert.ok(html.includes(part), part)
    // 埋め込むのは、2 つの属性と、Markdown の画像の 3 か所。
    assert.equal(html.split(`="data:image/png;base64,${png}"`).length, 4)
    assert.doesNotMatch(/<pre>[\s\S]*?<\/pre>/.exec(html)[0], /base64/)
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

  testPython('文字の無い確認項目は、次の見出し・段落・表・コード・項目を取り込まない。見出しも、次の行から文字を取らない', async t => {
    const folder = temporary(t)
    let number = 0
    const html = async source => {
      const page = `${++number}.html`
      write(folder, '資料.md', source)
      await ends(0, convert(join(folder, '資料.md'), join(folder, page)))
      return readText(folder, page)
    }
    const blocks = ['## 節', '段落', '| a | b |\n|---|---|\n| c | d |', '```js\nx = 1\n```', '- 項目\n- [ ] 二つ目']
    const checks = text => ['# 題', ...blocks.flatMap(block => [`- [x] 済み\n- [ ]${text}`, block]), `- [ ]${text}\n`].join('\n\n')
    // 文字のある項目と、その文字の所だけが違う。
    const expected = (await html(checks(' 印'))).replaceAll('印</span>', '</span>')
    assert.equal(expected.split('disabled> </span>').length, blocks.length + 2)
    for (const text of [' <!-- 社内のメモ -->', ' ', '']) assert.equal(await html(checks(text)), expected, `「${text}」`)
    for (const [source, title, sections] of [
      ['# 題名\n\n## <!-- 社内のメモ -->\n目次\n\n## 節\n\n本文\n', '題名', ['', '節']],
      // 全角の空白でも、題・目次・確認項目として読む。
      ['#　題名\n\n##　目次\n\n- 節\n\n## 節\n\n- [x]　済み\n', '題名', ['節']]
    ]) {
      const page = await html(source)
      assert.ok(page.includes(`<title>${title}</title>`), source)
      assert.deepEqual([...page.matchAll(/<li><a href="#[^"]*">(.*?)<\/a>/g)].map(link => link[1]), sections, source)
      assert.equal(page.includes('checked=""> 済み</span>'), source.includes('済み'), source)
    }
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
    ['a >\u3000b{content:\u00a0c}'],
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
    write(folder, '資料.md', '# 画面 A --> 画面 B\n\n<!-- 社内のメモ -->\n\n## 章\n\n本文\n\n![印](印.png)\n')
    write(folder, '印.png', Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64'))
    await ends(0, py('convert-html/convert.py', [join(folder, '資料.md'), join(folder, '資料.html')]))
    const seen = JSON.parse((await ends(0, helper('browser.py', [browser], { css: [...sources, ...small], html: join(folder, '資料.html') }))).stdout)
    const rules = seen.rules.slice(0, sources.length)
    assert.ok(rules[0].length > 50 && rules[1].length > 50 && rules[2].length > 20, '規則を読めていない')
    assert.deepEqual(seen.rules.slice(sources.length), rules)
    assert.equal(seen.title, '画面 A --> 画面 B')
    assert.deepEqual(seen.text.split(/\s*\n\s*/).filter(Boolean), ['画面 A --> 画面 B', '章', '本文'])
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

  testPython('PDF にする間は、資料の画像・枠・スクリプトが指す先へ通信しない', { skip: skipBrowser }, async t => {
    const asked = []
    const server = createServer((request, response) => { asked.push(request.url); response.end() })
    await new Promise(done => server.listen(0, '127.0.0.1', done))
    t.after(() => server.close())
    const to = `http://127.0.0.1:${server.address().port}`
    const { folder, make } = place(t, `# 題\n\n![絵](${to}/image)\n\n<iframe src="${to}/frame"></iframe>\n\n<script>fetch("${to}/fetch"); new Image().src = "${to}/script"</script>\n`)
    // 変換した HTML には、行き先が残っている。止めているのは、PDF にする側。
    await ends(0, py('convert-html/convert.py', ['日本語 仕様.md', 'x.html'], { cwd: folder }))
    for (const path of ['image', 'frame', 'fetch', 'script']) assert.ok(readText(folder, 'x.html').includes(`"${to}/${path}"`), path)
    await ends(0, make('x.pdf', '--chromium', browser), /Generated:/)
    assert.deepEqual(asked, [])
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

  testPython('コメントはスライドに出ず、副題・番号・表の列がずれない。コードの中のコメントと、逃がした縦棒は残る', async t => {
    const folder = temporary(t)
    write(folder, '資料.md', [
      '# 題名 <!-- 社内のメモ -->', '<!-- 社内のメモ -->', '副題です', '## 節 <!-- 社内のメモ -->', '本文 A <!-- 社内のメモ --> の続き',
      '1. 一つ目\n<!--\n社内のメモ\n-->\n2. 二つ目', '| 式 | 意味 |\n|---|---|\n| a\\|b | 論理和 <!-- 社内 | メモ --> |\n<!-- 社内のメモ -->\n| `x|y` | コード |',
      '```html\n<!-- 見本 -->\n```', '## <!-- 社内のメモ -->', '区切りの後'
    ].join('\n\n'))
    await ends(0, make(['資料.md', 'a.pptx'], { cwd: folder }))
    await ends(0, read(['a.pptx', 'a.md'], { cwd: folder }))
    const back = readText(folder, 'a.md')
    assert.doesNotMatch(back, /社内|メモ/)
    // 表紙の副題、番号の続いた一覧、2 列のままの表、コードの中のコメント、題名の無い次のスライド。
    for (const part of ['# 題名\n\n副題です', '## 節', '本文 A の続き', '1. 一つ目\n2. 二つ目', '| 式 | 意味 |\n| --- | --- |\n| a\\|b | 論理和 |\n| x\\|y | コード |', '<!-- 見本 -->', '区切りの後']) assert.ok(back.includes(part), `${part}\n---\n${back}`)
    await ends(0, read(['a.pptx', 'x.md', '--structured-json', 'a.json', '--json-only'], { cwd: folder }))
    assert.equal(JSON.parse(readText(folder, 'a.json')).slides.length, 3)
  })

  testPython('検証は、記号を含む文・表・コードを、書かれたとおりの形で照合する。記号が落ちれば、漏れとして数える', async t => {
    const folder = temporary(t)
    write(folder, '資料.md', '# 題\n\n## 章\n\n[注] C# では A > B とする\n\n| 式 | 値 |\n|---|---|\n| C# | x[0] |\n\n```python\nvalue = items[0] * 2  # 既定の値を使う\n```\n')
    await ends(0, make(['資料.md', 'a.pptx'], { cwd: folder }))
    await ends(0, read(['a.pptx', 'a.md'], { cwd: folder }))
    const verify = async (code, file) => {
      await ends(code, py('convert-from-pptx/verify_md.py', ['a.pptx', file, '--report', `${file}.json`, '--threshold', '1'], { cwd: folder }), code ? /RESULT: FAILED/ : /RESULT: PASSED/)
      const { missing_texts: texts, missing_table_cells: cells, suspicious_md_phrases: extra } = JSON.parse(readText(folder, `${file}.json`))
      return { texts: texts.map(({ text }) => text), cells: cells.map(({ cell }) => cell), extra }
    }
    assert.deepEqual(await verify(0, 'a.md'), { texts: [], cells: [], extra: [] })
    const back = readText(folder, 'a.md')
    const lost = async (i, from, to) => {
      assert.ok(back.includes(from), from)
      write(folder, `${i}.md`, back.replace(from, to))
      return verify(1, `${i}.md`)
    }
    assert.match((await lost(1, 'C# では', 'C では')).texts.join(), /C# では/)
    assert.match((await lost(2, 'items[0]', 'items0')).texts.join(), /items\[0\]/)
    assert.deepEqual((await lost(3, 'x[0]', 'x0')).cells, ['x[0]'])
    assert.deepEqual((await lost(4, '[注]', '[注] 原本に無い説明を書き足しました。')).extra.length, 1)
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
