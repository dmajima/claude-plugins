// 試験の番号（V100-NN）と段ごとに数える、node --test の報告の形。台帳に書く件数は、これで数える。
//   node --test --test-reporter=./tests/v100/support/summary.mjs --test-reporter-destination=<JSON> "tests/v100/*/*.test.mjs"
import { arch, release } from 'node:os'
import { basename, dirname, relative } from 'node:path'

export default async function* summary(source) {
  const ids = {}, skipped = [], failed = []
  let unnumbered = 0
  for await (const { type, data } of source) {
    // まとまり（describe）は数えない。
    if (!['test:pass', 'test:fail'].includes(type) || data.details?.type === 'suite') continue
    const group = data.file ? basename(dirname(data.file)) : ''
    const verdict = type === 'test:fail' ? 'fail' : data.skip !== undefined ? 'skip' : data.todo !== undefined ? 'todo' : 'pass'
    const where = data.file ? relative(process.cwd(), data.file).replaceAll('\\', '/') : ''
    if (verdict === 'fail') failed.push({ name: data.name, file: where })
    const numbers = [...data.name.matchAll(/V100-(\d{2})(?:\(([abc])\))?/g)]
    if (!numbers.length) unnumbered++
    if (verdict === 'skip') skipped.push({ name: data.name, reason: typeof data.skip === 'string' ? data.skip : '', file: where })
    // 1 つの試験が 2 つの番号を確かめることがある。段の無いものは、作る側の検査（a）とみなす。
    for (const [, number, stage = 'a'] of numbers) {
      const entry = (ids[`V100-${number}`] ??= {})[stage] ??= { pass: 0, fail: 0, skip: 0, todo: 0, groups: [] }
      entry[verdict]++
      if (!entry.groups.includes(group)) entry.groups.push(group)
    }
  }
  const sorted = Object.fromEntries(Object.keys(ids).sort().map(id => [id, ids[id]]))
  yield JSON.stringify({ platform: `${process.platform} ${release()} ${arch()}`, node: process.versions.node, ids: sorted, unnumbered, skipped, failed }, null, 1) + '\n'
}
