// 正本の評価例（evals/）のリンク。評価例は配布物に入らないので、validate は見ない。置き場を変えたときに切れたままになるのを防ぐ。
// 読むのは正本の木の上なので、共有の正本（sources/_shared/）やアダプター（client-adapters/）を指してもよい。
import assert from 'node:assert/strict'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join, posix } from 'node:path'
import { test } from 'node:test'
import { repository } from '../support/repo.mjs'

const sources = join(repository, 'sources')
const names = readdirSync(sources).filter(name => existsSync(join(sources, name, 'targets.json')))
const walk = (root, prefix = '') => readdirSync(join(root, prefix), { withFileTypes: true }).flatMap(entry => {
  const path = prefix ? `${prefix}/${entry.name}` : entry.name
  return entry.isDirectory() ? walk(root, path) : [path]
})
// コードの囲みとコードの書式の中は、例なので見ない。
const plain = text => text.replace(/^( {0,3})(`{3,}|~{3,})[\s\S]*?^\1?\2[`~]*\s*$/gm, '').replace(/(`+)(?!`)[\s\S]*?[^`]\1(?!`)/g, '')

for (const name of names) {
  test(`${name} の評価例のリンクは、リポジトリに実在するものを指す`, () => {
    const core = join(sources, name, 'core')
    const shared = JSON.parse(readFileSync(join(sources, name, 'targets.json'), 'utf8')).shared
    // 生成のときに入るもの: ホスト別の補足と、共有スクリプトの写し。
    const made = path => path === 'references/host.md' || shared.some(item => path === `scripts/_shared/${item}` || existsSync(join(sources, '_shared', path.replace(/^scripts\/_shared\//, ''))) && path.startsWith(`scripts/_shared/${item}/`))
    const broken = []
    for (const file of walk(core).filter(path => /(^|\/)evals\/.*\.md$/.test(path))) {
      for (const [, raw] of plain(readFileSync(join(core, file), 'utf8')).matchAll(/\]\(([^)\s]+)\)/g)) {
        if (/^[a-z][a-z0-9+.-]*:|^#|^\/|[{}<>$]|^\.\.\.$/i.test(raw)) continue // URL、見出し、置き換える所の印
        const target = posix.normalize(posix.join(dirname(file).replaceAll('\\', '/'), decodeURIComponent(raw.split('#')[0])))
        if (existsSync(join(core, target)) || made(target.replace(/\/$/, ''))) continue
        broken.push(`${file}: ${raw}`)
      }
    }
    assert.deepEqual(broken, [])
  })
}
