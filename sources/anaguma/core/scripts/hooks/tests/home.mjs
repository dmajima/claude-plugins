// bb.sh の開始前の確かめ（entry/node_version.mjs）の台。本番のファイルをそのまま動かし、OS のアカウントのホームだけを、試験の一時の場所に
// 替える（swap.mjs）。起こすのは、試験が作るプラグインの写しの bb.sh だけ（写しを作るときに、起こす先をこの台へ替える）。
//   DRIVE_HOME    アカウントのホームの代わりに使う場所。無ければ、bb.sh のホーム（Windows は USERPROFILE、ほかは HOME）と同じにする
import { swap } from './swap.mjs'

swap({ home: process.env.DRIVE_HOME || process.env[process.platform === 'win32' ? 'USERPROFILE' : 'HOME'] })
await import(new URL('../../entry/node_version.mjs', import.meta.url))
