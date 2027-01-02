// 受入試験 08（許可のない取得・構築・撤去・表示）。期待は docs/project-harness-design-bridge-integration.md の 6 章から決めたもの。
import { scenarios } from './acceptance-cases.mjs'
import { report } from './support/acceptance.mjs'

report(scenarios, ['08'])
