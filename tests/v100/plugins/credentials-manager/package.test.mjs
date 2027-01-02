// credentials-manager の配布物の中身。入口の名前と説明が移行前と同じこと、登録・文書・部品の一覧が食い違わないこと、検出の処理が読むだけであること。
// 期待の根拠: 移行前の基準（tests/baseline/credentials-manager/static.json）、旧構成に同梱の回帰試験の 18 群（文書の表と matcher の突き合わせ）。
import assert from 'node:assert/strict'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { test } from 'node:test'
import { registrations } from '../../support/fire.mjs'
import { packaged } from '../../support/packaged.mjs'
import { repository } from '../../support/repo.mjs'
import { name, part, plugin } from './support.mjs'

const read = (...path) => readFileSync(join(...path), 'utf8')
const before = JSON.parse(read(repository, 'tests/baseline', name, 'static.json'))
const targets = ['portable', 'codex', 'copilot', 'claude-code']
// frontmatter の 1 行の値。
function field(text, key) {
  const value = new RegExp(`^${key}: (.+)$`, 'm').exec(text.split('\n---')[0])?.[1]
  return value?.startsWith('"') ? JSON.parse(value) : value
}

test('V100-07 Skill の名前と説明が、どの配布先でも移行前と同じ。コマンドは Claude Code 版だけにある', () => {
  const wanted = before.skills.map(({ name, description }) => [name, description])
  for (const target of targets) {
    const root = packaged(name, target)
    assert.deepEqual(readdirSync(join(root, 'skills')).sort().map(skill => { const text = read(root, 'skills', skill, 'SKILL.md'); return [field(text, 'name'), field(text, 'description')] }), wanted, target)
    assert.equal(existsSync(join(root, 'commands')), target === 'claude-code', target)
  }
  // フックの無い配布先の説明に、動かない注意喚起を書かない。
  for (const target of ['copilot', 'portable']) assert.doesNotMatch(JSON.parse(read(packaged(name, target), 'plugin.json')).description, /注意喚起|通知|検出/, target)
  const [command, ...others] = before.commands, text = read(plugin, 'commands/manage.md')
  assert.deepEqual(others, [])
  assert.deepEqual([readdirSync(join(plugin, 'commands')), field(text, 'description'), field(text, 'argument-hint')], [['manage.md'], command.description, command['argument-hint']])
})

// 平文の認証情報を置くので、ほかの作業ファイルと違って、除外の設定に入っていなければ止める（利用者の決定。inventory-ignore-stops.md の停-12〜20）。
test('V100-14 保管先の場所と、止まる決まり・値を扱わない決まりが、どの配布先の文書にもある', () => {
  const places = ['<repo_root>/.claude/.local/plugins/credentials-manager/credentials.json', '~/.claude/.local/plugins/credentials-manager/credentials.json']
  const rules = {
    'skills/credentials-manager/references/operations.md': [/途中にリンクがある、.*場合は停止する/, /`git ls-files -- \.claude\/\.local\/` が空であることも必要/, /除外・追跡状況を確認できない場合は処理を停止する/, /上書きしない退避先と Git 除外を確認する。.*失敗時は中止する/],
    'skills/credentials-manager/references/claude-store.md': [/除外・追跡状況を確認する。設定不備を警告だけで済ませず停止する/],
    'skills/credentials-manager/references/security.md': [/Git 除外・追跡の検査が通らない場合、書き込み・退避・修復を行わない/],
    'skills/credentials-manager/README.md': [/除外・追跡状況が不明な場合、.*停止します/],
    'references/templates/rules/security/credentials-management.md': [/個別承認と Git 除外・追跡状況を確認する/, /確認不能の場合、照合、保存、適用、変更を行わない/],
    // OS の保管先を変えるのは本人だけ。値を受け取ったら止まる。知らせだけで、既存の JSON を選ばない。
    'skills/credentials-manager/SKILL.md': [/エージェントは `--apply` を実行せず/, /実値を受け取った場合は再掲・記録・処理せず停止する/, /フック通知・通信の依頼・候補の検出だけでは旧保管先を選択しない/],
    'skills/credentials-reader/SKILL.md': [/エージェントは `--apply` を実行せず/, /実値を受け取った場合は再掲・記録・処理せず停止する/, /フック通知・通信の依頼・候補の検出だけでは旧保管先を選択しない/],
    'skills/local-vault/SKILL.md': [/エージェントは `--apply` を実行しない/, /実値が渡された場合は再掲・記録・処理せず停止する/],
    'skills/credentials-reader/references/claude-store.md': [/秘密を含む JSON の読み取り結果をエージェントに渡さない/, /非対話・対象不明・権限不足なら停止する/],
    'skills/credentials-reader/references/auto-match.md': [/完全一致の候補が 1 件でも自動適用しない/],
    'references/local-vault.md': [/利用者が非公開端末で実行するまで OS 保管先を開かない/, /末尾に `--apply` を追加し、自身で実行する/],
    'references/completion-checklist.md': [/実際の Git 除外と未追跡を確認した/],
    'README.md': [/Git の除外の対象で、.*確認できなければ、保管先を開かずに止まります/]
  }
  for (const target of targets) {
    for (const [path, texts] of Object.entries(rules)) for (const wanted of texts) assert.match(read(packaged(name, target), path), wanted, `${target} ${path}`)
    for (const path of ['README.md', 'skills/credentials-manager/references/operations.md']) for (const place of places) assert.ok(read(packaged(name, target), path).includes(place), `${target} ${path}: ${place}`)
  }
  assert.match(read(plugin, 'commands/manage.md'), /入力に値があれば復唱・転送せず停止する/)
})

