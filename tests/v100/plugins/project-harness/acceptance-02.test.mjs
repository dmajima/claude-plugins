// 受入試験 02（新しい画面と、既存のコード・資料の画面）。期待は docs/project-harness-design-bridge-integration.md の 6 章から決めたもの。
import { scenarios } from './acceptance-cases.mjs'
import { report } from './support/acceptance.mjs'

report(scenarios, ['02'])
