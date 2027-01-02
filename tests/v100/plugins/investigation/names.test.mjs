// Which words stop a text that leaves, which ones a person decides about, and which ones pass.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { openRepository } from '../../../../distributions/claude-code/investigation/scripts/ledger/git.mjs'
import { namesIn } from '../../../../distributions/claude-code/investigation/scripts/ledger/names.mjs'
import { git, project } from './helper.mjs'

const repo = { privateNames: () => ['acme', 'warehouse-core'], authors: () => [], hasCommit: () => false, holds: () => false, remotes: () => [{ host: 'github.com', path: 'acme/warehouse-core' }], paths: () => ['src/OrderExporter.cs', 'next.config.js', 'docs/api'] }
const check = (text, { question, evidence = [], strict } = {}) => {
  const { stop, look } = namesIn(text, { ledger: { origin: '', request: '', evidence, questions: [{ id: 'Q1', text: 'q', ...question }] }, hits: [] }, new Map([['', repo]]), { strict })
  return { stop, look }
}
const clean = { stop: [], look: [] }

test('what only looks like an address, a machine or a file of the project passes', () => {
  for (const text of ['react@18.2.0 and vue@3.4.1 differ', 'Put it into .env.local or settings.local.json', String.raw`Install to C:\Program Files\Git\bin or C:/Windows/System32`, 'Set next.config.js to standalone', 'It listens on 127.0.0.1 and 0.0.0.0'])
    assert.deepEqual(check(text), clean, text)
  // The same shapes, when they do name something.
  for (const [text, name] of [['Write to ops@shop-mail.jp', 'ops@shop-mail.jp'], ['Does db01.local answer?', 'db01.local'], [String.raw`See C:\work\secret\a.txt`, String.raw`C:\work\secret\a.txt`], ['Is OrderExporter.cs right?', 'OrderExporter.cs'], ['Does 10.1.2.3 answer?', '10.1.2.3']])
    assert.deepEqual(check(text).stop, [name], text)
})

// A project may hold these files too, but their names tell nothing about it.
test('files that everybody has, and helpers that write code, name no project', () => {
  const common = ['package-lock.json', 'pnpm-lock.yaml', 'CLAUDE.md', 'AGENTS.md', 'SKILL.md', 'hooks.json', 'plugin.json', '.mcp.json', '.claude/settings.json', 'conf/nginx.conf', 'dependabot.yml', 'deployment.yaml', 'mkdocs.yml', 'src/service-worker.js'], authors = ['Claude', 'Claude Opus 5.6', 'copilot-swe-agent[bot]', 'Codex', 'Azure Pipelines', 'Docker']
  const seen = (text, people = []) => namesIn(text, { ledger: { origin: '', request: '', evidence: [], questions: [] }, hits: [] }, new Map([['', { ...repo, paths: () => [...common, 'src/nightly_close.sh'], authors: () => [...authors, ...people] }]]))
  for (const text of [...common.map(path => path.split('/').at(-1) + ' の書式は'), 'Claude Code の Plugin と Codex CLI の違いは', 'Docker Compose と Azure Pipelines']) assert.deepEqual(seen(text).stop, [], text)
  assert.deepEqual([seen('CLAUDE.md と hooks.json の書式は'), seen('git@github.com: Permission denied (publickey)')], [{ stop: [], look: [], told: [] }, { stop: [], look: ['github.com'], told: [] }])
  for (const [text, name] of [['nightly_close.sh は', 'nightly_close.sh'], ['Claude Dupont に聞く', 'Claude Dupont'], ['git@git.acme-shop.test: denied', 'git@git.acme-shop.test'], ['db01.intra に', 'db01.intra'], ['fd12:3456:789a::1 に', 'fd12:3456:789a::1'], ['ａｃｍｅ の件', 'acme']]) assert.ok(seen(text, ['Claude Dupont']).stop.includes(name), text)
  const ticket = namesIn('ＰＲＯＪ－７７ の件', { ledger: { origin: 'PROJ-77', request: '', evidence: [], questions: [] }, hits: [] }, new Map([['', repo]])); assert.deepEqual(ticket.stop, ['PROJ-77'])
})

