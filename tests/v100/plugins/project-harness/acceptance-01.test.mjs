// 受入試験 01（構成仕様 2.0 の案件）。期待は docs/project-harness-design-bridge-integration.md の 6 章から決めたもの。
import { scenarios } from './acceptance-cases.mjs'
import { report } from './support/acceptance.mjs'

report(scenarios, ['01'])
