// 受入試験 04（記録のあとの変更）。期待は docs/project-harness-design-bridge-integration.md の 6 章から決めたもの。
import { scenarios } from './acceptance-cases.mjs'
import { report } from './support/acceptance.mjs'

report(scenarios, ['04'])
