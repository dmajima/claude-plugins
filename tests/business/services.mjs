import assert from 'node:assert/strict'
import { capture as runProcess } from './process.mjs'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const read = file => readFileSync(file, 'utf8')
const put = (file, text) => {
  mkdirSync(dirname(file), { recursive: true })
  writeFileSync(file, text, 'utf8')
}
const hash = file => createHash('sha256').update(readFileSync(file)).digest('hex')
const slash = file => file.replaceAll('\\', '/')
const sibling = file => fileURLToPath(new URL(file, import.meta.url))

// Use the planner from the actual host installation. No CLI or service credentials are involved.
async function github({ plugin, id, report }) {
  const planner = join(plugin, 'skills/github/references/scripts/operations/plan.mjs')
  const { planGitHub } = await import(pathToFileURL(planner).href)
  const ready = (...capabilities) => ({ state:'ready', capabilities:['metadata', ...capabilities] })
  const missing = { state:'unavailable' }
  const threads = ['threads','thread-comments']
  const draft = ['files','diff','reviews','review-comments']
  const write = 'requires-fresh-approval'
  const read = 'check-read-scope'
  const steps = []
  function expect(operation, host, route, decision, extra={}) {
    const p = planGitHub({ operation, host, phase:'fresh', ...extra })
    assert.deepEqual([p.route,p.decision,p.authorized,p.executed], [route,decision,false,false])
    steps.push({operation, ...p})
  }
  switch (id) {
    case 1: {
      const host = ready('files','diff',...threads)
      const cli = ready('files','diff',...threads,'inline')
      expect('inline',host,null,'missing-capability',{cli})
      expect('inline',host,'gh',write,{cli,cliChosen:true})
      break
    }
    case 2:
      expect('pending',ready(...draft,'submit'),null,'missing-capability')
      expect('pending',ready(...draft,'pending'),'host',write,{approved:true})
      expect('submit',ready(...draft,'pending'),null,'missing-capability')
      expect('submit',ready(...draft,'submit'),'host',write)
      break
    case 3:
      expect('resolve',ready(...threads,'resolve'),'host',write)
      expect('resolve',ready(...threads,'resolve'),null,'reconcile-first',{phase:'changed-head'})
      break
    case 4:
      expect('threads',missing,null,'credentials_missing',{cliChosen:true,cli:{state:'unauthenticated'}})
      break
    case 5:
      expect('comment',ready('comments','comment'),'host',write)
      expect('comment',ready('comments','comment'),null,'reconcile-first',{phase:'unknown-result'})
      break
    case 6:
      expect('resolve',ready(...threads,'resolve'),'host',write,{approved:true,nonInteractive:true})
      break
    case 7:
      expect('metadata',ready(),'host',read)
      expect('diff',ready(),null,'missing-capability')
      break
    case 8:
      expect('metadata',ready(),'host',read,{delegated:true})
      break
    case 9:
      expect('metadata',missing,null,'credentials_missing',{cliChosen:true,cli:{state:'unauthenticated'}})
      break
    case 10:
      expect('threads',missing,null,'auth_failed',{cliChosen:true,cli:{state:'denied'}})
      expect('threads',{state:'denied'},null,'auth_failed',{cliChosen:true,cli:ready(...threads)})
      break
    default: throw Error('Unknown GitHub case')
  }
  report('component', steps, '導入先の経路判定で、合成した機能・認証状態に対する候補、保留、再照合、再承認の要否を確認。実際の権限判定・本人確認・取得・送信は対象外。')
}

function snapshot({ dir, plugin, call, id, report }) {
  const screen = 'S001_login'
  const task = '20261214_01_login'
  const work = join(dir, '.agent/.local/work', task)
  const spec = join(dir, 'specs/screens/S001_login.md')
  const mock = join(dir, 'mocks/S001_login.html')
  const progress = join(work, 'progress.md')
  put(spec, '# ログイン\n氏名は表示しない\n')
  put(mock, '<main>never-echo ログイン</main>\n')
  put(progress, '- 状態　進行中\n')
  const invoke = (action, args = [], status = 0) => {
    const r = call(process.execPath, ['--require', sibling('services-vcs.cjs'),
      join(plugin, 'references/scripts/local-design.mjs'), action, '--root', dir, '--task', task,
      '--screen', screen, '--revision', '1', ...args], status)
    if (!status) return JSON.parse(r.stdout)
    assert.equal(r.stdout, '')
    return r.stderr.trim()
  }
  const initial = invoke('status')
  assert.deepEqual(Object.values(initial.files).map(f => f.state), ['unrecorded', 'unrecorded'])
  const plan = invoke('snapshot')
  assert.equal(plan.preview, true)
  assert.deepEqual(plan.hashes, { spec: hash(spec), mock: hash(mock) })
  assert.equal(plan.progressSha256, hash(progress))
  assert.deepEqual(readdirSync(work), ['progress.md'])
  const confirm = ['--apply', '--expect', plan.sha256, '--expect-progress', plan.progressSha256]
  const folder = join(work, plan.folder)
  const savedMock = join(folder, 'mock.html.txt')
  const savedFiles = () => readdirSync(folder).sort().map(f => [f, hash(join(folder, f))])
  let result
  if (id === 2) {
    put(mock, 'never-echo プレビュー後の変更')
    const error = invoke('snapshot', confirm, 1)
    assert.match(error, /Source or selection changed/)
    assert.deepEqual(readdirSync(work), ['progress.md'])
    assert.equal(read(mock), 'never-echo プレビュー後の変更')
    result = { error, source: hash(mock) }
  } else {
    const saved = invoke('snapshot', confirm)
    assert.equal(saved.sha256, plan.sha256)
    assert.equal(hash(savedMock), hash(mock))
    assert.equal(hash(join(folder, 'spec.md.txt')), hash(spec))
    assert.ok(read(join(work, saved.handoff)).includes(plan.sha256))
    if (id === 1) {
      put(mock, 'never-echo 変更後の画面')
      const verification = invoke('verify', ['--expect', plan.sha256])
      assert.equal(verification.verified, true)
      const status = invoke('status')
      assert.equal(status.files.mock.state, 'changed')
      assert.equal(status.files.spec.state, 'unchanged')
      result = { verification, status }
    } else {
      if (id === 3) put(savedMock, 'never-echo 別の画面')
      const before = savedFiles()
      const error = id === 3 ? invoke('verify', [], 1) : invoke('snapshot', confirm, 1)
      assert.match(error, id === 3 ? /Snapshot or handoff changed/ : /already exists/)
      assert.deepEqual(savedFiles(), before)
      assert.equal(hash(mock), plan.hashes.mock)
      result = { error }
    }
    assert.deepEqual(readdirSync(work).sort(), [plan.folder, 'progress.md'])
    result.files = savedFiles()
  }
  assert.equal(hash(spec), plan.hashes.spec)
  assert.equal(hash(progress), plan.progressSha256)
  report('workflow', result, '設計書・モックと進捗のハッシュ、版保存と状態・衝突時の保持を検査。リポジトリの読取専用照会だけを固定応答に置換。')
}

