// 受入試験 06（合わない名前・場所・リンク）のうち、撮影が要る分。ブラウザと部品は代役で、何も取得しない。
import { scenarios } from './acceptance-capture-cases.mjs'
import { report } from './support/acceptance.mjs'
import { withPython } from './support/place.mjs'

report(scenarios, ['06'], withPython)
