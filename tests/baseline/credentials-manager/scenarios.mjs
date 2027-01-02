// 旧構成の credentials-manager の基準に使う、合成の検体と入力。鍵の形の値は架空で、記録では記号に替える。
const token = 'gh' + 'p_' + 'A1b2'.repeat(9)
const bearer = 'Bearer ' + 'c3D4'.repeat(6)
const pem = '-----BEGIN ' + 'PRIVATE KEY-----'
export const secrets = [token, bearer, pem]
export const repositories = { plain({ git, put }) { git('init', '-q', '-b', 'main'); put('README.md', '本文\n'); git('add', '.'); git('commit', '-qm', '初版') } }

const path = (cwd, file, windows) => windows ? `${cwd}\\${file.replaceAll('/', '\\')}` : `${cwd}/${file}`
const event = (id, host, fields) => ({ id: `${host}-${id}`, host, repository: 'plain', input: (cwd, windows) => ({ session_id: 'sample', cwd, ...(typeof fields === 'function' ? fields(cwd, windows) : fields) }) })
const start = host => event('start', host, { hook_event_name: 'SessionStart', source: 'startup' })
const prompt = (id, host, text) => event(`prompt-${id}`, host, { hook_event_name: 'UserPromptSubmit', prompt: text })
const tool = (id, host, name, input) => event(id, host, (cwd, windows) => ({ hook_event_name: 'PreToolUse', tool_name: name, tool_input: typeof input === 'function' ? input(cwd, windows) : input }))
const file = (id, name, target, fields = {}) => tool(id, 'claude', name, (cwd, windows) => ({ file_path: path(cwd, target, windows), ...fields }))

export const events = [
  start('claude'), start('codex'),
  prompt('plain', 'claude', '仕様を読んで要約して'), prompt('token', 'claude', `この鍵 ${token} を使って`), prompt('bearer', 'claude', bearer), prompt('pem', 'claude', pem), prompt('token', 'codex', `この鍵 ${token} を使って`),
  tool('bash-plain', 'claude', 'Bash', { command: 'git status' }), tool('bash-curl', 'claude', 'Bash', { command: 'curl https://example.com' }), tool('bash-export', 'claude', 'Bash', { command: 'export API_TOKEN=x' }),
  tool('bash-unrelated-export', 'claude', 'Bash', { command: 'export LANG=C' }), tool('bash-dotenv', 'claude', 'Bash', { command: 'cat .env' }), tool('bash-token', 'claude', 'Bash', { command: `echo ${token}` }),
  tool('powershell-irm', 'claude', 'PowerShell', { command: 'irm https://example.com' }), tool('powershell-env', 'claude', 'PowerShell', { command: "$env:API_KEY = 'x'" }),
  file('read-dotenv', 'Read', '.env'), file('read-example', 'Read', '.env.example'), file('read-plain', 'Read', 'README.md'),
  file('write-token', 'Write', 'memo.txt', { content: `鍵 ${token}` }), file('write-plain', 'Write', 'memo.txt', { content: '本文' }), file('edit-pem', 'Edit', 'server.pem', { old_string: 'a', new_string: 'b' }),
  tool('notebook', 'claude', 'NotebookEdit', (cwd, windows) => ({ notebook_path: path(cwd, 'a.ipynb', windows), new_source: bearer })),
  tool('grep-dotenv', 'claude', 'Grep', { pattern: 'x', glob: '**/{.env,*.pem}' }), tool('grep-plain', 'claude', 'Grep', { pattern: 'password', glob: '*.md' }), tool('glob-key', 'claude', 'Glob', { pattern: '**/id_rsa' }),
  tool('webfetch', 'claude', 'WebFetch', { url: 'https://example.com', prompt: 'x' }), tool('mcp', 'claude', 'mcp__server__read', {}), tool('other', 'claude', 'TodoWrite', { todos: [] }),
  tool('bash-curl', 'codex', 'Bash', { command: 'curl https://example.com' }), tool('bash-plain', 'codex', 'Bash', { command: 'git status' }), tool('mcp', 'codex', 'mcp__server__read', {}),
  tool('patch-dotenv', 'codex', 'apply_patch', { command: '*** Begin Patch\n*** Add File: .env\n+A=1\n*** End Patch' }), tool('patch-token', 'codex', 'apply_patch', { command: `*** Begin Patch\n*** Add File: memo.txt\n+${token}\n*** End Patch` }),
  tool('patch-plain', 'codex', 'apply_patch', { command: '*** Begin Patch\n*** Add File: memo.txt\n+本文\n*** End Patch' })
]

const network = '外部通信 / 認証付きクライアント'
export const sessions = [
  { id: 'claude-tool', host: 'claude', repository: 'plain', look: ['認証情報を自動適用しません', network], steps: () => [{ tool: 'Bash', input: { command: 'curl --version' } }, { text: 'done' }] },
  { id: 'claude-prompt', host: 'claude', repository: 'plain', look: ['認証情報パターンを検出'], prompt: `この鍵 ${token} を使って`, steps: () => [{ text: 'done' }] },
  { id: 'codex-tool', host: 'codex', repository: 'plain', look: ['認証情報の実値は入力・表示・記録しない', network], steps: () => [{ tool: 'exec_command', input: { cmd: 'curl --version', login: false } }, { text: 'done' }] },
  { id: 'codex-prompt', host: 'codex', repository: 'plain', look: ['認証情報パターンを検出'], prompt: `この鍵 ${token} を使って`, steps: () => [{ text: 'done' }] }
]
