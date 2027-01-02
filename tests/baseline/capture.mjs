// 移行前の動作の基準を採る（設計書 9.2 節の様式）。隔離した設定と、合成のデータだけを使う。
//   node tests/baseline/capture.mjs --name <プラグイン> --part static [--from <コミット>]
//   node tests/baseline/capture.mjs --name <プラグイン> --part events           登録されたフックを、ホストと同じ形で直接起こす
//   node tests/baseline/capture.mjs --name <プラグイン> --part host --host claude|codex   実機（V100_CLAUDE・V100_CODEX で CLI を渡す）
// 検体のリポジトリと入力は tests/baseline/<プラグイン>/scenarios.mjs が決める（フックを持たないプラグインには要らない）。結果は同じ場所の JSON に書く。
// ホームとホストの設定の場所は、一時のディレクトリに差し替える。利用者の設定と記録は、読まず、書かない。
import { execFileSync, spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { release, tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { parseArgs } from 'node:util'
import { gitBlobs, gitText, gitTree, listDigest, readGit, sha256 } from '../../sources/extension-toolkit/core/scripts/native/files.mjs'
import { parseFrontmatter } from '../../sources/extension-toolkit/core/scripts/native/text.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const repo = realpathSync.native(join(here, '../..'))
const windows = process.platform === 'win32'
const { values: args } = parseArgs({ options: { name: { type: 'string' }, part: { type: 'string' }, host: { type: 'string' }, from: { type: 'string', default: 'origin/main' }, out: { type: 'string' } } })
const folder = join(here, args.name)
const save = (file, value) => { const path = join(args.out ?? folder, file); mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, JSON.stringify(value, null, 1) + '\n'); console.log(path) }

const commit = readGit(repo, 'rev-parse', '--verify', `${args.from}^{commit}`)
const tree = gitTree(repo, commit, `plugins/${args.name}`)
const blobs = gitBlobs(repo, tree.map(entry => entry.oid))
const files = new Map(tree.map(entry => [entry.path, blobs.get(entry.oid)]))
const parse = path => files.has(path) ? JSON.parse(files.get(path).toString('utf8').replace(/^\uFEFF/, '')) : null
const source = { commit, tree: readGit(repo, 'rev-parse', `${commit}:plugins/${args.name}`), version: (parse('.claude-plugin/plugin.json') ?? parse('.codex-plugin/plugin.json')).version }
const environment = { os: windows ? `Windows ${release()}` : readFileSync('/etc/os-release', 'utf8').match(/^PRETTY_NAME="(.+)"/m)[1], node: process.versions.node }

// 登録されたフック。manifest が指す設定か、既定の hooks/hooks.json。
function registered(host) {
  const manifest = parse(`.${host}-plugin/plugin.json`)
  if (!manifest) return []
  const path = manifest.hooks?.replace(/^\.\//, '') ?? (host === 'claude' && files.has('hooks/hooks.json') ? 'hooks/hooks.json' : null)
  return Object.entries(parse(path)?.hooks ?? {}).flatMap(([event, groups]) => groups.flatMap(group => group.hooks.map(hook => ({ event, matcher: group.matcher ?? null, ...hook }))))
}

function place(root) {
  for (const [path, data] of files) { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), data) }
  return root
}

function captureStatic() {
  const fields = path => { try { return parseFrontmatter(files.get(path).toString('utf8').replace(/^\uFEFF/, '').replace(/\r\n/g, '\n')).fields } catch (error) { return { error: error.message } } }
  const named = pattern => [...files.keys()].filter(path => pattern.test(path)).sort().map(path => ({ path, ...fields(path) }))
  const catalog = path => JSON.parse(gitText(repo, commit, path)).plugins.find(entry => entry.name === args.name) ?? null
  save('static.json', {
    source, digest: listDigest(files), manifests: { claude: parse('.claude-plugin/plugin.json'), codex: parse('.codex-plugin/plugin.json') },
    catalogs: { claude: catalog('.claude-plugin/marketplace.json'), codex: catalog('.agents/plugins/marketplace.json') },
    hooks: { claude: registered('claude'), codex: registered('codex') },
    skills: named(/^skills\/[^/]+\/SKILL\.md$/), commands: named(/^(commands|adapters\/claude-commands)\/[^/]+\.md$/), agents: named(/^agents\/[^/]+\.md$/),
    modes: Object.fromEntries([...new Set(tree.map(entry => entry.mode))].map(mode => [mode, tree.filter(entry => entry.mode === mode).length])),
    files: Object.fromEntries([...files].map(([path, data]) => [path, sha256(data)]))
  })
}

