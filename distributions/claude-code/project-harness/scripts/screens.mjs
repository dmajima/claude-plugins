// The screens of a project: its registry, the list made from it and the links in the documents. check and
// candidates only read. Every other command shows its plan first, and writes when the same command is given again
// with --apply and the digest of that plan. The rules are in references/screen-spec.md.
import { existsSync, readFileSync, realpathSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { gitAt, openFiles, sha256, toJson, visible } from './project-files.mjs'
import { bodySha256, candidates, describe, existsOf, finding, ignoredBy, inputsOf, inspect, limits, look, lostOf, openLook, reasonOf, specsWithSection, textOf } from './screens/inspect.mjs'
import { bodyOf, findSection, foreignLines, idsIn, indexBody, indexRow, screenBody, specBody, withParentEntry, withSection } from './screens/links.mjs'
import { Invalid, Newer, checkResources, indexFile, isWhole, maxRegistry, maxScreens, parentFile, parseRegistry, pathsOf, refs, registryFile, renderRegistry, sameName, templates, validId, validSpec } from './screens/registry.mjs'
import { checkBaseline, parseState, specVersion, stateFile } from './sync-state.mjs'

class Usage extends Error {}
const usage = (ok, reason) => { if (!ok) throw new Usage(reason) }
const check = (ok, reason) => { if (!ok) throw new Invalid(reason) }

// What each command takes besides --root. The commands that write also take --apply with --expect.
const commands = {
  check: ['screen', 'full', 'lines'], candidates: [], register: ['screen', 'link'], unregister: ['screen'], refresh: ['screen', 'link'],
  record: ['screen', 'link', 'mock', 'inputs', 'capture', 'task', 'entry', 'reviewed', 'clear']
}
const text = ['root', 'expect', 'inputs', 'task', 'entry']
const flags = ['apply', 'full', 'lines', 'link', 'mock', 'capture', 'reviewed', 'clear']
const digest = value => /^[0-9a-f]{64}$/.test(value ?? '')
// Two commands that write at once would undo each other. The place is the plugin's own, and Git ignores it.
const lock = '.agent/.local/plugins/project-harness/screens.lock'
const taskName = /^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u

function read() {
  let parsed
  try {
    parsed = parseArgs({ allowPositionals: true, tokens: true, options: { screen: { type: 'string', multiple: true },
      ...Object.fromEntries([...text.map(key => [key, { type: 'string' }]), ...flags.map(key => [key, { type: 'boolean' }])]) } })
  } catch { throw new Usage('引数を読めない') }
  const { values, positionals, tokens } = parsed
  const [command] = positionals
  usage(positionals.length === 1 && Object.hasOwn(commands, command), 'コマンドは ' + Object.keys(commands).join('・') + ' のどれか 1 つ')
  const writes = !['check', 'candidates'].includes(command)
  const allowed = ['root', ...commands[command], ...(writes ? ['apply', 'expect'] : [])]
  for (const key of Object.keys(values)) usage(allowed.includes(key), command + ' では --' + key + ' を使えない')
  const given = tokens.filter(token => token.kind === 'option').map(token => token.name)
  for (const name of new Set(given)) usage(name === 'screen' || given.filter(other => other === name).length === 1, '--' + name + ' が重複している')
  usage(values.root?.trim() && !/[\0\r\n]/.test(values.root), '--root で案件の Git ルートを指定する')
  usage(Boolean(values.apply) === (values.expect !== undefined), '適用するときは、プレビューの plan を --expect に指定して --apply を付ける')
  usage(values.expect === undefined || digest(values.expect), '--expect はプレビューの plan（64 桁の 16 進数）')
  return { command, writes, ...values, screens: values.screen ?? [] }
}

const ids = args => {
  for (const id of args.screens) usage(validId(id), '画面 ID ' + JSON.stringify(id.slice(0, 80)) + ' を使えない')
  usage(new Set(args.screens).size === args.screens.length, '--screen が重複している')
  return args.screens
}

// The registry as it is, or an empty one when the project has none yet.
function current(files) {
  const found = look(files, registryFile, maxRegistry)
  if (found.missing) return { text: null, screens: [] }
  const body = textOf(found)
  check(body !== undefined, '台帳を読めない（' + found.problem + '）: ' + registryFile)
  try { return { text: body, screens: parseRegistry(body).screens } } catch (error) {
    throw new Invalid(error instanceof Newer ? error.message + ': ' + registryFile + '。プラグインを更新する。台帳を戻したり書き換えたりしない' :
      '台帳を読めない（' + reasonOf(error) + '）: ' + registryFile + '。Git の履歴から直前の内容を確認してから戻す')
  }
}

function document(files, path, name, limit = limits.text) {
  const found = look(files, path, limit)
  check(!found.missing, name + 'がない: ' + path)
  const body = textOf(found)
  check(body !== undefined, name + 'を使えない（' + found.problem + '）: ' + path)
  check(body.trim(), name + 'が空: ' + path)
  return body
}

// What the command changes in the registry. notes go into the answer.
function edit(args, files, { text: known, screens }, notes) {
  const next = structuredClone(screens)
  const of = id => {
    const entry = next.find(item => item.id === id)
    check(entry, '画面 ' + id + ' は台帳に登録されていない')
    return entry
  }
  if (args.command === 'register') {
    usage(args.screens.length, '--screen <画面 ID>=<主仕様> で画面を指定する')
    const wanted = args.screens.map(item => {
      const at = item.indexOf('=')
      const [id, spec] = [item.slice(0, at), item.slice(at + 1)]
      usage(at > 0 && validId(id), '画面 ID を使えない: ' + JSON.stringify(item.slice(0, 120)))
      usage(validSpec(spec), '主仕様は .agent/references/ からの specs/<機能>.md か specs/<パッケージ>/<機能>.md で指定する: ' + JSON.stringify(spec.slice(0, 120)))
      return { id, spec }
    })
    for (const [i, { id }] of wanted.entries()) {
      const twin = wanted.slice(0, i).find(other => sameName(other.id, id))?.id
      usage(twin === undefined, twin === id ? '--screen が重複している: ' + id : '画面 ID ' + twin + ' と ' + id + ' は大文字と小文字だけが違う')
    }
    for (const { id, spec } of wanted) {
      const other = next.find(entry => sameName(entry.id, id))
      check(!other || other.id === id, '画面 ID ' + id + ' は、登録済みの ' + other?.id + ' と大文字と小文字だけが違う')
      check(!other || other.spec === spec, id + ' は ' + other?.spec + ' に登録済み。主仕様を変えるなら、unregister を確認してから行い、登録し直す')
      document(files, refs + spec, '主仕様')
      document(files, pathsOf(id).screen, '画面設計書')
      if (!other) next.push({ id, spec, mock: null, capture: null })
    }
    check(next.length <= maxScreens, '登録できる画面は ' + maxScreens + ' 件まで。何も変えていない')
    return { next, touched: wanted.map(item => item.id) }
  }
  const touched = ids(args)
  if (args.command === 'refresh') {
    usage(Boolean(args.link) === touched.length > 0, '設計書のリンクも直すときは、--link と --screen を一緒に指定する')
    check(known, '台帳がない。画面を登録するときは register を使う')
    touched.forEach(of)
    return { next, touched }
  }
  usage(touched.length > 0, '--screen で画面を指定する')
  if (args.command === 'unregister') {
    touched.forEach(of)
    return { next: next.filter(entry => !touched.includes(entry.id)), touched }
  }
  usage(touched.length === 1, 'record は 1 画面ずつ行う')
  usage(Boolean(args.mock) !== Boolean(args.capture), '--mock か --capture のどちらかを指定する')
  const taking = args.task !== undefined || args.entry !== undefined
  if (args.clear) usage(!taking && !args.reviewed && args.inputs === undefined, '--clear は、--inputs・--task・--entry・--reviewed と一緒に使えない')
  else if (args.mock) {
    usage(!taking && !args.reviewed, '--task・--entry・--reviewed は --capture で使う')
    usage(digest(args.inputs), '--inputs に、着手前の check が返した inputs の値を指定する')
  } else {
    usage(args.inputs === undefined, '--inputs は --mock で使う')
    usage(!args.reviewed || !taking, '--reviewed と、--task・--entry は一緒に使えない')
    usage(args.reviewed || (taskName.test(args.task ?? '') && !args.task.endsWith('.') && digest(args.entry)),
      '--task に作業 ID、--entry に撮影の要約の recordSha256 を指定する（人が確認した画像は --reviewed）')
  }
  const entry = of(touched[0])
  if (args.clear) {
    // Only this record goes. The files and the other record stay as they are.
    entry[args.mock ? 'mock' : 'capture'] = null
    return { next, touched }
  }
  const now = openLook(files)(entry)
  const paths = pathsOf(entry.id)
  const file = (kind, name, path) => {
    check(!now[kind].missing, name + 'がない: ' + path)
    check(now[kind].data, name + 'を使えない（' + now[kind].problem + '）: ' + path)
  }
  file('html', 'モック', paths.html)
  check(textOf(now.html)?.trim(), 'モックが空か UTF-8 でない: ' + paths.html)
  if (args.mock) {
    file('spec', '主仕様', refs + entry.spec)
    file('screen', '画面設計書', paths.screen)
    for (const kind of ['tokens', 'layout']) check(!now[kind].problem, '共通雛形を使えない（' + now[kind].problem + '）')
    check(args.inputs === inputsOf(entry.id, now), '着手前に控えた入力と、今の主仕様・画面設計書・共通雛形が違う。変更を確認してから、check で inputs を取り直す')
    entry.mock = { specSha256: now.spec.sha256, specBodySha256: bodySha256(now.spec, 'spec'), screenSha256: now.screen.sha256,
      screenBodySha256: bodySha256(now.screen, 'screen'), tokensSha256: now.tokens.sha256 ?? null,
      layoutSha256: now.layout.sha256 ?? null, htmlSha256: now.html.sha256 }
    return { next, touched, used: entry.mock }
  }
  file('png', '画像', paths.png)
  if (args.reviewed) {
    // Without a rendering nobody knows which files it used. The ones of the last record are taken as they are now.
    const last = entry.capture && isWhole('capture', entry.capture) && entry.capture.resources?.map(({ path }) => ({ path, sha256: now.resource(path).sha256 }))
    entry.capture = { htmlSha256: now.html.sha256, pngSha256: now.png.sha256, resources: last && last.every(item => item.sha256) ? last : null }
    return { next, touched, used: entry.capture }
  }
  const log = '.agent/.local/work/' + args.task + '/capture-log.jsonl'
  const line = document(files, log, '撮影の記録', limits.png).split(/\r?\n/).find(row => sha256(row) === args.entry)
  check(line, '撮影の記録に、指定した行がない: ' + log)
  const taken = JSON.parse(line)
  check(taken?.screen === entry.id, '指定した行は、別の画面の撮影の記録')
  check(['written', 'unchanged'].includes(taken.result), '画像を書いていない撮影は記録しない（結果は ' + String(taken.result).slice(0, 20) + '）')
  check(taken.pngSha256 === now.png.sha256, '撮影のあとに画像が変わっている。画像を確認してから、撮り直すか --reviewed で記録する')
  // An approved image without the record of its rendering stays unverified. Nothing is guessed from the present files.
  if (!['current', 'changed'].includes(taken.inputs) || !digest(taken.mockSha256) || !Array.isArray(taken.resources)) {
    entry.capture = null
    notes.push({ code: 'capture-unverified', paths: [paths.png], message: '画像未照合（撮影時の入力の記録がない）', next: '撮り直すか、モックと画像の対応を確認してから record --capture --reviewed で記録する' })
  } else {
    // The names come from the project. One that the registry could not hold stops the command before it writes.
    try { checkResources(taken.resources, entry.id, 'resources') } catch (error) {
      throw new Invalid('撮影の記録を台帳に書けない（' + reasonOf(error) + '）。何も記録していない')
    }
    entry.capture = { htmlSha256: taken.mockSha256, pngSha256: taken.pngSha256, resources: taken.resources }
  }
  return { next, touched, used: [args.entry, entry.capture] }
}

// Every file that the command would change, in the order of writing: the documents, the lists, the registry and
// last the version of the harness. A stop in between leaves nothing that claims to be done.
function plan(args, files) {
  const state = files.read(stateFile)
  const before = current(files)
  const notes = []
  const { next, touched, used } = edit(args, files, before, notes)
  const changes = new Map()
  const change = (path, old, body) => { if (old !== body) changes.set(path, { old, body }) }
  // A section that this plugin writes into a document must not make the mock look out of date, as long as the
  // document said right before what was recorded. Any other difference stays as it is.
  const follow = (name, kind, old, body, entries) => {
    if (old === body) return
    const said = sha256(bodyOf(old, kind))
    for (const { mock } of entries) if (mock && isWhole('mock', mock) && [mock[name + 'Sha256'] === sha256(old), mock[name + 'BodySha256'] === said].includes(true)) {
      mock[name + 'Sha256'] = sha256(body)
      mock[name + 'BodySha256'] = sha256(bodyOf(body, kind))
      delete mock.valuesSha256 // Worked out anew when it is written.
    }
  }
  const lookAt = openLook(files)
  const now = new Map(next.map(entry => [entry.id, lookAt(entry)]))
  if (args.link) for (const entry of next.filter(item => touched.includes(item.id))) {
    const path = pathsOf(entry.id).screen
    const old = document(files, path, '画面設計書')
    // The section is written anew as a whole, so nothing of the user's may be in it.
    check(!section(path, () => foreignLines(old)).length, '画面設計書の管理欄に、プラグインが書いた行以外の記述がある。目印の外へ移してからやり直す: ' + path)
    const body = section(path, () => withSection(old, 'links', screenBody(entry.id, old, existsOf(now.get(entry.id)))))
    change(path, old, body)
    follow('screen', 'links', old, body, [entry])
  }
  for (const spec of [...new Set([...before.screens, ...next].map(entry => entry.spec).concat(specsWithSection(files)))].sort()) {
    const path = refs + spec
    const old = textOf(look(files, path, limits.text))
    if (old === undefined) continue // Reported by the check; the other documents can still be put in order.
    const entries = next.filter(entry => entry.spec === spec)
    const body = section(path, () => withSection(old, 'screens', specBody(spec, entries.map(entry => entry.id).sort(), id => Boolean(now.get(id).screen.data))))
    change(path, old, body)
    follow('spec', 'screens', old, body, entries)
  }
  const index = files.read(indexFile, limits.text)
  // A list whose registry is gone is taken up again, and the screens that it loses by this are named.
  const listed = before.text === null && index !== null ? section(indexFile, () => findSection(index, 'screens')) : undefined
  const lost = idsIn(listed?.body ?? []).filter(id => !next.some(entry => entry.id === id))
  if (lost.length) notes.push({ code: 'registry-missing', paths: [indexFile], message: '画面一覧にある ' + lost.join('、') + ' は台帳にないので、表から外れる',
    next: '残す画面なら、台帳を Git の履歴から戻すか、一緒に register する' })
  const rows = next.toSorted((a, b) => a.id < b.id ? -1 : 1).map(entry =>
    indexRow(entry, existsOf(now.get(entry.id)), lostOf(entry, now.get(entry.id))))
  change(indexFile, index, section(indexFile, () => withSection(index ??
    readFileSync(new URL('../references/templates/screen-index.md', import.meta.url), 'utf8').replaceAll('\r\n', '\n'), 'screens', indexBody(rows))))
  const parent = document(files, parentFile, '文書の索引')
  change(parentFile, parent, withParentEntry(parent))
  const registry = renderRegistry({ screens: next })
  check(Buffer.byteLength(registry) <= maxRegistry, '台帳が大きくなりすぎる。何も変えていない')
  // A file that says the same stays as it is, whatever a formatter or a checkout made of it, and one that changes keeps
  // its line ends.
  const same = before.text !== null && renderRegistry(before) === registry
  change(registryFile, before.text, same ? before.text : before.text?.includes('\r\n') ? registry.replaceAll('\n', '\r\n') : registry)
  // Only the version changes, and only here: the baseline, the dates and the threshold belong to the product.
  const raised = state.replace(/("harness_spec_version"\s*:\s*")2\.0(")/g, (_, a, b) => a + specVersion + b)
  check(parseState(raised).version === specVersion, '構成仕様の版だけを書き換えられない: ' + stateFile)
  change(stateFile, state, raised)
  const digests = [...changes].map(([path, { old, body }]) => ({ path, action: old === null ? 'create' : 'update',
    before: old === null ? null : sha256(old), after: sha256(body), ...lineChanges(old ?? '', body) }))
  // The plan stands for all that was shown: the command, the files that it read for its screens and each change.
  const seen = touched.toSorted().map(id => [id, ...['spec', 'screen', 'html', 'png', 'tokens', 'layout'].map(kind => now.get(id)?.[kind].sha256 ?? null)])
  return { changes, files: digests, touched: touched.toSorted(), notes, plan: sha256(JSON.stringify(
    [args.command, args.screens, flags.filter(flag => flag !== 'apply' && args[flag]), used ?? null, seen, digests.map(item => [item.path, item.before, item.after])])) }
}
function section(path, make) {
  try { return make() } catch (error) { throw error instanceof Invalid ? new Invalid(error.message + ': ' + path) : error }
}

// The lines that a change takes away and adds. All of them are written by this plugin.
function lineChanges(old, body) {
  const [a, b] = [old, body].map(value => value.split(/\r?\n/))
  let start = 0
  while (start < a.length && start < b.length && a[start] === b[start]) start++
  let end = 0
  while (end < a.length - start && end < b.length - start && a.at(-1 - end) === b.at(-1 - end)) end++
  return { removed: a.slice(start, a.length - end), added: b.slice(start, b.length - end) }
}

function write(files, { changes, files: planned }) {
  const paths = planned.map(item => item.path)
  let done = 0
  try {
    for (const [path, { old, body }] of changes) {
      files.replace(path, old, body, false)
      done++
    }
  } catch (error) {
    const reason = String(error.message).startsWith('Concurrent edit') || error.code === 'EEXIST' ? 'ほかの更新と競合' :
      error.code ? '書けない（' + error.code + '）' : reasonOf(error)
    throw new Invalid('途中で止まった（' + reason + '）。\n' +
      '書いたファイル: ' + (paths.slice(0, done).join('、') || 'なし') + '\n書いていないファイル: ' + paths.slice(done).join('、') + '\n' +
      '再開: 変更を確認してから、同じコマンドを --apply なしで実行し、出た plan で適用し直す。記録は最後に書くので、終わっていないものが済んだことにはならない')
  }
}

function run(args) {
  let root = resolve(args.root)
  try { root = args.writes ? root : realpathSync.native(root) } catch { throw new Invalid('案件のフォルダがない') }
  const git = gitAt(root)
  const files = openFiles(root)
  let top
  const isTop = () => {
    try { top = realpathSync.native(git('rev-parse', '--show-toplevel')) } catch {}
    return top === root
  }
  const notTop = '--root は Git の作業ツリーのルートを指定する'
  // A folder below the root would pass for a project without screens. One without a repository is read as it is.
  if (!args.writes && !existsSync(join(root, '.agent'))) check(isTop() || !top, notTop)
  if (args.command === 'candidates') {
    const { managed } = inspect(files)
    let registered = null
    try { registered = current(files).screens.map(entry => entry.id) } catch {}
    return { managed, ...candidates(files, registered) }
  }
  if (args.command === 'check') {
    const wanted = ids(args)
    const found = inspect(files, { ids: wanted.length ? wanted : undefined, full: args.full, ignored: ignoredBy(git) })
    const known = found.screens.map(screen => screen.id)
    if (!found.errors.some(error => ['registry-missing', 'registry-invalid', 'registry-newer'].includes(error.code))) {
      for (const id of wanted) check(known.includes(id), '画面 ' + id + ' は台帳に登録されていない')
    }
    return found
  }
  let real
  try { real = realpathSync.native(root) } catch { throw new Invalid('案件のフォルダがない') }
  check(real === root, '--root にリンクか別名のパスは使えない')
  check(isTop(), top ? notTop : 'Git のリポジトリでない')
  const state = files.read(stateFile)
  check(state !== null, 'ハーネスの同期状態がない: ' + stateFile + '。先にハーネスを用意する（初回コミットを保留しているときは、そのあとで行う）')
  // An unknown version or a broken baseline stops the command before any change.
  const { baseline } = parseState(state)
  const ready = () => {
    // The plan looks at every path first: Git gives an error of its own for one that lies behind a symbolic link.
    const made = plan(args, files)
    const { status } = git.ask('', 'check-ignore', '--no-index', '--', registryFile, indexFile)
    check(status !== 0, '台帳と画面一覧を Git で共有できない（無視されている）。除外規則を確認する（自動では変更しない）')
    check(status === 1, '台帳と画面一覧が Git で無視されていないかを確かめられない')
    // The baseline is the product's. Only a change of the version asks for one that HEAD reaches.
    if (made.changes.has(stateFile)) checkBaseline(git, baseline, git('rev-parse', '--verify', 'HEAD^{commit}'))
    // What is recorded here and never committed would be missing everywhere else.
    if (['register', 'record'].includes(args.command) && !args.clear) {
      const kept = made.touched.flatMap(id => Object.values(pathsOf(id))).filter(path => files.stat(path))
      const hidden = kept.length ? ignoredBy(git)(kept) : []
      if (hidden?.length) {
        const { level, ...note } = finding('ignored', hidden)
        made.notes.push(note)
      }
    }
    return made
  }
  const answer = (mode, made) => ({ mode, command: args.command, plan: made.plan, files: made.files, screens: made.touched,
    ...(made.notes.length && { notes: made.notes }) })
  if (!args.apply) return answer('preview', ready())
  const apply = () => {
    const made = ready()
    check(args.expect === made.plan, 'プレビューのあとで内容が変わった。もう一度プレビューして確認する')
    write(files, made)
    return answer('apply', made)
  }
  // What stops a preview stops here as well, before a lock is put anywhere.
  ready()
  const stuck = () => console.error(lock + ' を消せなかった。残っていると次の更新が止まるので、ほかに動いている操作がないことを確かめてから消す')
  try { return files.exclusive(lock, apply, stuck) } catch (error) {
    throw String(error.message).startsWith('Locked: ') ? new Invalid('ほかの更新が進行中（' + lock + '）。何も変えていない。終わるのを待ってからプレビューし直す。' +
      '動いているものがないのに残っている場合は、確認してからこのファイルを消す') : error
  }
}

// One line for each finding, for validate_harness.sh: the level, a tab and the text. FILE names a document, a mock or a
// template that is shared with the registry; one that cannot be read is left out, and one that is not there may be named.
const unread = ['screen-missing', 'mock-missing', 'mock-lost', 'unsafe-path']
function* lines({ managed, errors, screens, notes }) {
  if (!managed) return yield 'OK\t画面の台帳なし'
  for (const { id, findings } of screens) {
    const { screen, html } = pathsOf(id)
    const without = findings.flatMap(({ code, paths }) => unread.includes(code) ? paths : [])
    for (const path of [screen, html]) if (!without.includes(path)) yield 'FILE\t' + path
  }
  const blocked = screens.flatMap(({ findings }) => findings.flatMap(({ code, paths }) => code === 'unsafe-path' ? paths : []))
  if (screens.length) for (const path of Object.values(templates)) if (!blocked.includes(path)) yield 'FILE\t' + path
  for (const item of errors) yield 'NG\t' + describe(item)
  for (const { id, findings } of screens) for (const item of findings) if (item.level !== 'error') yield '--\t' + describe({ ...item, screen: id })
  for (const item of notes) yield '--\t' + describe(item)
  if (!errors.length) yield 'OK\t画面 ' + screens.length + ' 件の台帳・画面一覧・リンクに不整合なし'
}

let args
try {
  args = read()
  const result = run(args)
  if (args.lines) for (const line of lines(result)) console.log(line)
  else console.log(toJson(result))
  if (result.ok === false) {
    if (!args.lines) for (const error of result.errors) console.error(describe(error))
    process.exitCode = 1
  }
} catch (error) {
  // Any other message could quote a document. The ones below name a path, or say what Git or the baseline lacks.
  const known = /^(?:Unexpected link|Expected a regular file|File too large|Invalid (?:path|sync|threshold)|Review harness version|Unreachable baseline|Command failed: git )/
  const message = error instanceof Usage || error instanceof Invalid || known.test(error?.message) ? error.message : '処理できない（' + (error?.code ?? error?.name) + '）'
  console.error(visible(message))
  process.exitCode = error instanceof Usage ? 2 : 1
}
