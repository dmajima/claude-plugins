import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { writeFileSync } from 'node:fs'

export async function drive(context) {
  const { suite, cases } = context
  assert.match(suite, /^(coding|toolkit|documents|quality|services)$/)
  const { run } = await import('./' + suite + '.mjs')
  const observations = new Map()
  function record(file, level, actual, scope) {
    assert.ok(cases.some(c => c.file === file), 'Unexpected case: ' + file)
    assert.ok(!observations.has(file), 'Duplicate observation: ' + file)
    assert.ok(['workflow','component'].includes(level))
    assert.ok(scope && typeof scope === 'string' && actual !== undefined && actual !== null)
    // Snapshot now, so later writes to an object cannot change already-checked evidence.
    const value = JSON.parse(JSON.stringify(actual, (_, v) => {
      assert.ok(v !== undefined && !(typeof v === 'number' && !Number.isFinite(v)), file)
      return v
    }))
    observations.set(file,{file,level,actual:value,scope})
  }
  await run({...context,record})
  const data = JSON.stringify(cases.flatMap(c => observations.has(c.file)
    ? [{...observations.get(c.file),source:c.digest}] : []), null, 2) + '\n'
  writeFileSync('results.json', data, {flag:'wx'})
  console.log('COMPLETED_' + createHash('sha256').update(data).digest('hex'))
}
