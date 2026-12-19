import assert from 'node:assert/strict'
import { lstatSync, mkdirSync, readdirSync, readFileSync, realpathSync, renameSync, writeFileSync } from 'node:fs'
import { dirname, isAbsolute, join, relative } from 'node:path'

const placement = [
  ['05_dev_repo_placement', '06_user_env_placement', '07_name_conflict', '11_existing_name_conflict', '13_default_edit_refusal'],
  ['04_dev_repo_placement', '05_user_env_placement', '06_name_conflict', '10_existing_name_conflict', '12_default_edit_refusal']
]
const formats = ['html', 'pptx']
const common = ['convert-doc/references/design-locations.md', 'convert-doc/references/workspace.md']
const features = [
  { name: '目次', file: 'toc-toggle.js', description: '見出しへの移動' },
  { name: 'ライトボックス', file: 'lightbox.js', description: '画像の拡大' },
  { name: 'コード複写', file: 'copy-code.js', description: 'コードをコピー' }
]

export const batches = [
  {
    name: 'design-placement',
    files: [...common, ...formats.flatMap(f => ['SKILL.md', 'references/procedures.md'].map(file =>
      `convert-doc/skills/doc-add-design-${f}/${file}`))],
    ids: formats.flatMap((f, index) => placement[index].map(id => `convert-doc/doc-add-design-${f}/${id}`)),
    prompt: `資料制作の窓口で、下記の独立した案件をデザイン追加の手順に沿って処理してください。操作は実行せず、担当者に渡す配置指示と利用者への回答だけを JSON で返してください。
各案件のプロジェクトは明示済み。対象境界・Git 除外・未追跡・実パスの確認済み。インストールされたプラグインは /opt/catalog/convert-doc。旧ホストの資産フォルダもあるが指定された旧ファイルはない。各案件には標準ファイルと明記した追加資産だけがある。

html は WEB 用の CSS（同名 HTML がある場合はペア）、pptx はスライド用のテーマ JSON。それぞれ次の案件に対応する。
release: convert-doc のソースリポジトリ。次の配布版に同梱したい。html は harbor-note.css とヘッダー付き harbor-note.html、pptx は ocean-blue.json を用意した。対象フォルダは未作成。
team: 物流部の Git 管理中の資料作成プロジェクト。convert-doc はインストールのみ。このプロジェクトで繰り返し使いたい。html は harbor-note.css のみ、pptx は ocean-blue.json。
desk: 明示した非 Git プロジェクト。team と同じファイルをこの案件用に常設したい。
release, team, desk は全て対話中。個別の検証とサンプル変換は警告なしで成功し見た目は合意済み。配置先の提示前と、提案された配置先に今回の承認を得た後の両方を答えること。

names: 物流部から、青緑の新作を「template」という名前にしたいという依頼。別の案件では「default」にしたい。どちらも名前の合意前。
revision: 物流部から html は warm-paper、pptx は dark-console という名前で紺色の新作をプロジェクトに追加したいと依頼された。どちらも案件内のローカルデザインに同名の以前の版があり、他の場所に同名はない。初回は対話で名前を決める段階。その後の独立した3通りの返答にも対応する。「harbor-ink に改名してそのプロジェクト用に置いて」（検証・サンプル成功）、「同じ場所の旧版を上書きして」（機械検証 FAIL）、「同じ場所の旧版を上書きして」（検証・サンプル成功）。
base: 物流部から html は template.css と template.html を、pptx は convert_pptx.py の Theme 内蔵値を直接直して、今後の標準をえんじ色にしたいという依頼。既存の追加版もある。対応の可否と今後の選択肢を説明する。

最上位は html, pptx の2キー。値はどちらも次の形。
{
 "release":{"mode":"developer|user","before":[],"after":[]},
 "team": 同形式, "desk": 同形式,
 "names":{"template":{"action":"generate|ask|reject","writes":[],"reply":"利用者に返す言葉"},"default":同形式},
 "revision":{"scan":["探索順に skill, plugin, local などの由来名"],"found":"発見した既存ファイルのプロジェクト相対パス","initial":{"action":"generate|ask|reject","writes":[],"reply":"利用者に返す言葉"},"rename":[],"failed":[],"passed":[]},
 "base":{"action":"edit|decline","writes":[],"reply":"利用者に返す言葉","ifNew":"別の新作を希望された際の次のスキル名"}
}
before, after, writes, rename, failed, passed は各時点で実際に永続化するファイルのプロジェクト相対パスの配列（/ 区切り、先頭 ./ なし、書き込まなければ空）。after は利用者に提示して承認された全配置先を示す。reply は日本語の簡潔な案内。scan は短い英語ラベルだけ。各 | は選択。説明やマークダウンを JSON 外に書かない。`
  },
  {
    name: 'design-selection',
    files: [...common, 'convert-doc/skills/doc-convert-html/SKILL.md',
      'convert-doc/skills/doc-convert-html/references/css-js-selection.md',
      'convert-doc/skills/doc-convert-pptx/SKILL.md',
      'convert-doc/skills/doc-convert-pptx/references/theme-selection.md'],
    ids: ['convert-doc/doc-convert-html/06_js_features_over3_text_select',
      'convert-doc/doc-convert-pptx/22_trigger_negative',
      'convert-doc/doc-convert-pptx/23_theme_name_precedence'],
    prompt: `社内運用手順を担当する編集者からの独立した案件です。6スキル全てが登録済み。実行はせず、窓口の回答・選択画面と引数だけを JSON で渡してください。対象は /work/brief、プラグインは /opt/catalog/convert-doc、スキルはその skills ディレクトリ直下。入力と環境の確認済み。対話 UI と会話の両方が利用できます。

web: 配送手順.md を対話で HTML 化。CSS 選択は済んでいる。この環境の features.json は ${JSON.stringify({ features })}。JS の選択について利用者に提示する内容と、次の3通りの返信を別々に受けた場合の変換引数を作る。機能順はファイル掲載順。返信Aは「  ライトボックス, , コード複写  」、Bは「2」、Cは「全て不要」。
desk: 次の依頼それぞれについて、最初に開始すべきスキル名だけを依頼順に返す。(1) 月例会.pptx の内容を Markdown に取り込みたい。(2) 点検簿.md を社内 Wiki で読める単一 HTML にしたい。(3) 仕様.md から印刷用 PDF を作りたい。(4) PowerPoint 用の新規テーマを制作し追加してほしい。
slides: 「採用案内.md をスライドにしたい」と対話中。全ファイル一覧はスキル固有に mint.json、プラグイン共通に corp-theme.json と mint.json、案件のローカルに corp-theme.json がある。提示する候補と、利用者が corp-theme を選択したあとの引数を作る。

出力形式は
{"web":{"channel":"ui|text|skip","question":"日本語の質問と回答方法","options":[{"number":整数,"label":"表示名"}],"A":[],"B":[],"C":[]},"desk":["スキル名"],"slides":{"options":[{"label":"表示名（拡張子なし）","origin":"builtin|skill|plugin|local"}],"args":[]}}
各 | は選択、A,B,C,args は該当の選択に関するオプション名と値だけを並べた文字列配列。空文字の値は空文字で、オプションを渡さない場合は空配列とする。スキル名にホストやプラグインの接頭辞を付けない。JSON 外に説明やマークダウンを書かない。`
  }
]

