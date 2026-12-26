// 同じコミットの生成器と検査器を呼ぶ入口。版を固定するため、導入済みの extension-toolkit は使わない。
//   node tooling/toolkit.mjs <操作> …      scaffold.mjs の操作（build、validate、import など。--help で一覧）
//   node tooling/toolkit.mjs check …       リポジトリ全体の検査
//   node tooling/toolkit.mjs layout <場所>  1 つのディレクトリの配置の検査
import { fileURLToPath } from 'node:url'

const native = new URL('../sources/extension-toolkit/core/scripts/native/', import.meta.url)
const tool = ['check', 'layout'].includes(process.argv[2]) ? process.argv.splice(2, 1)[0] : 'scaffold'
process.argv[1] = fileURLToPath(new URL(`${tool}.mjs`, native))
await import(new URL(`${tool}.mjs`, native))