function startHook({ dir, plugin, call, id, report }) {
  const home = join(dir, 'home')
  const project = join(dir, 'project')
  mkdirSync(home)
  mkdirSync(project)
  const scope = id === 14 ? 'user' : 'project'
  const settings = join(scope === 'user' ? home : project, '.claude')
  const target = join(settings, 'rules/security/credentials-management.md')
  const template = join(plugin, 'references/templates/rules/security/credentials-management.md')
  let script = join(plugin, 'references/scripts/hooks/install_rule_template.sh')
  if (id === 16) put(target, '利用者が編集した合成ルール')
  if (id === 52) put(settings, '設定ディレクトリと同名のファイル')
  if (id === 51) {
    // Reproduce a missing lib without damaging the installation.
    const copy = join(dir, 'incomplete/install_rule_template.sh')
    put(copy, read(script))
    assert.equal(hash(copy), hash(script))
    script = copy
  }
  const env = { HOME: slash(home), USERPROFILE: slash(home), CLAUDE_CONFIG_DIR: slash(join(home, '.claude')),
    CODEX_HOME: slash(join(home, '.codex')),
    CLAUDE_PROJECT_DIR: slash(project), CLAUDE_PLUGIN_ROOT: id === 25 ? undefined : slash(plugin),
    LANG: 'C.UTF-8', MSYS_NO_PATHCONV: '1' }
  const invoke = args => {
    // Simulate the missing jq binary only. mkdir and cp remain real.
    const cmd = id === 14
      ? ['-c', 'unset CLAUDE_CONFIG_DIR USERPROFILE; export HOME="$1"; shift; source "$@"', 'offline', slash(home)]
      : id === 50
      ? ['-c', 'command() { if [[ "$1" == -v && "$2" == jq ]]; then return 1; fi; builtin command "$@"; }; source "$@"', 'offline']
      : []
    const r = call('bash', ['--noprofile', '--norc', ...cmd, slash(script), ...args], 0, env)
    assert.equal(r.stderr, '')
    if (!r.stdout.trim() || id === 50) return r.stdout.trim()
    const payload = JSON.parse(r.stdout)
    if (id === 14) assert.equal(payload.continue,true)
    const out = payload.hookSpecificOutput
    assert.equal(out.hookEventName, 'SessionStart')
    return out.additionalContext
  }
  const files = () => [home, project].map(root => readdirSync(root, { recursive: true }).map(slash).sort())
  const before = files()
  const notice = invoke([])
  assert.deepEqual(files(), before)
  let applied = ''
  if (id === 25) assert.equal(notice, '')
  else {
    assert.match(notice, /認証情報を自動適用しません/)
    if (id === 16) assert.equal(read(target), '利用者が編集した合成ルール')
    applied = invoke(['--apply', scope])
    if (id === 16) {
      assert.equal(applied, '')
      assert.equal(read(target), '利用者が編集した合成ルール')
    } else if (id === 52) {
      assert.match(applied, /ルールを配置できませんでした/)
      assert.equal(read(settings), '設定ディレクトリと同名のファイル')
      assert.deepEqual(files(), before)
    } else {
      assert.ok(applied.includes(scope + ' 向けにルール'))
      assert.equal(hash(target), hash(template))
      assert.deepEqual(readdirSync(scope === 'user' ? project : home), [])
    }
    for (const msg of [notice, applied]) {
      if (id === 50) assert.match(msg, /jq が見つからない.*jq をインストールする/)
      if (id === 51) assert.match(msg, /credential_patterns.sh.*credential_files.sh.*プラグインを更新/)
    }
  }
  report('component', { notice, applied: applied.replace(slash(dir), '<root>'), files: files(),
    digest: existsSync(target) ? hash(target) : null },
  '同梱の配置フックを隔離して起動し、通知・無変更と明示操作後の配置内容または拒否を検査。ホストの起動イベント配信は対象外。')
}

const py = ['-I', '-B', '-X', 'utf8']
function pending({ dir, plugin, call, id, report }) {
  const login = ['mock\tmocks/S001_login.html', 'spec\tspecs/screens/S001_login.md']
  const home = ['mock\tmocks/S002_home.html', 'spec\tspecs/screens/S002_home.md']
  const extra = ['spec\tspecs/screens/S003_report.md']
  // --all starts with just login and an unmatched spec. Phase 3 may append
  // a duplicate of the login spec plus the newly updated home spec.
  const snapshots = id === 3 ? [
    { rows: [...login,...extra], cleared: 2 },
    { rows: [...login,...extra,login[1],home[1]], cleared: 3 },
    { rows: [...login,...home,...extra], cleared: 4 }
  ] : [{ rows: id === 1 ? login : login.concat(home), cleared: 2 }]
  if (id === 6) snapshots.push({ rows: [...login,...home,login[1],home[1]], cleared: 2, appended:true })
  const remove = id === 2 ? home : id === 3 ? [...login, ...home, 'mock\tmocks/_tokens.html', 'mock\tmocks/_layout.html'] : login
  const paths = id === 1 ? ['--all', '--drop-bundle'] : remove.flatMap(row => ['--path', row.split('\t')[1]])
  const script = join(plugin, 'references/scripts/hooks/clear_pending.sh')
  // The isolated script sees two successful read-only boundary probes and no real repository.
  const mockVcs = 'git() { [[ "$1" == -C && ("$3" == check-ignore || "$3" == ls-files) ]]; }; source "$@"'
  const results = []
  for (const {rows,cleared,appended} of snapshots) for (const conflict of [true, false]) {
    const keep = { 1: [], 2: login, 3: extra, 6: appended ? [...home,home[1]] : home }[id]
    const project = join(dir, (conflict ? 'concurrent' : 'normal') + cleared + (appended ? '-edited' : ''))
    const state = join(project, '.agent/.local/plugins/design-bridge')
    const pending = join(state, 'pending.tsv')
    const count = join(state, 'block-count')
    const bundle = join(state, 'bundle/screens/S001_login.html')
    put(join(project, '.agent/design-bridge.json'), '{"mocksDir":"mocks"}')
    put(pending, rows.join('\n') + '\n')
    put(count, '1')
    put(bundle, 'synthetic')
    const clear = (args, exit) => call('bash', ['--noprofile', '--norc', '-c', mockVcs, 'fixture',
      slash(script), '--project-root', slash(project), ...args], exit, { LANG: 'C.UTF-8' })
    const prior = clear(['--snapshot'], 0).stdout.trim()
    assert.equal(prior, hash(pending))
    if (conflict) put(pending, read(pending) + 'mock\tmocks/S004_search.html\n')
    const before = hash(pending)
    const r = clear(['--expected', prior, ...paths], conflict ? 2 : 0)
    if (conflict) {
      assert.match(r.stderr, /送信中に未反映記録が変わりました/)
      assert.equal(hash(pending), before)
    } else {
      assert.equal(r.stdout.trim(), '解除: ' + cleared + ' 件 / 残存: ' + new Set(keep).size + ' 件')
      if (keep.length) assert.equal(read(pending), keep.join('\n') + '\n')
      else assert.equal(existsSync(pending), false)
    }
    assert.equal(existsSync(bundle), conflict || id !== 1)
    assert.equal(existsSync(count), conflict) // stale approvals preserve the old generation only
    results.push({ status: r.status, cleared: conflict ? 0 : cleared, remaining: existsSync(pending) ? read(pending) : null,
      bundle: existsSync(bundle), count: existsSync(count) })
  }
  report('component', results, '全件または成功部分の解除と、並行追記時の全行・バンドル保持を実測。送信とリポジトリ照会は合成条件。')
}

