// 受入試験 03（製品と画面の件数、検査と通知の一致）。期待は docs/project-harness-design-bridge-integration.md の 6 章から決めたもの。
import { scenarios } from './acceptance-cases.mjs'
import { report } from './support/acceptance.mjs'

report(scenarios, ['03'])
