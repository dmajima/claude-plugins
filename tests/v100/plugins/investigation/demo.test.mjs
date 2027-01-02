// The walk through the ledger that the evaluation cases of the skill offer to people. It stops at the first step that does not go as it says.
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { join } from 'node:path'
import { test } from 'node:test'
import { bash, env, repo } from './helper.mjs'

test('the demonstration goes from the first command to a copy of another repository', async () => {
  const script = join(repo, 'sources/investigation/core/skills/orchestrator-investigation/evals/demo.sh')
  const { code, out, err } = await new Promise(done => execFile(bash, [script.replaceAll('\\', '/')], { env, encoding: 'utf8', windowsHide: true }, (error, out, err) => done({ code: error ? error.code : 0, out, err })))
  assert.equal(code, 0, out + err); assert.deepEqual([...out.matchAll(/^== (\d+)\. /gm)].map(([, step]) => Number(step)), Array.from({ length: 11 }, (_, i) => i + 1))
  const steps = out.split(/^== \d+\. /m).slice(1), says = (step, pattern) => assert.match(steps[step - 1], pattern, 'step ' + step)
  // What each step shows is what the guide of the ledger promises.
  says(1, /^git status: \[\]$/m); assert.deepEqual(/^B1 for claim-refuter: (.+)$/m.exec(steps[3])[1].split(', ').sort(), ['C1', 'C2', 'C3']); says(5, /^Q1 \[explain\] answered confirmed$/m); says(7, /^- 確度: \*\*確定\*\*/m)
  says(8, /^E2 changed: web\.config:1$/m); says(8, /^\+.*10000/m); says(10, /^\.env\.production \(1\)\n {2}1: PAYMENT_PROVIDER=\*{4}$/m); says(11, /^target .+ \(a copy of .+\)\. Paths in the notes start there$/m)
  // The steps that must fail say why.
  for (const pattern of [/"FreeLimit" is not in lines 1-2\. It is on line 3/, /a reviewed claim or an objection already uses this ID/, /report\.md is kept/]) assert.match(err, pattern)
  assert.ok(!(out + err).includes('stripe-legacy'), 'the value of a setting was shown')
})