test('V100-07 道具を使う直前に起きる道具と、文書の表にある道具が同じ', () => {
  const tools = host => registrations(name, host).find(({ event }) => event === 'PreToolUse').matcher.split('|').map(tool => tool.replace('mcp__.*', 'mcp__*'))
  // 節の中の表の、1 列目にある道具の名前。
  const listed = (path, heading, next) => {
    const section = read(plugin, path).split(heading)[1]?.split(next)[0] ?? ''
    return [...new Set(section.split('\n').filter(line => line.startsWith('|')).flatMap(line => [...line.split('|')[1].matchAll(/`(mcp__\*|apply_patch|[A-Z][A-Za-z]+)`/g)].map(([, tool]) => tool)))].sort()
  }
  assert.deepEqual(listed('references/templates/rules/security/credentials-management.md', '\n### 1.3 ', '\n認証情報系ファイル'), tools('claude').sort())
  assert.deepEqual(listed('references/detection.md', '\n## 1. ', '\n## 2. '), [...new Set([...tools('claude'), ...tools('codex')])].sort())
})

test('V100-07 登録した道具は、どれも判定の対象になる', async () => {
  const { run } = await part('scripts/hooks/tool-check.mjs')
  for (const host of ['claude', 'codex']) for (const tool of registrations(name, host).find(({ event }) => event === 'PreToolUse').matcher.split('|')) {
    assert.notEqual(run({ tool: tool.replace('mcp__.*', 'mcp__a__b'), input: {} }).status, 'skipped', `${host} ${tool}`)
  }
})

test('V100-07 機能の一覧に書いた部品が、実際に読み込むものと同じ', () => {
  const { features } = JSON.parse(read(repository, 'sources', name, 'core/features.json'))
  // 相対の場所を書いた文字列（import と new URL）をたどる。
  const uses = (file, seen = new Set()) => {
    for (const [, path] of read(plugin, file).matchAll(/'(\.\.?\/[^'\n]+\.(?:mjs|md))'/g)) {
      const found = relative(plugin, resolve(plugin, dirname(file), path)).replaceAll('\\', '/')
      if (!seen.has(found)) { seen.add(found); if (found.endsWith('.mjs')) uses(found, seen) }
    }
    return seen
  }
  assert.deepEqual(Object.keys(features), ['start-notice', 'prompt-check', 'tool-check'])
  for (const [feature, { module, requires }] of Object.entries(features)) {
    const found = uses(module)
    found.delete(module)
    assert.deepEqual([...found].sort(), requires, feature)
    for (const path of [module, ...requires]) for (const target of ['claude-code', 'codex']) assert.ok(existsSync(join(packaged(name, target), path)), `${target} ${path}`)
  }
})

test('V100-07 検出の処理は、Node.js の標準機能だけで動き、外部の命令・通信・書き込み・環境変数を使わない', () => {
  const folder = join(plugin, 'scripts/hooks')
  assert.deepEqual(readdirSync(folder).sort(), ['files.mjs', 'prompt-check.mjs', 'result.mjs', 'secrets.mjs', 'start-notice.mjs', 'tool-check.mjs'])
  for (const file of readdirSync(folder)) {
    const code = read(folder, file).replace(/^\s*\/\/.*$/gm, '')
    // 開始時の注意が、規則のひな形の有無を確かめるところだけが、ファイルの操作。
    assert.deepEqual([...code.matchAll(/from '(node:[^']+|[a-z][^']*)'/g)].map(([, from]) => from), file === 'start-notice.mjs' ? ['node:fs'] : [], file)
    if (file === 'start-notice.mjs') assert.match(code, /import \{ existsSync \} from 'node:fs'/)
    assert.doesNotMatch(code, /child_process|\bspawn|\bexecFile|\bfetch\(|\brequire\(|\beval\(|new Function|process\.env|globalThis/, file)
  }
})
