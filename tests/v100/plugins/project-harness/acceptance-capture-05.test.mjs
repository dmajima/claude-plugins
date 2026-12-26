// 受入試験 05（リンクの追記と、反映していない変更）のうち、撮影が要る分。ブラウザと部品は代役で、何も取得しない。
import { scenarios } from './acceptance-capture-cases.mjs'
import { report } from './support/acceptance.mjs'
import { withPython } from './support/place.mjs'

report(scenarios, ['05'], withPython)
