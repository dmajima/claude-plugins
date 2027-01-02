// Only an explicitly supplied table of disjoint counts. No host log discovery or writes.
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

const columns = ['input_uncached', 'cache_write', 'cache_read', 'output']

function requireThat(ok, reason) {
  if (!ok) throw Error(reason)
}

function readTable({ root, task, input }) {
  requireThat(root?.trim() && /^\d{8}_(?!00)\d\d_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(task ?? '')
    && !task.endsWith('.'), 'Specify --root and --task')
  requireThat(/^[\p{L}\p{N}][\p{L}\p{N} _-]*\.csv$/u.test(input ?? '')
    && !/^(con|prn|aux|nul|com\d|lpt\d)\./i.test(input), 'Expected an explicit CSV filename')
  let path = resolve(root)
  for (const part of ['', '.agent', '.local', 'work', task, 'inputs', input]) {
    path = join(path, part)
    const s = lstatSync(path)
    requireThat(!s.isSymbolicLink() && realpathSync.native(path) === path, 'Invalid path')
    if (part === input) {
      requireThat(s.isFile() && s.nlink === 1 && s.size <= 1024 * 1024, 'Expected one small regular file')
    } else requireThat(s.isDirectory(), 'Invalid directory')
  }
  return new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(path))
}

function summarize(text) {
  const [heading, ...rows] = text.replace(/\r?\n$/, '').split(/\r?\n/)
  requireThat(heading === columns.join(',') && rows.length, 'Missing columns or rows')
  const sums = Object.fromEntries(columns.map(k => [k, 0]))
  let total = 0
  for (const row of rows) {
    const fields = row.split(',')
    requireThat(fields.length === columns.length, 'Unexpected field')
    for (const [i, field] of fields.entries()) {
      requireThat(/^(0|[1-9][0-9]{0,15})$/.test(field), 'Expected a nonnegative integer')
      const n = Number(field)
      total += n
      requireThat(Number.isSafeInteger(total), 'Unsafe aggregate')
      sums[columns[i]] += n
    }
  }
  return { records: rows.length, ...sums, total }
}

try {
  const { values, tokens } = parseArgs({ tokens: true, options: {
    root: { type: 'string' }, task: { type: 'string' }, input: { type: 'string' }
  } })
  const keys = tokens.filter(t => t.kind === 'option').map(t => t.name)
  if (new Set(keys).size !== keys.length) throw Error('Duplicate option')
  console.log(JSON.stringify(summarize(readTable(values))))
} catch {
  // Input paths, arguments and parser errors may themselves contain sensitive text.
  console.error('Cannot summarize. Check the task, input path and anonymous token table.')
  process.exitCode = 1
}