// 端末ごとに違う場所を、記号に置き換える。
const neutral = (text, places) => places.reduce((result, [path, label]) => [path, path.replaceAll('\\', '/'), path.replaceAll('\\', '\\\\'), windows ? path.replace(/^([A-Z]):/, (_, drive) => '/' + drive.toLowerCase()).replaceAll('\\', '/') : path].reduce((part, form) => part.replaceAll(form, label), result), text)

// 画面に出る時刻と、ホームからの相対の一時フォルダを消す。
const steady = text => text.replace(/~[\\/]\S*[\\/]v100 空白-\w+/g, '<tmp>').replace(/\b\d{1,2}:\d{2}\b/g, '<時刻>').replace(/─{10,}/g, '──────')

const scenarios = async () => existsSync(join(folder, 'scenarios.mjs')) ? await import(pathToFileURL(join(folder, 'scenarios.mjs'))) : {}
// matcher が見る値は、イベントで違う。
const subject = event => event.tool_name ?? (event.hook_event_name === 'SessionStart' ? event.source : event.hook_event_name === 'SessionEnd' ? event.reason : undefined)
// 架空の鍵など、記録に残さない値を記号に替える。
const masked = (text, secrets = []) => secrets.reduce((result, secret) => result.replaceAll(secret, '<架空の鍵>'), text)
const listed = root => existsSync(root) ? readdirSync(root, { recursive: true, withFileTypes: true }).filter(entry => !entry.isDirectory()).map(entry => join(entry.parentPath, entry.name).slice(root.length + 1).replaceAll('\\', '/')).sort() : []

function repository(root, build) {
  mkdirSync(root, { recursive: true })
  const env = { ...process.env, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: join(root, '..', 'gitconfig') }
  const git = (...line) => execFileSync('git', ['-c', 'user.name=Example', '-c', 'user.email=example@example.invalid', '-c', 'core.autocrlf=false', ...line], { cwd: root, env, encoding: 'utf8' }).trim()
  const put = (path, text) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), text) }
  build({ git, put, root })
}

async function captureEvents() {
  const { repositories, events, secrets, trim = text => text, state = () => true } = await scenarios()
  const root = realpathSync.native(mkdtempSync(join(tmpdir(), 'baseline 空白-')))
  try {
    const plugin = place(join(root, 'plugin'))
    const results = []
    for (const { id, host, repository: name, input, home: shared = id, env = {}, prepare = () => {} } of events) {
      // home が同じ入力は、同じホームと同じリポジトリで続けて動かす。
      const cwd = join(root, shared)
      const home = join(root, 'home', shared)
      mkdirSync(home, { recursive: true })
      if (!existsSync(cwd)) repository(cwd, repositories[name])
      prepare({ home, cwd, plugin })
      const event = input(cwd, windows)
      const matched = registered(host).filter(hook => hook.event === event.hook_event_name && (!hook.matcher || hook.matcher === '*' || new RegExp(`^(?:${hook.matcher})$`).test(subject(event))))
      for (const hook of matched) {
        // Claude Code は Windows で Git Bash、Linux で sh から起こす。Codex はセッションのシェルから起こす。
        const shell = windows ? 'C:\\Program Files\\Git\\bin\\bash.exe' : '/bin/sh'
        const root_ = windows ? plugin.replaceAll('\\', '/') : plugin
        const start = process.hrtime.bigint()
        const run = spawnSync(shell, ['-c', hook.command], { cwd, input: JSON.stringify(event), encoding: 'utf8', timeout: 60000, env: { ...process.env, HOME: home, USERPROFILE: home, CLAUDE_CONFIG_DIR: join(home, '.claude'), CODEX_HOME: join(home, '.codex'), CLAUDE_PLUGIN_DATA: join(home, 'data'), PLUGIN_DATA: join(home, 'data'), CLAUDE_PLUGIN_ROOT: root_, PLUGIN_ROOT: root_, CLAUDE_PROJECT_DIR: cwd, ...env } })
        const places = [[cwd, '<repo>'], [plugin, '<plugin>'], [home, '<home>'], [root, '<tmp>']]
        const clean = text => masked(neutral(trim(text), places), secrets)
        results.push({
          id, host, repository: name, event: JSON.parse(clean(JSON.stringify(event))), command: hook.command,
          exit: run.status, milliseconds: Number((process.hrtime.bigint() - start) / 1000000n), stdout: clean(run.stdout), stderr: clean(run.stderr),
          ...(listed(home).filter(state).length && { state: listed(home).filter(state) })
        })
      }
      if (!matched.length) results.push({ id, host, repository: name, event: JSON.parse(masked(neutral(trim(JSON.stringify(event)), [[cwd, '<repo>']]), secrets)), command: null })
    }
    save(`events-${windows ? 'windows' : 'linux'}.json`, { source, environment, results })
  } finally { rmSync(root, { recursive: true, force: true }) }
}

