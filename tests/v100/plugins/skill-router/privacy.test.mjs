// 入力の本文・作業の場所・認証情報の形の値を、記録にも、モデルに渡す文にも、標準エラー出力にも残さないこと。
// 期待の根拠: 旧構成の tests/business/paired/hook-privacy.mjs のうち、skill-router の分。鍵の形の値は架空で、ここで組み立てる。
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { hosts } from '../../support/fire.mjs'
import { filesUnder } from '../../support/repo.mjs'
import { machine, placePlugin, withPython } from './support.mjs'

const token = 'sk-' + 'sampleonly'.repeat(2)
const line = (edge, type = 'RSA') => ['-----' + edge, type, 'PRIVATE', 'KEY-----'].join(' ')
const samples = [
  'ASIA' + 'SAMPLEONLY123456', 'github_pat_' + 'sampleonly_'.repeat(3), token, 'sk-' + 'proj-sampleonly_sampleonly',
  'Bearer ' + 'sampleonly~+/=sampleonly', 'Bearer ' + token + '/sampleonly=', 'Basic\r\n' + 'sampleonly'.repeat(2) + '==',
  [line('BEGIN'), 'sampleonly', 'sampleonly', line('END')].join('\r\n'), [line('BEGIN'), 'sampleonly', 'sampleonly'].join('\n')
]
const trace = /sampleonly|task-management-system|取引先の名前/i

describe('skill-router が残すもの', { concurrency: 2 }, () => {
  for (const host of hosts) {
    test(`V100-13 ${host}: 入力の本文と作業の場所を残さず、判定だけを残す`, withPython, async t => {
      const pc = machine(t, host)
      // 推薦が出る場面でも確かめるために、当たるプラグインを入れておく。
      pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', host, 'demo', { 'write-minutes': '会議の文字起こしから議事録を作成する。「議事録を作って」で使う。' }))
      await pc.start()
      const cwd = join(pc.root, 'fixtures ' + token)
      mkdirSync(cwd)
      const send = async prompt => {
        const result = await pc.run({ session_id: token, cwd, hook_event_name: 'UserPromptSubmit', prompt })
        assert.equal(result.status, 0)
        assert.doesNotMatch(result.stdout + result.stderr, trace)
        return result
      }
      const session = join(pc.base, 'sessions', createHash('sha256').update(token).digest('hex'))
      const records = () => ['context.jsonl', 'route_decisions.jsonl'].map(file => readFileSync(join(session, file), 'utf8'))
      assert.equal((await send(`確認 task-management-system.md\\n${token} %3D${samples.join(' 続き ')}`)).said, null)
      const before = records()
      assert.deepEqual(JSON.parse(before[0]), { mentions: [] })
      assert.equal(JSON.parse(before[1]).tier, 'skip')
      // 利用者が自分で呼んだ入力、道具が差し込んだ文、長すぎる入力は、記録もしない。
      for (const prompt of ['', '/command', '$demo:command', '<system-reminder>', 'x'.repeat(65537)]) assert.equal((await send(prompt)).stderr, '[skill-router:recommend] not checked: NO_RECOMMENDATION\n', prompt.slice(0, 20))
      assert.deepEqual(records(), before)
      const { said } = await send(`取引先の名前との会議の文字起こしから議事録を作って ${token}`)
      assert.ok(said.includes('demo:write-minutes'))
      const decisions = records()[1].trim().split('\n').map(text => JSON.parse(text))
      assert.deepEqual([decisions.length, decisions[1].candidate], [2, 'demo:write-minutes'])
      assert.ok(!existsSync(join(session, 'prompts.jsonl')) && !existsSync(join(pc.base, 'error.log')))
      // 保存先のどのファイルにも、名前にも、残っていない。
      for (const path of filesUnder(pc.base).filter(path => !path.startsWith('runtime/'))) assert.doesNotMatch(path + '\n' + readFileSync(join(pc.base, path), 'latin1') + readFileSync(join(pc.base, path), 'utf8'), trace, path)
    })
  }
})
