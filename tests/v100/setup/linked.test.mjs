// 置き場所がリンクを通るプラグイン（設定フォルダを、別の場所へのリンクにしている端末など）。直に起こされたかを自分で見分けるスクリプトは、
// 見分け方を誤ると、何もせずに 0 で終わり、確かめや変更が済んだように見える。
import assert from 'node:assert/strict'
import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { isDeepStrictEqual } from 'node:util'
import { linkDirectory } from '../support/links.mjs'
import { allTargets, filesUnder, launch, readText, repository, sha256, temporary } from '../support/repo.mjs'

test('プラグインの置き場所がリンクを通っても、スクリプトは、直に起こしたときと同じ答えを返す', async t => {
  const place = temporary(t), seen = new Set(), wrong = []
  for (const target of allTargets) for (const name of readdirSync(join(repository, 'distributions', target))) {
    const root = join(repository, 'distributions', target, name), link = `${target}/${name}`
    linkDirectory(place, link, root)
    for (const path of filesUnder(root).filter(path => path.endsWith('.mjs'))) {
      const source = readText(root, path), key = `${name}/${path} ${sha256(source)}`
      if (!/argv\[1\]|import\.meta\.main/.test(source) || seen.has(key)) continue
      seen.add(key)
      // 知らない指定なので、どれも、何も書かずに誤りを伝えて終わる。
      const answer = async from => { const { code, stdout, stderr } = await launch(process.execPath, [join(from, path), '--unknown-option']); return { code, stdout, stderr: stderr.replaceAll(from, '') } }
      const direct = await answer(root)
      assert.ok(direct.code !== 0 && direct.stderr, `${key}: 検体の誤り。直に起こしたときに、誤りを伝えない`)
      const linked = await answer(join(place, link))
      if (!isDeepStrictEqual(linked, direct)) wrong.push({ key, direct, linked })
    }
  }
  assert.ok(seen.size > 0, '対象のスクリプトが 1 つも無い')
  assert.deepEqual(wrong, [])
})