// 山田町 is a place. The whole name is a person.
test('a family name alone is shown, and a whole name stops the text', () => {
  const seen = text => { const { stop, look } = namesIn(text, { ledger: { origin: '', request: '', evidence: [], questions: [] }, hits: [] }, new Map([['', { ...repo, authors: () => ['山田 太郎', '佐藤花子', 'Taro Yamada'] }]])); return [stop, look] }
  assert.deepEqual([seen('山田町への配送'), seen('佐藤様のご注文'), seen('Yamada さん')], [[[], ['山田']], [[], ['佐藤']], [[], ['Yamada']]])
  assert.deepEqual([seen('山田 太郎さん')[0], seen('山田太郎さん')[0], seen('佐藤花子さん')[0], seen('Taro Yamada が')[0]], [['山田 太郎'], ['山田太郎'], ['佐藤花子'], ['Taro Yamada']])
})

test('the project opens its own address only when the whole address is declared', () => {
  const text = 'See https://github.com/acme/warehouse-core/issues/3 about queues'
  for (const official of [undefined, ['github.com'], ['github.com/acme/other']]) assert.ok(check(text, { question: { official } }).stop.length, String(official))
  assert.deepEqual(check(text, { question: { official: ['github.com/acme/warehouse-core'] } }), clean)
})

test('a name of a product is no name of the code', () => {
  const evidence = [{ id: 'E1', path: 'src/a.js', excerpt: 'import { useQueue, GitHub, TypeScript } from "x"' }]
  assert.deepEqual(check('Does GitHub run TypeScript?', { evidence }), clean)
  assert.deepEqual(check('Does useQueue retry?', { evidence }), { stop: [], look: ['useQueue'] })
  assert.deepEqual(check('Does GitHub run TypeScript?', { evidence, strict: true }), clean)
  assert.deepEqual(check('useQueue が原因です', { evidence, strict: true }).stop, ['useQueue'])
})

// Whoever checks the pages works outside. Only a person knows whether everybody can open them.
test('a page of a repository is shown to a person before it is passed on', () => {
  const page = url => ({ evidence: [{ id: 'E1', kind: 'web', url }] }), id = '0123456789abcdef0123456789abcdef01234567'
  const url = `https://github.com/partner/portal/blob/${id}/a.md#L1`
  assert.deepEqual(check(`- E1: ${url}`, page(url)).look, ['github.com/partner/portal'])
  assert.deepEqual(check(`- E1: ${url}`, { ...page(url), question: { official: ['github.com/partner/portal'] } }).look, ['github.com/partner/portal'])
  assert.deepEqual(check('- E1: https://github.com/partner/portal', page('https://github.com/partner/portal')).look, ['github.com/partner/portal'])
  assert.deepEqual(check('Nothing of it is in here', page(url)), clean)
  assert.deepEqual(check('- E1: https://docs.example.org/a', page('https://docs.example.org/a')), clean)
})

test('the private names of a repository are its folder, its owner and its own server', () => {
  const root = project(), names = url => { git(root, 'config', 'remote.origin.url', url); return openRepository(root).privateNames().slice(1) }
  assert.deepEqual(names('ssh://git@git.corp-example.test:7999/team-blue/warehouse-core.git'), ['git.corp-example.test', 'team-blue', 'warehouse-core'])
  assert.deepEqual(names('https://github.com/acme/warehouse-core'), ['acme', 'warehouse-core'])
  assert.deepEqual(names('git@github.com:acme/%E5%80%89%E5%BA%AB.git'), ['acme', '倉庫'])
  // The server is the one that is called origin, or else the first one.
  assert.equal(openRepository(root).origin(), 'git@github.com:acme/%E5%80%89%E5%BA%AB.git')
  git(root, 'config', '--rename-section', 'remote.origin', 'remote.upstream')
  assert.equal(openRepository(root).origin(), 'git@github.com:acme/%E5%80%89%E5%BA%AB.git')
  assert.ok(!openRepository(project()).origin())
})
