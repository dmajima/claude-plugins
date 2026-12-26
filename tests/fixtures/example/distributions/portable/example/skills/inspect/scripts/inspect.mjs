// 対象のディレクトリを検査し、結果を JSON で出す。問題なしは 0、指摘ありは 1、検査できなければ 2。
import { isAbsolute } from 'node:path'
import { inspectTree } from '../../../scripts/lib/checks.mjs'

const directory = process.argv[2]
const result = directory && isAbsolute(directory) ? inspectTree(directory)
  : { status: 'error', count: 0, findings: [], reason: 'TARGET_REQUIRED' }
console.log(JSON.stringify({ formatVersion: 1, ...result }))
process.exitCode = { ok: 0, finding: 1 }[result.status] ?? 2