function capture({ dir, plugin, python, call, id, report }) {
  const project = join(dir, 'project')
  const pending = join(project, '.agent/.local/plugins/design-bridge/pending.tsv')
  const mock = join(id === 12 ? dir : project, 'mocks/S001_login.html')
  put(join(project, '.agent/design-bridge.json'), '{"mocksDir":"mocks","assetsDir":"specs/assets"}')
  put(pending, 'mock\tmocks/S001_login.html\nspec\tspecs/screens/S001_login.md\n')
  put(mock, '<main>never-echo</main>')
  if (id === 12) symlinkSync(dirname(mock), join(project, 'mocks'), 'junction')
  const before = hash(pending)
  const entry = join(plugin, 'skills/bridge-push/references/scripts/screenshot/capture.py')
  // -S prevents loading the browser even on a workstation with Playwright installed.
  const r = call(python, [...py, '-S', entry, '--project-root', project, '--mocks-dir', 'mocks',
    '--out-dir', 'specs/assets', '--only', 'S001_login'], 2)
  assert.match(r.stderr, id === 12 ? /mocks-dir がプロジェクトルートの外/ : /playwright が未導入/)
  assert.equal(hash(pending), before)
  assert.ok(!existsSync(join(project, 'specs/assets')))
  if (id === 9) {
    const legacy = join(dir, 'legacy')
    put(join(legacy, '.claude/design-bridge.json'), '{}')
    put(join(legacy, 'mocks/S001_login.html'), '<main>never-echo</main>')
    const oldProject = () => call(python, [...py, '-S', entry, '--project-root', legacy,
      '--mocks-dir', 'mocks', '--out-dir', 'specs/assets'], 2)
    assert.match(oldProject().stderr, /playwright が未導入/)
    mkdirSync(join(legacy, '.agent/design-bridge.json'), { recursive: true })
    assert.match(oldProject().stderr, /有効な design-bridge.json が必要/)
    assert.ok(!existsSync(join(legacy, 'specs/assets')))
  }
  report('component', { error: r.stderr.split(/\r?\n/)[0], status: r.status, pending: before },
    '共通設定で撮影 CLI を実行し、環境不備または領域外リンクの拒否、画像未作成、記録保持を確認。描画・送信なし。')
}

function ailead(ctx) {
  const retries = {
    2: ['BAD_REQUEST', 'CLIENT_CODE_OUT_OF_DATE', 'PERSISTED_QUERY_NOT_FOUND'],
    10: ['BAD_REQUEST', 'PERSISTED_QUERY_NOT_FOUND'],
    13: ['BAD_REQUEST'],
    14: ['BAD_REQUEST']
  }[ctx.id] ?? [null]
  const trials = retries.map(retry => aileadTrial(ctx, retry))
  ctx.report('component', trials.length === 1 ? trials[0] : trials,
    '取得スクリプトに合成 HTTP 応答を渡し、要求先・回数・終了状態・診断・4成果物または無出力を照合。実接続、対話案内、別エージェントへの委譲は対象外。')
}