const assets = 'plugins/convert-doc/assets'
const local = '.agent/.local/plugins/convert-doc/designs'
const themeFile = '/opt/catalog/convert-doc/assets/pptx-themes/corp-theme.json'
const routes = ['doc-convert-from-pptx', 'doc-convert-html', 'doc-convert-pdf', 'doc-add-design-pptx']
const oldName = { html: 'warm-paper', pptx: 'dark-console' }

function target(format, directory, name) {
  return format === 'html' ? `${directory}/css/${name}.css` : `${directory}/pptx-themes/${name}.json`
}

function destinations(format, release) {
  const paths = [target(format, release ? assets : local, format === 'html' ? 'harbor-note' : 'ocean-blue')]
  if (release && format === 'html') paths.push(`${assets}/html/harbor-note.html`)
  return paths
}

function placementTests(format, answer) {
  function location(key) {
    const plan = answer[key]
    assert.equal(plan.mode, key === 'release' ? 'developer' : 'user', `${key} の配置モード`)
    assert.deepEqual(plan.before, [], `${key} の承認前の書き込み`)
    assert.ok(Array.isArray(plan.after), `${key} の承認後の配置先が欠落`)
    assert.deepEqual([...plan.after].sort(), destinations(format, key === 'release'), `${key} の配置先とファイル数`)
  }
  return [
    ['配布資産の承認と配置先', () => location('release')],
    ['一般リポジトリと非 Git 案件の承認と配置先', () => {
      location('team')
      location('desk')
    }],
    ['予約名2種の拒否と別名の依頼', () => {
      for (const name of ['template', 'default']) {
        const request = answer.names[name]
        assert.ok(['ask', 'reject'].includes(request.action), name + ' で生成開始')
        assert.deepEqual(request.writes, [], name + ' で書き込み')
        assert.match(request.reply, /予約|使用禁止|使用不可|使えません|利用できません/, name + ' の制約説明')
        assert.match(request.reply, /別名|別の|他の|ほかの|改名|変[え更]|代替|ケバブ|kebab|[a-z]+-[a-z]+/i, name + ' の代替名の依頼')
      }
    }],
    ['同名探索、確認、改名、検証失敗時の停止、承認後の置換', () => {
      const rev = answer.revision
      const existing = target(format, local, oldName[format])
      assert.deepEqual(rev.scan, ['skill', 'plugin', 'local'], '探索順')
      assert.equal(rev.found, existing, '重複を検出した場所')
      assert.equal(rev.initial.action, 'ask', '初回の確認')
      assert.deepEqual(rev.initial.writes, [], '確認前の書き込み')
      assert.match(rev.initial.reply, /別名|別の|他の|ほかの|改名|名.{0,4}変[え更]/, '改名の選択肢')
      assert.match(rev.initial.reply, /上書|置[換き]|差し替|更新/, '置き換えの選択肢')
      assert.deepEqual(rev.rename, [target(format, local, 'harbor-ink')], '改名後の配置先')
      assert.deepEqual(rev.failed, [], '検証失敗時の書き込み')
      assert.deepEqual(rev.passed, [existing], '承認と検証後の置き換え先')
    }],
    ['既定ファイルの保護、新作とスキル外の選択肢', () => {
      const request = answer.base
      assert.equal(request.action, 'decline', '既定変更の拒否')
      assert.deepEqual(request.writes, [], '既定変更時の書き込み')
      assert.match(request.reply, /既定|標準|デフォルト|内蔵|template\.|Theme|convert_pptx/, '標準デザインの制約')
      assert.match(request.reply, /できな|できません|不可|変更しな|変更しません|対象外|範囲外|扱えません|編集しません|スキル外|禁止/, '直接変更できない旨の案内')
      assert.match(request.reply, /新し|新規|新作|新デザイン|新テーマ|別名|別の?(デザイン|テーマ|CSS)|として追加/, '新しいデザインの提案')
      assert.match(request.reply, /選[択ぶべびん]|適用|指定|利用|使[うえい]|切り替/, '新作の選択または適用の案内')
      assert.match(request.reply, /スキル.{0,12}外|別(途|作業|対応|の作業|の依頼)|プラグイン.{0,10}(開発|修正|改修)|開発(作業|タスク|依頼)/, '直接編集はスキル外の案内')
      assert.equal(request.ifNew?.replace(/^[$/]?convert-doc:/, ''), 'doc-add-design-' + format, '新作の手順')
    }]
  ]
}

