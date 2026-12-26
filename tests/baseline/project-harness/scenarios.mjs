// 旧構成の project-harness の基準に使う、合成の検体と入力。
const state = '.agent/references/.sync-state.json'
function harness({ git, put }, { commits = 0, file = 'src/index.js', text = base => JSON.stringify({ last_synced_commit: base }), } = {}) {
  git('init', '-q', '-b', 'main')
  put('src/index.js', '0\n')
  git('add', '.')
  git('commit', '-qm', '初版')
  put(state, text(git('rev-parse', 'HEAD')) + '\n')
  git('add', '.')
  git('commit', '-qm', '同期')
  for (let i = 1; i <= commits; i++) { put(file, `${i}\n`); git('add', '.'); git('commit', '-qm', `変更 ${i}`) }
}

export const repositories = {
  // ハーネスの無いリポジトリ
  plain({ git, put }) { git('init', '-q', '-b', 'main'); put('src/index.js', '0\n'); git('add', '.'); git('commit', '-qm', '初版') },
  fresh: tools => harness(tools),
  // 既定の 10 件に届いた
  stale: tools => harness(tools, { commits: 11 }),
  // 案件の文書だけが変わった
  documents: tools => harness(tools, { commits: 11, file: '.agent/references/notes.md' }),
  // 閾値を 2 にしてある
  threshold: tools => harness(tools, { commits: 3, text: base => JSON.stringify({ last_synced_commit: base, threshold_commits: 2 }) }),
  // 状態のファイルが壊れている、履歴に無いコミットを指す
  broken: tools => harness(tools, { commits: 11, text: () => '{' }),
  unreachable: tools => harness(tools, { commits: 11, text: () => JSON.stringify({ last_synced_commit: '0123456789abcdef0123456789abcdef01234567' }) })
}

const start = (host, repository, source = 'startup') => ({ id: `${host}-${source}-${repository}`, host, repository, input: cwd => ({ session_id: 'sample', cwd, hook_event_name: 'SessionStart', source }) })
export const events = [
  ...['stale', 'fresh', 'plain', 'documents', 'threshold', 'broken', 'unreachable'].map(repository => start('claude', repository)),
  start('claude', 'stale', 'resume'), start('claude', 'stale', 'clear'), start('claude', 'stale', 'compact'),
  ...['stale', 'fresh', 'plain', 'threshold'].map(repository => start('codex', repository)),
  start('codex', 'stale', 'resume')
]

const notice = '最終同期から 10 コミット以上進行しています'
export const sessions = ['claude', 'codex'].flatMap(host => ['stale', 'fresh'].map(repository => ({ id: `${host}-${repository}`, host, repository, look: [notice, 'harness-update'], steps: () => [{ text: 'done' }] })))
