// Start the next round in one task directory, retaining the previous round for both hosts.
import { closeSync, lstatSync, openSync, readFileSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'
import { randomUUID } from 'node:crypto'

const [dir, pr, sha] = process.argv.slice(2)
const task = resolve(dir || '.')
const work = dirname(task)
if (!/^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(basename(task)) ||
    basename(task).endsWith('.') || basename(work) !== 'work' ||
    basename(dirname(work)) !== '.local' || basename(dirname(dirname(work))) !== '.agent' ||
    !/^[1-9]\d*$/.test(pr || '') || !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/i.test(sha || '')) {
  throw new Error('Expected task directory, PR number and full head SHA')
}
for (const path of [task, work, dirname(work), dirname(dirname(work))]) {
  if (!lstatSync(path).isDirectory()) throw new Error('Expected a regular task directory')
}
const current = join(task, 'finding-thread-map.json')
const previous = join(task, 'finding-thread-map.prev.json')
const lock = current + '.lock'
const handle = openSync(lock, 'wx', 0o600)
function replace(path, data) {
  const pending = path + '.' + randomUUID()
  writeFileSync(pending, data, { flag: 'wx', mode: 0o600 })
  try { renameSync(pending, path) } catch (error) {
    unlinkSync(pending)
    throw error
  }
}
try {
  const stat = lstatSync(current, { throwIfNoEntry: false })
  const prior = lstatSync(previous, { throwIfNoEntry: false })
  if ((stat && !stat.isFile()) || (prior && (!stat || !prior.isFile()))) throw new Error('Unsafe or incomplete mapping')
  let run = 1
  if (stat) {
    const data = readFileSync(current, 'utf8')
    let record
    try { record = JSON.parse(data) } catch { throw new Error('Invalid existing mapping') }
    if (String(record?.pr_id) !== pr || !Number.isSafeInteger(record.review_run) ||
        record.review_run < 1 || !Array.isArray(record.mappings)) throw new Error('Unexpected review state')
    run = record.review_run + 1
    replace(previous, data)
  }
  replace(current, JSON.stringify({ pr_id: pr, head_sha: sha, review_run: run, mappings: [] }, null, 2) + '\n')
  console.log('Started review round ' + run)
} finally {
  closeSync(handle)
  unlinkSync(lock)
}