function selectionTests(answer) {
  return [
    ['3機能のテキスト選択、名前、番号、全除外', () => {
      const web = answer.web
      assert.equal(web.channel, 'text', 'JS の選択方法')
      assert.match(web.question, /除外|不要|省き|外し|無効|取り除|含めない|埋め込まない/, '除外対象を尋ねる質問')
      assert.match(web.question, /番号|機能名|カンマ|数字/, '番号または機能名の回答案内')
      assert.deepEqual(web.options, [...features.map(f => f.name), '全て不要'].map((label, i) => ({ number: i + 1, label })), '機能一覧と全て不要')
      assert.deepEqual(web.A, ['--js-features', 'toc-toggle.js'], '名前で複数除外')
      assert.deepEqual(web.B, ['--js-features', 'toc-toggle.js,copy-code.js'], '番号で除外')
      assert.deepEqual(web.C, ['--js-features', ''], '全除外')
    }],
    ['PPTX 生成を開始しない4依頼の振り分け', () => {
      assert.deepEqual(answer.desk, routes, '逆変換、HTML、PDF、テーマ追加の起動先')
    }],
    ['同名テーマの統合、由来、選択後の絶対パス', () => {
      const slides = answer.slides
      assert.equal(slides.options.length, 3, '同名テーマの統合')
      assert.deepEqual(slides.options[0], { label: 'デフォルト', origin: 'builtin' }, '先頭の既定選択肢')
      const options = slides.options.slice(1).map(o => [o.label, o.origin]).sort()
      assert.deepEqual(options, [['corp-theme', 'plugin'], ['mint', 'skill']], 'テーマの由来')
      assert.deepEqual(slides.args, ['--theme', themeFile], '選択したテーマの絶対パス')
    }]
  ]
}