async function captureHost() {
  const { openHost } = await import('../v100/hosts/session.mjs')
  const { repositories, sessions = [], screens: looks = [], secrets } = await scenarios()
  const temp = realpathSync.native(mkdtempSync(join(tmpdir(), 'baseline-')))
  const host = await openHost(args.host, place(join(temp, 'plugin')), { name: args.name })
  try {
    const discovered = await host.discover()
    const results = []
    for (const { id, repository: name, steps, look, prompt } of sessions.filter(item => item.host === args.host)) {
      for (const entry of readdirSync(host.cwd)) if (entry !== '.git') rmSync(join(host.cwd, entry), { recursive: true, force: true })
      rmSync(join(host.cwd, '.git'), { recursive: true, force: true })
      repository(host.cwd, repositories[name])
      const { code, sent, shown, events } = await host.run(steps(host.cwd), { prompt })
      const hooks = events.filter(event => event.type === 'system' && /^hook_/.test(event.subtype ?? '')).map(({ subtype, hook_event, exit_code, outcome, stdout, stderr }) => ({ subtype, hook_event, exit_code, outcome, stdout, stderr })).filter(event => event.subtype === 'hook_response')
      const places = [[host.cwd, '<repo>'], [host.root, '<tmp>']]
      results.push(JSON.parse(masked(neutral(JSON.stringify({ id, repository: name, exit: code, hooks, model: Object.fromEntries(look.map(text => [text, sent.includes(JSON.stringify(text).slice(1, -1))])), user: { informational: shown } }), places), secrets)))
    }
    const screens = []
    for (const { id, repository: name, steps, wait } of looks.filter(item => item.host === args.host)) {
      for (const entry of readdirSync(host.cwd)) rmSync(join(host.cwd, entry), { recursive: true, force: true })
      repository(host.cwd, repositories[name])
      const screen = await host.screen(steps(host.cwd), wait, { seconds: 25 })
      screens.push({ id, repository: name, wait, found: screen === null ? null : screen.includes(wait), screen: screen === null ? '画面を読む道具が無いので、採っていない' : steady(neutral(screen, [[host.cwd, '<repo>'], [host.root, '<tmp>']])) })
    }
    save(`host-${args.host}-${windows ? 'windows' : 'linux'}.json`, { source, environment: { ...environment, host: host.version }, discovered, trust: host.hooks && { before: host.hooks.before.hooks.map(hook => hook.trustStatus), warnings: host.hooks.before.warnings }, results, screens })
  } finally {
    host.close()
    rmSync(temp, { recursive: true, force: true })
  }
}

if (args.part === 'static') captureStatic()
else if (args.part === 'events') await captureEvents()
else if (args.part === 'host') await captureHost()
else throw Error('--part は static・events・host のどれか')
