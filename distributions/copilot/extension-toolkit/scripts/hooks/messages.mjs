// 通知文。モデル宛と利用者宛の文は、ここだけで作る。
//
// モデル宛は、固定文・理由コード・件数・スキル名だけにする。パス・名前・版・Git の出力は入れない。
// ファイル名に書かれた文が、指示として働くのを防ぐため。文は、命令ではなく事実を述べる。
//
// Claude Code では、モデル宛の文は道具の結果の隣に入る。読まれるのは、編集や commit が済んだ後になる。
import { reasons } from './result.mjs'

// 機能ごとの文。[事実, 続けて伝えること, …]
const later = '版の更新は、続く commit にも含められる。'
const reference = '比較の基準は、新構成では公開の枝（origin/main、無ければ main、それも無ければ HEAD）の版、旧構成では HEAD の版。'
const sentences = {
  'edit-advice': {
    SOURCE_EDIT: ['編集の対象に、拡張の正本が含まれる'],
    CATALOG_EDIT: ['編集の対象に、プラグインのカタログが含まれる'],
    GENERATED_EDIT: ['編集の対象に、生成された配布物が含まれる', 'distributions/ は生成物で、正本は sources/ にある。'],
    FROZEN_EDIT: ['編集の対象に、凍結中の旧構成が含まれる', '新構成へ取り込んだプラグインの plugins/ は凍結中で、正本は sources/ にある。']
  },
  'commit-check': {
    VERSION_NOT_RAISED: ['commit の直前の照合で、変更のあるプラグインの版が、比較の基準から上がっていなかった', reference, later],
    VERSION_INVALID: ['commit の直前の照合で、変更のあるプラグインの版が数値 3 要素の形でなかった', later],
    VERSION_MISMATCH: ['commit の直前の照合で、変更のあるプラグインの版がホストごとのマニフェストで食い違っていた', later]
  },
  'stop-check': {
    VERSION_NOT_RAISED: ['変更のあるプラグインの版が、比較の基準から上がっていない'],
    VERSION_INVALID: ['変更のあるプラグインの版が、数値 3 要素の形でない'],
    VERSION_MISMATCH: ['変更のあるプラグインの版が、ホストごとのマニフェストで食い違っている']
  }
}

// 調べる途中で失敗したとき（error）の事実。未検査であることだけを伝え、スキルは挙げない。
const failures = {
  'edit-advice': '編集の対象を確かめられなかった',
  'commit-check': 'commit の直前の照合で、変更のあるプラグインの版を確かめられなかった',
  'stop-check': '変更のあるプラグインの版を確かめられなかった'
}
const counted = found => found.map(({ code, count }) => `${code} ${count} 件`).join('、')

// 知らせることがある（finding）か、調べる途中で失敗した（error）ときの文。
// 標識・固定文・理由コード・件数・スキル名だけで作る。結果の detail は使わない。
export function forModel({ feature, status, reasons: found, skills }) {
  const label = `[extension-toolkit:${feature}] `
  const listed = found.filter(({ code }) => Object.hasOwn(reasons, code))
  if (status === 'error') return `${label}未検査。${failures[feature]}（${counted(listed)}）。`
  const own = sentences[feature]
  const told = listed.filter(({ code }) => Object.hasOwn(own, code))
  const unchecked = listed.filter(({ code }) => !Object.hasOwn(own, code))
  const known = skills.filter(skill => /^[a-z]+(?:-[a-z]+)*-toolkit$/.test(skill))
  return label + [
    ...told.map(({ code, count }) => `${own[code][0]}（${code} ${count} 件）。`),
    ...new Set(told.flatMap(({ code }) => own[code].slice(1))),
    ...(unchecked.length ? [`確かめられなかったものもある（${counted(unchecked)}）。`] : []),
    ...(known.length ? [`対応するスキルは ${known.join('、')}。`] : [])
  ].join('')
}

// 利用者宛には、どのプラグインのどの版かを加える。
export function forUser(result) {
  const { count, detail } = result
  const rest = detail.length ? count - detail.length : 0
  return [forModel(result), ...detail.map(line => `- ${line}`), ...(rest > 0 ? [`- ほか ${rest} 件`] : [])].join('\n')
}