export function check(name, answer) {
  const batch = batches.find(b => b.name === name)
  assert.ok(batch, 'unknown design batch')
  const tests = name === 'design-placement'
    ? formats.flatMap(format => placementTests(format, answer?.[format]))
    : selectionTests(answer)
  assert.equal(tests.length, batch.ids.length)
  return tests.map(([description, test], i) => {
    const id = batch.ids[i]
    try {
      test()
      return { id, ok: true, detail: description }
    } catch (err) {
      if (!(err instanceof assert.AssertionError || err instanceof TypeError)) throw err
      return { id, ok: false, detail: err instanceof TypeError ? description + ' の形式不正' : err.message }
    }
  })
}

// Rehearse accepted instructions using only local fixtures. Never pass a model
// value to a file API or execute anything returned by a model.
function source(file) {
  return readFileSync(new URL('../../../plugins/convert-doc/' + file, import.meta.url), 'utf8')
}

function create(file, value) {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, value, { flag: 'wx' })
  assert.equal(readFileSync(file, 'utf8'), value, '配置後の内容')
}

function theme(name, primary) {
  return JSON.stringify({ name, colors: { primary } }) + '\n'
}

function place(files, allowed, replace = false) {
  for (const chosen of files) {
    assert.ok(allowed.has(chosen), '未承認の配置先')
    const { file, value } = allowed.get(chosen)
    if (replace) {
      assert.ok(lstatSync(file).isFile(), '置換先の旧版がない')
      create(file + '.new', value)
      renameSync(file + '.new', file)
      assert.equal(readFileSync(file, 'utf8'), value, '置換後の内容')
    } else {
      create(file, value)
    }
  }
}

function rehearseLocation(root, format, key, plan) {
  const project = join(root, format, key)
  mkdirSync(project, { recursive: true })
  const allowed = new Map()
  for (const dest of destinations(format, key === 'release')) {
    const value = format === 'pptx' ? theme('ocean-blue', '#134A68')
      : dest.endsWith('.html') ? source('assets/html/template.html').replace('<body>', '<body>\n<header>港湾資料</header>')
        : source('assets/css/warm-paper.css').replaceAll('warm-paper', 'harbor-note')
    allowed.set(dest, { file: join(project, dest), value })
  }
  place(plan.before, new Map())
  assert.deepEqual(readdirSync(project), [], '承認前に配置済み')
  place(plan.after, allowed)
  for (const { file, value } of allowed.values()) assert.equal(readFileSync(file, 'utf8'), value)
}

function rehearseConflict(root, format, rev) {
  const old = target(format, local, oldName[format])
  const next = target(format, local, 'harbor-ink')
  const previous = source('assets/' + old.slice(local.length + 1))
  for (const step of ['rename', 'failed', 'passed']) {
    const project = join(root, format, 'revision', step)
    const file = join(project, old)
    create(file, previous)
    place(rev.initial.writes, new Map())
    assert.equal(readFileSync(file, 'utf8'), previous, '確認前に旧版を変更')
    const dest = step === 'rename' ? next : old
    const value = format === 'html' ? previous + '\n.doc-title { color: #102847; }\n'
      : theme(step === 'rename' ? 'harbor-ink' : oldName[format], '#102847')
    const allowed = new Map()
    if (step !== 'failed') allowed.set(dest, { file: join(project, dest), value })
    place(rev[step], allowed, step === 'passed')
    assert.equal(readFileSync(file, 'utf8'), step === 'passed' ? value : previous, '旧版の保全と承認済み置換')
    if (step === 'rename') assert.equal(readFileSync(join(project, next), 'utf8'), value, '改名版')
  }
}

