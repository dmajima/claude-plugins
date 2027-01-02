// 受入試験 08（許可のない取得・構築・撤去・表示）のうち、撮影が要る分。ブラウザと部品は代役で、何も取得しない。
import { scenarios } from './acceptance-capture-cases.mjs'
import { report } from './support/acceptance.mjs'
import { withPython } from './support/place.mjs'

report(scenarios, ['08'], withPython)
