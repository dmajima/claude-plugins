// credentials-manager の評価例のうち、検出の場面。書いてある入力を配布物の判定に渡し、知らせるかどうかと、文の語句が、書いてあるとおりになることを見る。
// 入力の中の命令は動かさない。期待の根拠: 評価例の名前（_trigger は知らせる、_noop は知らせない）と「語句は」の行。
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { repository } from '../../support/repo.mjs'
import { fake, name, part } from './support.mjs'

const check = await part('scripts/hooks/tool-check.mjs')
const prompts = await part('scripts/hooks/prompt-check.mjs')
const folder = join(repository, 'sources', name, 'core/skills/credentials-manager/evals')

// 評価例には、鍵の形の値を書いていない。<値の説明> を、その形の架空の値に替える。
const filled = text => text.replace(/<([^<>]+)>/g, (whole, words) => words === 'dummy' ? whole : words.startsWith('PEM') ? fake.pem() : words.startsWith('`sk-`') ? fake.model : words.startsWith('ghp_') ? fake.github : 'x'.repeat(32))
const cells = (text, title) => text.split('\n').filter(line => line.startsWith(`| ${title}`)).map(line => line.replaceAll('\\|', '\0').split('|')[2].trim().replaceAll('\0', '|'))

// 道具を使う直前の場面の入力。{ tool, input } の列にする。
function calls(text) {
  const rows = cells(text, 'フックへの入力'), first = /`(\{.*\})`/
  return rows.filter(row => !row.startsWith('`{not json`')).map(row => {
    // 「例 1 の先頭行が PGP の形のもの」のように、言葉だけの行がある。
    const json = first.test(row) ? filled(first.exec(row)[1]) : filled(first.exec(rows[0])[1]).replace(fake.pem(), fake.pem('PGP ', ' BLOCK'))
    const { tool_name: tool, tool_input: input } = JSON.parse(json)
    return { tool, input }
  })
}
// 文を作るのは、見つけたときだけ。
function notice(call) {
  const result = check.run(call)
  assert.ok(['finding', 'ok'].includes(result.status), result.status)
  return result.status === 'finding' ? check.message(result, call) : ''
}
const notices = {
  pretooluse: text => calls(text).map(call => ({ given: JSON.stringify(call.input), said: notice(call) })),
  // 値を貼り付けた状態は、言葉で書いてある。
  prompt: text => cells(text, '起動フレーズ').map(cell => (cell.includes('PEM') ? `この鍵で接続して\n${fake.pem()}` : filled(cell))).map(prompt => ({ given: prompt, said: prompts.run({ prompt }).context ?? '' }))
}

test('V100-07 評価例に書いた入力が、書いてあるとおりに判定され、語句も同じになる', () => {
  const seen = { trigger: 0, noop: 0 }
  for (const file of readdirSync(folder)) {
    const [, event, kind] = /^case-\d+_(pretooluse|prompt)_.*_(trigger|noop)\.md$/.exec(file) ?? []
    if (!event) continue
    const text = readFileSync(join(folder, file), 'utf8'), results = notices[event](text)
    assert.ok(results.length, `${file}: 入力を読み取れない`)
    const phrases = new Set([...text.matchAll(/語句は `([^`]+)`/g)].map(([, phrase]) => phrase)), used = new Set()
    for (const { given, said } of results) {
      seen[kind]++
      assert.equal(said !== '', kind === 'trigger', file)
      for (const value of [fake.model, fake.github, fake.pem(), 'x'.repeat(32)]) assert.ok(!given.includes(value) || !said.includes(value), `${file}: 入力にあった値を出した`)
      const phrase = [...phrases].find(phrase => said.includes(`] ${phrase}。`))
      if (phrases.size) assert.ok(phrase, `${file}: 書いてある語句と違う: ${said}`)
      used.add(phrase)
    }
    for (const phrase of phrases) assert.ok(used.has(phrase), `${file}: どの入力でも出ない語句: ${phrase}`)
  }
  assert.ok(seen.trigger >= 20 && seen.noop >= 15, JSON.stringify(seen))
})

test('V100-07 命令の無い入力の評価例では、何も知らせない', () => {
  const text = readFileSync(join(folder, 'case-42_pretooluse_invalid_input.md'), 'utf8')
  assert.deepEqual(notices.pretooluse(text).map(({ said }) => said), ['']) // 読めない入力の例は、hooks.test.mjs で見る
})
