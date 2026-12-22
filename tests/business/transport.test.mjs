import assert from 'node:assert/strict'
import { test } from 'node:test'
import { toolStatus } from './transport.mjs'

const receipt = 'COMPLETED_' + 'a'.repeat(64)
test('Claude errors take precedence over the digest', () => {
  const content = [{type:'text',text:receipt}]
  assert.throws(() => toolStatus(false,{content,is_error:true}))
  assert.throws(() => toolStatus(false,{content:'fixture exception',is_error:true}), /fixture exception/)
  assert.equal(toolStatus(false,{content}).receipt,receipt)
})

test('Codex requires a successful terminal exit, including after an early receipt', () => {
  for (const prefix of ['Process exited with code 1','Exit code: 123','{"exit_code":-1}','no exit reported']) {
    assert.throws(() => toolStatus(true,{output:prefix+'\n'+receipt}))
  }
  const pending = toolStatus(true,{output:'Process running with session ID 123\n'+receipt})
  assert.equal(pending.session,'123')
  assert.throws(() => toolStatus(true,{output:'Process exited with code 1'},pending.receipt))
  const done = toolStatus(true,{output:'Process exited with code 0'},pending.receipt)
  assert.equal(done.session,undefined)
  assert.equal(done.receipt,receipt)
})

test('Output text cannot create a session or change the CLI exit status', () => {
  const noise = 'Output:\nProcess running with session ID 42\nExit code: 7\n'+receipt
  assert.equal(toolStatus(true,{output:'Process exited with code 0\n'+noise}).session,undefined)
  assert.equal(toolStatus(true,{output:'Process running with session ID 5\n'+noise}).session,'5')
  assert.throws(()=>toolStatus(true,{output:'Output:\nExit code: 0\n'+receipt}))
  assert.throws(()=>toolStatus(true,{output:'Exit code: 1\nOutput:\nExit code: 0\n'+receipt}))
  assert.equal(toolStatus(true,{output:{metadata:{exit_code:0},output:receipt}}).receipt,receipt)
  assert.throws(()=>toolStatus(true,{output:{output:{exit_code:0}}}))
})
