// 旧構成の extension-toolkit の基準に使う、合成の検体と入力。
const json = value => JSON.stringify(value, null, 2) + '\n'
const manifests = (put, name, version) => { for (const host of ['claude', 'codex']) put(`plugins/${name}/.${host}-plugin/plugin.json`, json({ name, version })) }
const skill = 'plugins/demo/skills/demo/SKILL.md'

function initial({ git, put }) {
  git('init', '-q', '-b', 'main')
  manifests(put, 'demo', '1.0.0')
  put(skill, '---\nname: demo\ndescription: 検体\n---\n\n検体。\n')
  put('memo.txt', '本文\n')
  git('add', '.')
  git('commit', '-qm', '初版')
}

export const repositories = {
  // 変更なし
  clean: initial,
  // 版を上げずに、プラグインのファイルを変えて索引に入れた
  stale(tools) { initial(tools); tools.put(skill, '---\nname: demo\ndescription: 検体\n---\n\n変えた。\n'); tools.git('add', '.') },
  // 版を上げて索引に入れた
  raised(tools) { initial(tools); tools.put(skill, '---\nname: demo\ndescription: 検体\n---\n\n変えた。\n'); manifests(tools.put, 'demo', '1.0.1'); tools.git('add', '.') },
  // プラグインの無いリポジトリ
  unrelated({ git, put }) { git('init', '-q', '-b', 'main'); put('src/index.js', '1\n'); git('add', '.'); git('commit', '-qm', '初版') }
}

const path = (cwd, file, windows) => windows ? `${cwd}\\${file.replaceAll('/', '\\')}` : `${cwd}/${file}`
const claude = (id, repository, tool, input) => ({ id, host: 'claude', repository, input: (cwd, windows) => ({ session_id: 'sample', cwd, hook_event_name: 'PreToolUse', tool_name: tool, tool_input: input(cwd, windows) }) })
const codex = (id, repository, tool, command) => ({ id, host: 'codex', repository, input: cwd => ({ session_id: 'sample', cwd, hook_event_name: 'PreToolUse', tool_name: tool, tool_input: { command } }) })
const stop = (id, host, repository) => ({ id, host, repository, input: cwd => ({ session_id: 'sample', cwd, hook_event_name: 'Stop', stop_hook_active: false }) })
const patch = file => `*** Begin Patch\n*** Update File: ${file}\n@@\n-検体。\n+変えた。\n*** End Patch`

export const events = [
  claude('claude-edit-skill', 'clean', 'Edit', (cwd, windows) => ({ file_path: path(cwd, skill, windows), old_string: '検体。', new_string: '変えた。' })),
  claude('claude-write-other', 'clean', 'Write', (cwd, windows) => ({ file_path: path(cwd, 'memo.txt', windows), content: 'x' })),
  claude('claude-notebook', 'clean', 'NotebookEdit', (cwd, windows) => ({ notebook_path: path(cwd, 'plugins/demo/evals/a.ipynb', windows), new_source: 'x' })),
  claude('claude-commit-stale', 'stale', 'Bash', () => ({ command: 'git commit -m 変更' })),
  claude('claude-commit-raised', 'raised', 'Bash', () => ({ command: 'git commit -m 変更' })),
  claude('claude-commit-powershell', 'stale', 'PowerShell', () => ({ command: 'git commit -m 変更' })),
  claude('claude-commit-other', 'stale', 'Bash', () => ({ command: 'git status' })),
  stop('claude-stop-stale', 'claude', 'stale'),
  stop('claude-stop-clean', 'claude', 'clean'),
  stop('claude-stop-unrelated', 'claude', 'unrelated'),
  codex('codex-edit-skill', 'clean', 'apply_patch', patch(skill)),
  codex('codex-edit-other', 'clean', 'apply_patch', patch('memo.txt')),
  codex('codex-commit-stale', 'stale', 'Bash', 'git commit -m 変更'),
  codex('codex-commit-raised', 'raised', 'Bash', 'git commit -m 変更'),
  stop('codex-stop-stale', 'codex', 'stale'),
  stop('codex-stop-clean', 'codex', 'clean')
]

const advice = '推奨スキル'
const commit = 'version が HEAD より増加していません'
const stopWarning = 'バージョン更新漏れの可能性'
export const sessions = [
  {
    id: 'claude-all', host: 'claude', repository: 'stale', look: [advice, commit, stopWarning],
    steps: cwd => [{ tool: 'Write', input: { file_path: `${cwd}/plugins/demo/skills/demo/references/new.md`, content: 'x\n' } }, { tool: 'Bash', input: { command: 'git commit -m 変更' } }, { text: 'done' }]
  },
  {
    id: 'codex-all', host: 'codex', repository: 'stale', look: ['次のスキルの手順を確認してください', 'コミット前にプラグインの版を', '配布物の版に不整合があります'],
    steps: () => [{ patch: '*** Begin Patch\n*** Add File: plugins/demo/skills/demo/references/new.md\n+x\n*** End Patch' }, { tool: 'exec_command', input: { cmd: 'git commit -m 変更', login: false } }, { text: 'done' }]
  }
]

// 応答の終わりの警告が、利用者の画面に出るか。
export const screens = [
  { id: 'claude-stop', host: 'claude', repository: 'stale', wait: stopWarning, steps: () => [{ text: 'done' }] },
  { id: 'codex-stop', host: 'codex', repository: 'stale', wait: '配布物の版に不整合があります', steps: () => [{ text: 'done' }] }
]
