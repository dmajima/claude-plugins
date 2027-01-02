// 置き場所がリンクを通るプラグイン（設定フォルダを、別の場所へのリンクにしている端末など）。直に起こされたかを自分で見分けるスクリプトは、
// 見分け方を誤ると、何もせずに 0 で終わり、確かめや変更が済んだように見える。
import assert from 'node:assert/strict'
import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { isDeepStrictEqual } from 'node:util'
import { linkDirectory } from '../support/links.mjs'
import { allTargets, filesUnder, launch, readText, repository, sha256, temporary } from '../support/repo.mjs'

// 直に起こされたかを自分で見分けるスクリプト。配布先の間で同じ中身のものは、1 つだけにする。
const found = new Map()
for (const target of allTargets) for (const name of readdirSync(join(repository, 'distributions', target))) {
  const root = join(repository, 'distributions', target, name)
  for (const path of filesUnder(root).filter(path => path.endsWith('.mjs'))) {
    const source = readText(root, path)
    if (/argv\[1\]|import\.meta\.main/.test(source)) found.set(`${name}/${path} ${sha256(source)}`, { root, link: `${target}/${name}`, path })
  }
}

test('プラグインの置き場所がリンクを通っても、スクリプトは、直に起こしたときと同じ答えを返す', async t => {
  assert.ok(found.size > 0, '対象のスクリプトが 1 つも無い')
  const place = temporary(t), wrong = []
  for (const [link, root] of new Map([...found.values()].map(({ link, root }) => [link, root]))) linkDirectory(place, link, root)
  for (const [key, { root, link, path }] of found) {
    // 知らない指定なので、どれも、何も書かずに誤りを伝えて終わる。
    const answer = async from => { const { code, stdout, stderr } = await launch(process.execPath, [join(from, path), '--unknown-option']); return { code, stdout, stderr: stderr.replaceAll(from, '') } }
    const direct = await answer(root), linked = await answer(join(place, link))
    assert.ok(direct.code !== 0 && direct.stderr, `${key}: 検体の誤り。直に起こしたときに、誤りを伝えない`)
    if (!isDeepStrictEqual(linked, direct)) wrong.push({ key, direct, linked })
  }
  assert.deepEqual(wrong, [])
})

test('ほかのプログラムから読み込まれただけなら、実在しない引数が付いていても、何もせずに読み込まれる', async () => {
  const wrong = []
  for (const [key, { root, path }] of found) {
    const { code, stdout, stderr } = await launch(process.execPath, ['--input-type=module', '-e', `await import(${JSON.stringify(pathToFileURL(join(root, path)).href)})`, '実在しない引数'])
    if (code !== 0 || stdout || stderr) wrong.push({ key, code, stdout, stderr })
  }
  assert.deepEqual(wrong, [])
})
