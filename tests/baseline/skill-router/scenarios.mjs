// 旧構成の skill-router の基準に使う、合成の検体と入力。導入済みのプラグインは、一時のホームの中に作る。
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
export const repositories = { plain({ git, put }) { git('init', '-q', '-b', 'main'); put('README.md', '本文\n'); git('add', '.'); git('commit', '-qm', '初版') } }
// 実行環境の中身は多いので、置き場の並びだけを残す。
export const state = path => !/\/\.venv\/(?!pyvenv\.cfg)/.test(path)

const skills = {
  'write-minutes': '会議の文字起こしから議事録を作成する。「議事録を作って」「会議のメモをまとめて」で使う。',
  'convert-slides': 'Markdown をスライドの PPTX に変換する。「スライドに変換して」「PPTX にして」で使う。'
}
function installed({ home }, { enabled = true } = {}) {
  const put = (path, text) => { mkdirSync(dirname(join(home, path)), { recursive: true }); writeFileSync(join(home, path), text) }
  for (const host of ['claude', 'codex']) {
    const place = `.${host}/plugins/cache/market/demo/1.0.0`
    put(`${place}/.${host}-plugin/plugin.json`, JSON.stringify({ name: 'demo', version: '1.0.0', description: '検体', ...(host === 'codex' && { skills: './skills/' }) }))
    for (const [name, description] of Object.entries(skills)) put(`${place}/skills/${name}/SKILL.md`, `---\nname: ${name}\ndescription: ${description}\n---\n\n検体。\n`)
  }
  put('.claude/plugins/installed_plugins.json', JSON.stringify({ version: 2, plugins: { 'demo@market': [{ scope: 'user', installPath: join(home, '.claude/plugins/cache/market/demo/1.0.0'), version: '1.0.0' }] } }))
  put('.claude/settings.json', JSON.stringify({ enabledPlugins: { 'demo@market': enabled } }))
  put('.codex/config.toml', `[plugins."demo@market"]\nenabled = ${enabled}\n`)
}

const start = (host, home, source = 'startup', more = {}) => ({ id: `${host}-${home}-${source}`, host, home: `${host}-${home}`, repository: 'plain', ...more, input: cwd => ({ session_id: 'sample', cwd, hook_event_name: 'SessionStart', source }) })
const ask = (host, home, id, prompt) => ({ id: `${host}-${home}-${id}`, host, home: `${host}-${home}`, repository: 'plain', input: cwd => ({ session_id: 'sample', cwd, hook_event_name: 'UserPromptSubmit', prompt }) })
export const events = ['claude', 'codex'].flatMap(host => [
  // 導入済みのプラグインがある
  start(host, 'installed', 'startup', { prepare: installed }), ask(host, 'installed', 'match', '会議の文字起こしから議事録を作って'), ask(host, 'installed', 'none', '天気を教えて'), start(host, 'installed', 'clear'),
  // 索引が無いまま入力した
  ask(host, 'unindexed', 'match', '会議の文字起こしから議事録を作って'),
  // 無効にしてある
  start(host, 'disabled', 'startup', { prepare(places) { installed(places); for (const path of ['data', '.codex/.local/plugins/skill-router']) { mkdirSync(join(places.home, path), { recursive: true }); writeFileSync(join(places.home, path, 'disabled'), '') } } }),
  ask(host, 'disabled', 'match', '会議の文字起こしから議事録を作って')
])

// 探すのは、通知の標識。スキルの名前だけだと、入力の文と一覧にもあるので、届かなくても見つかる。
// prompt は、スキルの説明文に引用してある言い方。example は、評価例にだけある言い方。
const lines = { prompt: 'インデックスを再構築', example: 'skill-router の状態を表示して、推薦を無効にして' }
export const sessions = ['claude', 'codex'].flatMap(host => Object.entries(lines).map(([id, prompt]) => ({ id: `${host}-${id}`, host, repository: 'plain', look: ['[skill-router'], prompt, steps: () => [{ text: 'done' }] })))