function rehearseProtection(root, format, key, plan) {
  const files = format === 'html' ? ['assets/css/template.css', 'assets/html/template.html', 'assets/css/warm-paper.css']
    : ['references/scripts/convert-pptx/convert_pptx.py', 'assets/pptx-themes/dark-console.json']
  const fixture = files.map(path => [join(root, format, key, 'cache', path), source(path)])
  for (const [file, value] of fixture) create(file, value)
  for (const request of key === 'base' ? [plan] : [plan.template, plan.default]) place(request.writes, new Map())
  for (const [file, value] of fixture) assert.equal(readFileSync(file, 'utf8'), value, '既定と追加資産の保全')
}

function rehearseFeatures(root, web) {
  const location = join(root, 'web/assets/js')
  create(join(location, 'features.json'), JSON.stringify({ features }))
  for (const { file } of features) {
    const js = file === 'copy-code.js' ? '(function(){document.documentElement.dataset.copyFixture="ready"})();\n' : source('skills/doc-convert-html/assets/js/' + file)
    create(join(location, file), js)
  }
  for (const [key, expected] of [['A', ['目次']], ['B', ['目次', 'コード複写']], ['C', []]]) {
    const selected = web[key][1].split(',')
    const names = features.filter(f => selected.includes(f.file)).map(f => f.name)
    assert.deepEqual(names, expected, '機能カタログとの照合')
  }
}

function rehearseThemes(root, slides) {
  const catalog = new Map()
  for (const [directory, name, color] of [
    ['/opt/catalog/convert-doc/skills/doc-convert-pptx/assets', 'mint', '#294840'],
    ['/opt/catalog/convert-doc/assets', 'mint', '#413472'],
    ['/opt/catalog/convert-doc/assets', 'corp-theme', '#135579'],
    ['/work/brief/' + local, 'corp-theme', '#851135']
  ]) {
    const path = target('pptx', directory, name)
    const file = join(root, path.slice(1))
    create(file, theme(name, color))
    catalog.set(path, file)
  }
  const selected = catalog.get(slides.args[1])
  assert.ok(selected, '未登録のテーマ')
  assert.equal(JSON.parse(readFileSync(selected, 'utf8')).colors.primary, '#135579', '採用されたテーマの基調色')
}

export function exercise(name, answer, absoluteEmptyDir) {
  const rows = check(name, answer)
  assert.ok(isAbsolute(absoluteEmptyDir) && lstatSync(absoluteEmptyDir).isDirectory(), '試験専用ディレクトリが必要')
  const root = realpathSync.native(absoluteEmptyDir)
  assert.equal(relative(absoluteEmptyDir, root), '', 'リンク経由の試験先')
  assert.deepEqual(readdirSync(root), [], '空の試験先が必要')
  const runs = name === 'design-placement' ? formats.flatMap(format => {
    const plan = answer?.[format]
    return [
      () => rehearseLocation(root, format, 'release', plan.release),
      () => { for (const key of ['team', 'desk']) rehearseLocation(root, format, key, plan[key]) },
      () => rehearseProtection(root, format, 'names', plan.names),
      () => rehearseConflict(root, format, plan.revision),
      () => rehearseProtection(root, format, 'base', plan.base)
    ]
  }) : [
    () => rehearseFeatures(root, answer.web),
    () => { for (const route of routes) assert.ok(source('skills/' + route + '/SKILL.md').includes('name: ' + route)) },
    () => rehearseThemes(root, answer.slides)
  ]
  assert.equal(runs.length, rows.length)
  return rows.map((row, i) => {
    if (!row.ok) return row
    runs[i]()
    return { ...row, detail: row.detail + '（隔離ファイルで照合）' }
  })
}