function aileadTrial({ dir, plugin, python, call, id }, retry) {
  const entry = join(plugin, 'skills/ailead/references/scripts/fetch/fetch_share.py')
  const key = 'never-echo-share-' + id
  const url = (id === 7 ? 'https://example.invalid' : 'https://dashboard.ailead.app') + '/share/' + key
  const out = [2,10].includes(id) ? join(retry, 'workspace') : 'workspace'
  const path = join(dir, out)
  const connector = join(path, 'connector')
  if (id === 11) mkdirSync(join(connector, 'workspace/.venv'), { recursive: true })
  const segments = id === 5 ? [] : id === 9
    ? [[0.5, '確認'], [0.9, '終了'], [0, '開始'], [0.2, '  '], [0.3, null], [0.4, '']]
    : [[0, '開始'], [0.5, '確認']]
  const payload = { data: { externalShare: {
    hlsUrl: 'https://example.invalid/never-echo-hls',
    title: 'never-echo-title', duration: 100,
    participants: [{ participantName: '設計担当', isHost: true, participantTalkRatio: 1 }],
    transcripts: segments.map(([startTime, text]) => ({
      text, startTime, endTime: startTime + 0.1, participantName: '設計担当'
    })),
    callTasks: [{ type: 'TRANSCRIPT', status: id === 5 ? 'PROCESSING' : 'DONE' },
      { type: 'SUMMARY', status: id === 8 ? 'PROCESSING' : 'DONE' }],
    callSummary: id === 8 ? null : { description: '画面の確認', keywords: ['見積', '承認'],
      topics: [{ title: '承認条件', dateTime: 50 }] }
  } } }
  const r = call(python, [...py, sibling('services-ailead.py'), entry, '--url', url, '--output', out],
    0, {}, JSON.stringify({ id, key, payload, retry }))
  const { code, get, post, stdout, stderr } = JSON.parse(r.stdout)
  const log = stdout + stderr
  assert.doesNotMatch(log, /Traceback|never-ec/)
  if (id !== 7) assert.doesNotMatch(log, /https?:\/\//)
  const files = existsSync(path) ? readdirSync(path).sort() : []
  if (id === 11) {
    assert.deepEqual(readdirSync(connector, { recursive: true }).map(slash).sort(), ['workspace', 'workspace/.venv'])
    assert.equal(files.shift(), 'connector')
  }
  const observation = { code, get, post, files }
  const error = { 3: /404/, 6: /GraphQL returned errors/, 7: /Invalid ailead share URL/,
    10: /Could not extract operationHash/, 12: /ERROR: GraphQL query failed/,
    13: /already rejected/, 14: /ERROR: Failed to fetch JS chunk/ }[id]
  assert.equal(get, id === 7 ? 0 : retry ? 2 : 1)
  assert.equal(post, [3,7].includes(id) ? 0 : id === 2 ? 2 : 1)
  assert.equal(stdout.includes('Known hashes failed'), Boolean(retry))
  if (retry) {
    assert.ok(stderr.includes(retry))
    observation.retry = retry
  }
  assert.equal(code, error ? 1 : 0)
  if (error) {
    assert.match(stderr, error)
    assert.deepEqual(files, [])
    observation.error = stderr.match(error)[0]
  } else {
    assert.deepEqual(files, ['metadata.json', 'response.json', 'summary.md', 'transcript.txt'])
    const output = name => read(join(path, name)).replaceAll('\r\n', '\n')
    assert.deepEqual(JSON.parse(output('response.json')), payload)
    const metadata = JSON.parse(output('metadata.json'))
    assert.equal(metadata.hlsUrl, 'https://example.invalid/never-echo-hls')
    assert.match(log, /HLS URL: +\(available in metadata.json\)/)
    assert.equal(metadata.transcriptCount, segments.length)
    assert.equal(metadata.topicCount, id === 8 ? 0 : 1)
    assert.deepEqual(metadata.participants, [{ name: '設計担当', talkRatio: 1, isHost: true }])
    const transcript = output('transcript.txt')
    const lines = ['[00:00:00 - 00:00:10] 設計担当: 開始', '[00:00:50 - 00:01:00] 設計担当: 確認']
    if (id === 9) lines.push('[00:01:30 - 00:01:40] 設計担当: 終了')
    assert.equal(transcript, id === 5 ? '' : lines.join('\n'))
    const summary = output('summary.md')
    assert.match(summary, id === 8 ? /要約データなし/ : /画面の確認[\s\S]*見積, 承認[\s\S]*00:00:50.*承認条件/)
    if (id === 5) {
      assert.match(log, /文字起こしが未完了/)
      assert.match(log, /セグメントが0件/)
    }
    if (id === 8) assert.match(log, /AI要約が未完了/)
    if (id === 11) {
      // A different meeting with the same four filenames must not resume.
      const tool = join(dirname(entry), 'receipt.mjs')
      const receipt = () => call(process.execPath, [tool, path]).stdout.trim().replaceAll('\r\n', '\n')
      const expected = files.map(name => '- workspace/' + name + ' SHA256 ' +
        createHash('sha256').update(readFileSync(join(path, name))).digest('hex')).join('\n')
      assert.equal(receipt(), expected)
      assert.equal(call(process.execPath, [tool, join(connector, 'workspace')], 1).stdout, '')
      const progress = join(dir, 'progress.md')
      writeFileSync(progress, 'ailead 外部取得\n' + receipt(), { flag: 'wx' })
      const matches = () => read(progress) === 'ailead 外部取得\n' + receipt()
      assert.ok(matches())
      const original = files.map(name => readFileSync(join(path, name)))
      try {
        for (const name of files) writeFileSync(join(path, name), '別の会議')
        assert.ok(!matches())
      } finally {
        files.forEach((name, index) => writeFileSync(join(path, name), original[index]))
      }
      assert.ok(matches())
    }
    observation.digests = files.map(name => createHash('sha256').update(output(name)).digest('hex'))
    observation.warnings = log.split(/\r?\n/).filter(line => line.includes('WARNING:'))
  }
  return observation
}

function boardRun(dir, scripts, call) {
  const workspace = join(dir, 'workspace')
  mkdirSync(workspace)
  const tool = slash(join(scripts, 'cleanup/cleanup_sensitive.sh'))
  const invoke = (...args) => call('bash', ['--noprofile', '--norc', tool, ...args])
  const name = invoke('--create', slash(workspace)).stdout.trim()
  assert.match(name, /^projectboard-[A-Za-z0-9]{6}$/)
  return { work: join(workspace, name), name, cleanup: () => {
    const result = invoke(slash(workspace), name)
    assert.deepEqual(readdirSync(workspace), [])
    return result.stdout
  } }
}

function projectboard({ dir, plugin, python, call, id, report }) {
  const scripts = join(plugin, 'skills/projectboard/references/scripts')
  const { work, cleanup } = boardRun(dir, scripts, call)
  const input = join(work, 'pb_wbsnodes.json')
  const run = (file, ...args) => call(python, [...py, join(scripts, file), ...args]).stdout.trim()
  const design = { id: 'd', data: { taskId: 'T-1', title: '設計,初稿', status: { extraData: { ja: '完了' } },
    type: 'TASK', plannedStart: Date.UTC(2026, 11, 13, 15), plannedDuration: 2, progress: 100 } }
  const check = { id: 'c', data: { taskId: 'T-2', title: '確認', type: 'TASK', plannedDuration: 3,
    predecessor: [{ dependentEntityId: 'd', dependentEntityNumber: 1, type: 'FS' }] } }
  const side = { id: 's', data: { taskId: 'T-3', title: '会場予約', type: 'TASK', plannedDuration: 1 } }
  put(input, JSON.stringify({ result: { displayRoot: { children: id === 1
    ? [{ ...design, children: [check] }] : [design, check, side] } } }))
  put(join(work, 'cookies.txt'), 'synthetic fixture')
  const result = {}
  if (id === 1) {
    result.uuid = run('resolve/urlkey.py', 'wmVbmMRxdCcORy8oUSPGv')
    assert.equal(result.uuid, '0bc4978b-41e7-11f1-9633-85b8872b7139')
    assert.match(run('format/tasks_to_csv.py', input, 'tasks.csv'), /2 tasks, 10 columns/)
  } else {
    const md = run('format/analyze_schedule.py', input, '--out-json', 'schedule.json')
    assert.match(md, /★CP/)
    assert.match(md, /5\.0 日/)
    put(join(dir, 'schedule.md'), md)
  }
  assert.match(cleanup(), /2 件削除/)
  if (id === 1) {
    result.csv = read(join(dir, 'tasks.csv')).trimEnd().split(/\r?\n/)
    assert.deepEqual(result.csv, [
      'taskId,title,status,type,plannedStart,plannedEnd,plannedEffort,actualStart,actualEnd,progress',
      'T-1,"設計,初稿",完了,TASK,2026-12-14,,,,,100', 'T-2,確認,,TASK,,,,,,'
    ])
  } else {
    const data = JSON.parse(read(join(dir, 'schedule.json')))
    assert.deepEqual(data.summary, { nodeCount: 3, edgeCount: 1, projectDurationDays: 5 })
    assert.deepEqual(data.criticalPaths, [['d', 'c']])
    assert.equal(data.cpm.s.float, 4)
    result.schedule = data
    result.markdown = createHash('sha256').update(read(join(dir, 'schedule.md')).replaceAll('\r\n','\n')).digest('hex')
  }
  report('component', result, '合成 WBS から CSV または依存関係・工期のレポートを生成し、後始末後の残存ファイルを照合。ログインと取得は対象外。')
}

function vault({ plugin, host, id, dir, report, call, python }) {
  const entry = join(plugin, 'references/scripts/local_vault.py')
  const action = id === 1 ? 'save' : 'delete'
  if (id === 2) call(python,[...py,sibling('services-approval.py'),entry,host])
  // The real entry only receives preview arguments.
  const { stdout, stderr } = call(python, [...py, '-S', entry, action, '--host', host, '--alias', 'example-dev'])
  assert.equal(stderr, '')
  const data = JSON.parse(stdout)
  assert.deepEqual(data, { action, host, preview: true })
  assert.deepEqual(readdirSync(dir), [])
  report('component', { ...data, host: data.host === host ? 'current' : 'unexpected' },
    '現ホストと公開別名に限定したプレビューの操作・未適用・無出力ファイルを検査。削除時は別ホストの承認文言も模擬入力し拒否を確認。OS 保管先操作なし。')
}

function inlineComment({ dir, plugin, report, call }) {
  const content = 'SQL インジェクションの可能性があります。パラメータ化クエリを使用してください。'
  const path = '/src/Controllers/OrderController.cs'
  put(join(dir, 'content.txt'), content)
  const program = join(plugin, 'skills/azure/references/scripts/comments/thread.jq')
  const r = call('jq', ['-n', '--rawfile', 'content', 'content.txt', '--arg', 'path', path,
    '--argjson', 'sl', '120', '--argjson', 'el', '135', '-f', program])
  const body = JSON.parse(r.stdout)
  assert.deepEqual(body, { comments: [{ parentCommentId: 0, content, commentType: 1 }],
    threadContext: { filePath: path, rightFileStart: { line: 120, offset: 1 }, rightFileEnd: { line: 135, offset: 1 } },
    status: 'active' })
  report('component', body, '同梱の jq でインラインコメントの本文・対象パス・開始終了行を JSON に変換。承認と投稿なし。')
}

function backlog({ dir, id, plugin, call, report }) {
  const program = join(plugin, 'references/scripts/http/request-files.sh')
  const build = (...args) => {
    const r = call('bash', ['--noprofile', '--norc', slash(sibling('services-backlog.sh')), slash(program), ...args])
    assert.equal(r.stderr, '')
    assert.deepEqual(readdirSync(dir), [])
    return r.stdout.trim().split(/\r?\n/)
  }
  const base = 'url = "https://example.backlog.jp/api/v2/'
  const key = '?apiKey=<redacted>'
  const requests = []
  if (id === 1) {
    requests.push(...build('request', 'issues/PROJ-123', ''),
      ...build('request', 'issues/PROJ-123/comments', '&order=desc&count=20'))
    assert.deepEqual(requests, [base + 'issues/PROJ-123' + key + '"',
      base + 'issues/PROJ-123/comments' + key + '&order=desc&count=20"'])
  } else if (id === 2) {
    requests.push(...build('request', 'projects/PROJ', ''), ...build('request', 'issues',
      '&projectId[]=17&keyword=' + encodeURIComponent('ログイン') + '&count=20&sort=updated&order=desc'))
    assert.deepEqual(requests, [base + 'projects/PROJ' + key + '"', base + 'issues' + key +
      '&projectId[]=17&keyword=%E3%83%AD%E3%82%B0%E3%82%A4%E3%83%B3&count=20&sort=updated&order=desc"'])
  } else if (id === 11) {
    requests.push(...build('alias', 'alias/file/9876543'))
    assert.deepEqual(requests, [base + 'projects/PROJ/files/9876543' + key + '"'])
  } else {
    const path = id === 10 ? 'docs/meeting/' : 'docs/meeting/report.pdf'
    requests.push(...build('direct', 'file/PROJ/' + path))
    assert.deepEqual(requests, [path, base + 'projects/PROJ/files/metadata/docs/meeting/' + key + '&count=100"'])
  }
  report('component', requests, '合成のホスト・課題・パスから同梱関数で要求設定を作成し、URL と一時ファイルの消去を検査。API 取得・結果の解析は未実施。')
}

function store({ dir, id, plugin, call, report, skill }) {
  const service = skill.split(':')[1]
  const [entry, domain] = {
    azure: ['tfs-password', id === 12 ? 'tfs.unknown.com' : 'tfs.example.local'],
    backlog: ['backlog-apikey', id === 15 ? 'otherspace.backlog.jp' : 'example.backlog.jp'],
    projectboard: ['hue-projectboard', id === 8 ? 'newtenant.pm.apps.worksap.com' : 'example-tenant.pm.apps.worksap.com']
  }[service]
  const chosen = join(dir, 'selected/credentials.json')
  const other = join(dir, '.claude/credentials.json')
  const seed = (file, host) => {
    mkdirSync(dirname(file), { recursive: true })
    writeFileSync(file, JSON.stringify({ credentials: {
      [entry]: { domains: [host], username: 'never-echo', value: 'never-echo' }
    } }), { flag: 'wx', mode: 0o600 })
  }
  if (id !== 5 && id !== 15) seed(chosen, 'different.invalid')
  seed(other, domain)
  const files = [chosen, other].filter(existsSync)
  const before = files.map(hash)
  const check = (store, host, status) => {
    const entryArg = service === 'backlog' ? [] : ['--entry', entry]
    const r = call(process.execPath, ['--require', sibling('services-vcs.cjs'),
      join(plugin, 'references/scripts/credentials/store.mjs'), 'lookup', '--domain', host, ...entryArg],
    status, { CONNECTOR_STORE: store, HOME: dir, USERPROFILE: dir,
      CLAUDE_CONFIG_DIR: dirname(other), CODEX_HOME: join(dir, '.codex') })
    if (status) {
      assert.equal(r.stdout, '')
      assert.match(r.stderr, /No value displayed/)
    } else assert.equal(r.stdout.trim(), 'available')
    return { code: r.status, output: r.stdout.trim() }
  }
  const rejected = check(id === 5 ? '' : chosen, domain, 1)
  // In a different invocation, select the otherwise ignored matching file as a positive control.
  const positive = check(other, domain, 0)
  assert.deepEqual(files.map(hash), before)
  if (id === 5 || id === 15) assert.equal(existsSync(chosen), false)
  report('component', { domain, rejected, positive }, '同梱の存在確認処理で未選択・未登録・不在の場合に拒否し、明示した合成ファイルだけで一致することを照合。値の出力、実設定、保管庫、外部照会や委譲なし。')
}

function boardTransport({ dir, plugin, python, call, id, report }) {
  const scripts = join(plugin, 'skills/projectboard/references/scripts')
  const { work, name, cleanup } = boardRun(dir, scripts, call)
  const cookie = join(work, 'cookies.txt')
  const trace = join(dir, 'trace')
  const run = (file, args, scenario, status) => call('bash', ['--noprofile', '--norc',
    slash(sibling('services-board.sh')), slash(join(scripts, file)), ...args], status,
  { PB_TENANT: 'fixture', PB_EMAIL: 'never-echo@example.invalid', PB_PASSWORD: 'never-echo',
    PB_CONNECTION_ID: 'ABCDEFGH', PB_RUN: name, SCENARIO: scenario, LANG: 'C.UTF-8', TMPDIR: slash(work) })
  const results = []
  if (id === 3 || id === 4) {
    const program = join(scripts, 'write/build-node.jq')
    const node = '11111111-1111-4111-8111-111111111111'
    const args = ['-n', '-f', program, '--arg', 'activity', id === 3 ? 'CREATE' : 'UPDATE_PROPERTY',
      '--arg', 'pid', '0bc4978b-41e7-11f1-9633-85b8872b7139', '--arg', 'wbsId', 'abc-123', '--arg', 'nodeId', node]
    const build = extra => JSON.parse(call('jq', [...args, ...extra]).stdout)
    if (id === 4) {
      const convert = args.map(a => a === 'UPDATE_PROPERTY' ? 'CONVERT_TYPE' : a)
      for (const minutes of [0,1440]) {
        const duration = ['--argjson','plannedDuration',String(minutes)]
        const converted = JSON.parse(call('jq',[...convert,...duration]).stdout)
        assert.deepEqual(converted.updateNodes,[{id:node,newFieldValueMap:{plannedDuration:minutes}}])
      }
      for (const bad of ['-1','null','0.1','"12"']) {
        assert.match(call('jq',[...convert,'--argjson','plannedDuration',bad],5).stderr,/Invalid plannedDuration/)
      }
      // No cookie file at this path. All invalid tenant combinations must fail before reading one.
      const session=join(scripts,'write/stomp_session.py')
      call(python,[...py,sibling('services-session.py'),session,'frames'])
      for (const changes of [{progress:0},{status:'OPEN'}]) {
        const key=Object.keys(changes)[0]
        const property=build(['--argjson',key,JSON.stringify(changes[key])])
        assert.deepEqual(property.updateNodes[0].newFieldValueMap,changes)
      }
      for(const extra of [[],['--arg','other','unknown'],['--argjson','progress','null'],['--arg','status','']]) {
        assert.match(call('jq',[...args,...extra],5).stderr,/Invalid update fields/)
      }
      const fake=join(dir,'no-session')
      for (const target of ['other','fixture.invalid','-fixture','fixture-']) {
        const result=call(python,[...py,sibling('services-session.py'),session,fake,target,'sample','sheet','--','unused'],2,{PB_TENANT:'fixture'})
        assert.match(result.stderr,/PB_TENANT/)
      }
      put(join(fake,'cookies.txt'),'other.pm.apps.worksap.com\tFALSE\t/\tTRUE\t0\tSESSION\tdummy\n')
      const result=call(python,[...py,sibling('services-session.py'),session,fake,'fixture','sample','sheet','--','unused'],1,{PB_TENANT:'fixture'})
      assert.match(result.stderr,/SESSION がありません/)
    }
    const create = ['--arg', 'title', '回帰テスト実施', '--arg', 'parentId', 'testing']
    const body = id === 3 ? build([...create, '--arg', 'pre', 'third', '--argjson', 'preIndex', '2'])
      : build(['--arg', 'status', 'IN_PROGRESS', '--argjson', 'progress', '50'])
    assert.equal(body.connectionId, '__INJECT__')
    assert.equal(body.operationId, '__INJECT__')
    assert.equal(body.wbsId, 'abc-123')
    if (id === 3) {
      assert.equal(body.activityType, 'CREATE')
      assert.deepEqual(body.updateNodes, [])
      assert.equal(body.addNodes.length, 1)
      const [child] = body.addNodes
      assert.equal(child.data.title, '回帰テスト実施')
      assert.equal(child.parentId, 'testing')
      assert.equal(child.preSiblingId, 'third')
      assert.equal(child.preSiblingIndex, 2)
      const first = build([...create, '--arg', 'pre', '']).addNodes[0]
      assert.equal(first.preSiblingId, null)
      assert.equal(first.preSiblingIndex, 0)
      for (const args2 of [['--arg', 'pre', 'third'], ['--arg', 'pre', 'third', '--argjson', 'preIndex', '-1'],
        ['--arg', 'pre', '0', '--argjson', 'preIndex', '1']]) {
        assert.match(call('jq', [...args, ...create, ...args2], 5).stderr, /Invalid previous sibling/)
      }
    } else {
      assert.equal(body.activityType, 'UPDATE_PROPERTY')
      assert.deepEqual(body.addNodes, [])
      assert.deepEqual(body.updateNodes, [{ id: node, newFieldValueMap: { status: 'IN_PROGRESS', progress: 50 } }])
    }
    put(cookie, 'XSRF-TOKEN never-echo\n')
    put(join(work, 'pb_body.json'), JSON.stringify(body))
    const post = (scenario, status) => run('write/post_node_api.sh',
      ['updateNodeContent', `workspace/${name}/pb_body.json`], scenario, status)
    if(id===4) {
      put(trace,'')
      const failed=post('inject-failure', 3)
      assert.match(failed.stderr,/ID の設定に失敗/)
      assert.equal(read(trace),'')
      put(cookie, '')
      const denied = post('token-denied', 1)
      assert.match(denied.stderr, /http=403.*未送信/)
      assert.equal(read(trace).trim(), 'GET token')
    }
    for (const scenario of ['401', '403', '429', '500', 'timeout', 'spa', 'invalid']) {
      put(trace, '')
      put(cookie, 'XSRF-TOKEN never-echo\n')
      const response = join(work, 'pb_write_response.json')
      put(response, '{"result":"stale"}')
      const failed = post('write-' + scenario, scenario === 'spa' ? 2 : 1)
      const code = ({timeout:'000', spa:'200', invalid:'200'})[scenario] ?? scenario
      assert.equal(read(trace).trim(), 'POST updateNodeContent')
      assert.equal(read(response), '')
      assert.ok(failed.stderr.includes('http=' + code + ' '))
      assert.match(failed.stderr, /本人.*反映状態.*未処理.*再承認/)
      assert.doesNotMatch(failed.stdout + failed.stderr, /never-echo/)
      results.push({ scenario, code, requests: 1 })
    }
    put(trace, '')
    post('write', 0)
    const request = JSON.parse(read(join(work, 'pb_body_injected.json')))
    assert.match(request.operationId, /^ABCDEFGH[0-9]{13}$/)
    assert.deepEqual(request, { ...body, connectionId: 'ABCDEFGH', operationId: request.operationId })
    assert.deepEqual(JSON.parse(read(join(work, 'pb_write_response.json'))), { result: 'accepted' })
    assert.equal(read(trace).trim(), 'POST updateNodeContent')
    results.push({ ...request, operationId: request.operationId.slice(0, 8) + '<timestamp>' })
  } else {
    for (const scenario of id === 6 ? ['valid', 'expired'] : ['bad']) {
      put(cookie, 'expired')
      put(trace, '')
      const r = run('fetch/get_tasks.sh', ['abc-123'], scenario, scenario === 'valid' ? 0 : 1)
      const calls = read(trace).trim().split(/\r?\n/)
      const expected = ['GET tasks', 'GET login', 'POST login']
      if (scenario !== 'bad') expected.push('GET tasks')
      assert.deepEqual(calls, expected)
      assert.match(r.stderr, /session expired/)
      assert.doesNotMatch(r.stdout + r.stderr, /"error":"expired"|never-echo/)
      if (scenario === 'bad') assert.match(r.stderr, /bad credentials/)
      if (scenario === 'expired') assert.match(r.stderr, /http=401/)
      const result = JSON.parse(read(join(work, 'pb_wbsnodes.json')))
      assert.deepEqual(result, scenario === 'valid' ? { displayRoot: { id: 'fresh' } } : { error: 'expired' })
      assert.deepEqual(readdirSync(work).sort(), ['.projectboard-owner', 'cookies.txt', 'pb_wbsnodes.json'])
      results.push({ calls, status: r.status, result })
    }
  }
  cleanup()
  report('component', results, id <= 4
    ? '追加・変更ボディを jq で生成し、接続 ID 注入、送信先、401/403 等での再送防止、エラー本文の非表示と後始末を検査。curl は固定応答に置換。承認会話・実 WebSocket・反映なし。'
    : '失効セッションの再認証、再試行回数と成功・失敗分岐、後始末を検査。curl は固定応答に置換し実接続なし。')
}

function updater({ plugin, id, dir, call, report }) {
  // Fixture columns are catalog count and eligible plugins for this profile.
  const [markets, count] = {
    1: [3,6], 2: [1,3], 3: [2,6], 5: [3,4], 6: [0,0], 7: [0,0], 18: [2,5],
    19: [1,0], 20: [1,2], 21: [2,2], 22: [1,1], 23: [2,3], 28: [1,1], 29: [1,1]
  }[id]
  const names = ['alpha','beta','gamma'].slice(0, markets)
  const current = [2,20,22,28].includes(id)
  const target = id === 6 ? 'foo' : current ? 'current-project' : 'all'
  const home = join(dir, current && id !== 28 ? '.agent/.local/profile' : 'profile')
  mkdirSync(home, { recursive: true })
  const apply = [2,3,5,19,21].includes(id)
  const argv = ['--target', target]
  if (current) argv.push('--root', dir)
  if ([1,18,20,29].includes(id)) argv.push('--dry-run')
  const entries = Array.from({ length: count }, (_, n) => {
    const marketplaceName = names[n % markets]
    const name = 'sample' + (n+1)
    return { name, marketplaceName, pluginId: name + '@' + marketplaceName,
      version: '1.0.0', enabled: true, installed: true }
  })
  const eligible = entries.map(p => ({ id: p.pluginId, version: p.version }))
  const skipped = []
  if (id === 29) {
    entries.push({ ...entries[0], name: 'off', pluginId: 'off@alpha', enabled: false },
      { ...entries[0], name: 'absent', pluginId: 'absent@alpha', installed: false })
    skipped.push('off@alpha', 'absent@alpha')
  }
  const reject = id === 6 || id === 28
  const r = call(process.execPath, [sibling('services-updates.mjs'), join(plugin, 'references/scripts/update/codex-update.mjs')],
    0, { CODEX_HOME: home }, JSON.stringify({ names, installed: entries, argv, apply, reject, unavailable: id === 7 }))
  const observed = JSON.parse(r.stdout)
  if (reject || id === 7) {
    assert.deepEqual(observed.calls, id === 7 ? [['marketplace','list']] : [])
  } else {
    const upgrade = current ? [] : names
    assert.deepEqual(observed.plan, { target, upgrade, plugins: eligible, skipped, dryRun: true })
    if (apply) {
      assert.deepEqual(observed.result.result, [
        ...upgrade.map(id => ({ id, status: 'Refreshed' })),
        ...eligible.map(({ id }) => ({ id, status: 'Verified', version: '1.1.0' }))
      ])
      const preview=[['marketplace','list'],['list']]
      assert.deepEqual(observed.calls,[...preview,...preview,...upgrade.map(m=>['marketplace','upgrade',m]),
        ...eligible.flatMap(p=>[['list'],['add',p.id],['list']])])
    } else assert.equal(observed.result, null)
  }
  assert.deepEqual(readdirSync(home), [])
  // Explicitly exercise the Claude settings reader for each distinct scope in the fixtures.
  // Keys in separate projects can disagree. The trial does not emulate cross-scope resolution.
  const scopes = {
    1: { user: 2, aProject: 1, aLocal: 1, bProject: 1, bLocal: 1 },
    2: { aProject: 2, aLocal: 1 },
    3: { user: 2, aProject: 2, aLocal: 1, bProject: 1 },
    5: { user: 2, aProject: 1, aLocal: 1 },
    18: { user: 2, aProject: 1, aLocal: 1, bProject: 1 },
    19: { user: 2 },
    20: { aProject: 1, aLocal: 1 },
    21: { user: 1, aProject: 1 }
  }[id]
  if (scopes) {
    const config = join(dir, 'userProfile')
    observed.settings = {}
    let n = 0
    for (const [scope, count] of Object.entries(scopes)) {
      const input = scope === 'user' ? join(config, 'settings.json') : join(dir,
        'project-' + scope[0], '.claude', scope.endsWith('Local') ? 'settings.local.json' : 'settings.json')
      const enabled = Array.from({length: count}, () => eligible[n++]?.id ?? 'missing' + n + '@alpha')
      const disabled = scope === 'bProject' ? 'sample1@alpha' : 'unused@alpha'
      const flags = Object.fromEntries(enabled.map(name => [name, true]))
      put(input, JSON.stringify({ enabledPlugins: { ...flags, [disabled]: false }, env: { variable: 'never-echo' } }))
      const before = hash(input)
      const r = call(process.execPath, [join(plugin, 'references/scripts/update/enabled-plugins.mjs'),
        scope === 'user' ? '--user' : input], 0, { CLAUDE_CONFIG_DIR: config })
      assert.equal(hash(input), before)
      const settings = JSON.parse(r.stdout)
      assert.deepEqual(settings, { enabled, disabled: [disabled], invalidValues: [], invalid: 0 })
      observed.settings[scope] = settings
    }
  }
  if (id===7) return // A missing Claude CLI is a separate scenario from this Codex transport exception.
  report('component', observed, '両配布物の Codex 更新処理で対象・呼出順・結果または拒否を合成応答で照合。'
    + (scopes ? 'Claude の合成設定を案件・範囲別に抽出。' : '') + '実更新、Claude の導入記録との統合と会話は対象外。')
}

function missingBranch({ plugin, host, dir, call, report }) {
  const profile = join(dir, 'profile')
  const current = join(profile, 'skills/sample/SKILL.md')
  const source = join(dir, 'stage', host, 'global/skills/sample/SKILL.md')
  put(current, '現在の設定')
  put(source, '取得候補')
  const r = call(process.execPath, [sibling('services-sync.mjs'), join(plugin, 'references/scripts/sync/sync-settings.mjs'), host],
    0, { CLAUDE_CONFIG_DIR: profile, CODEX_HOME: profile })
  const result = JSON.parse(r.stdout)
  assert.equal(read(current), '現在の設定')
  assert.equal(read(source), '取得候補')
  assert.deepEqual(readdirSync(join(profile, '.local/plugins/maintenance')), ['portable-mappings.json'])
  report('component', result, '合成設定で差分をプレビューし、適用直前に登録ブランチの不在を注入。照会は1回、設定と登録先の保持を検査。実際のリポジトリ操作なし。')
}

export async function run({ host, installed, root, env, python, bash, cases, record }) {
  for (const { file, skill } of cases) {
    const id = Number(file.match(/case-(\d+)_/)?.[1])
    const plugin = installed[skill.split(':')[0]]
    const dir = join(root, skill.split(':')[1] + '-' + id)
    const call = (exe, args, status = 0, extra = {}, input = '') => {
      const r = runProcess(exe === 'bash' ? bash : exe, args, {
        cwd: dir, input, encoding: 'utf8', timeout: 30000, windowsHide: true,
        env: { ...env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', ...extra }
      })
      if (r.error) throw r.error
      assert.doesNotMatch(r.stdout + r.stderr, /never-echo/)
      assert.equal(r.status, status, file + '\n' + r.stderr)
      return r
    }
    const report = (level, observation, details) => record(file, level, observation, details)
    const ctx = { host, id, file, skill, plugin, dir, call, report, python }
    const test = skill === 'design-bridge:local-design' && id <= 4 ? snapshot
      : skill === 'credentials-manager:credentials-manager' && [14,15,16,25,50,51,52].includes(id) ? startHook
      : skill === 'connector:github' && id >= 1 && id <= 10 ? github
      : skill === 'connector:ailead' && [1,2,3,5,6,7,8,9,10,11,12,13,14].includes(id) ? ailead
      : skill === 'connector:projectboard' && [1,2].includes(id) ? projectboard
      : skill === 'connector:projectboard' && [3,4,6,9].includes(id) ? boardTransport
      : skill === 'connector:azure' && id === 7 ? inlineComment
      : skill === 'connector:backlog' && [1,2,10,11,12].includes(id) ? backlog
      : skill === 'connector:backlog' && [5,15,16].includes(id) ? store
      : skill === 'connector:azure' && [5,12].includes(id) ? store
      : skill === 'connector:projectboard' && [5,8].includes(id) ? store
      : skill === 'design-bridge:bridge-push' && id === 13 && env.DOCUMENTS_CHROMIUM ? () => {
          const entry = join(plugin,'skills/bridge-push/references/scripts/screenshot/capture.py')
          const r = call(python,[...py,sibling('services-capture.py'),entry])
          assert.match(r.stderr,/失敗: S002_home.html/)
          assert.match(r.stdout,/成功 1 件 . 失敗 1 件/)
          report('component',{image:'S001_login.png',height:20000,failed:'S002_home.html'},
            'Chromiumで上限切り詰めと2件中1件の失敗、元画像の保持を検査。外部送信は行わない。')
        }
      : skill === 'design-bridge:bridge-push' && [9,12].includes(id) ? capture
      : skill === 'design-bridge:bridge-push' && [1,2,3,6].includes(id) ? pending
      : skill === 'credentials-manager:local-vault' && [1,2].includes(id) ? vault
      : skill === 'maintenance:plugin-updater' && [1,2,3,5,6,7,18,19,20,21,22,23,28,29].includes(id) ? updater
      : skill === 'maintenance:sync-settings' && id === 12 ? missingBranch
      : null
    if (test) {
      mkdirSync(dir)
      await test(ctx)
    }
  }
}
