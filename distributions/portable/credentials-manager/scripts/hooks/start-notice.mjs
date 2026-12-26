// セッションの開始時に、認証情報の扱い方をモデルに知らせる。入口（run.mjs）から呼ぶ。
// 知らせるだけで、設定も規則のファイルも書かない。規則のひな形を置くのは、利用者が動かす scripts/rules/install-rule-template.mjs だけ。
import { existsSync } from 'node:fs'
import { answer, label, without } from './result.mjs'

const feature = 'start-notice'
const template = new URL('../../references/templates/rules/security/credentials-management.md', import.meta.url)
const usual = '認証情報の実値は入力・表示・記録しない。有無の確認は credentials-reader、管理は credentials-manager を使う。保管先と対象を明示し、操作ごとに許可を確認する。'
const withRules = '認証情報を自動適用しません。ルールは同梱資料を参照し、初回配置は利用者が対象を明示して承認した場合だけ案内してください。'
// 検出のフックは、部品が欠けていても道具を止めないので、ここで知らせないと、働いていないことに気付けない。
const broken = '認証情報の検出フック（PreToolUse / UserPromptSubmit）が動作しません（同梱の部品を読み込めない）。ツールの実行は止めませんが、外部通信や認証情報の扱いの念押しは出ません。ユーザーにこの状態を伝え、対処（プラグインを更新するか入れ直す）を案内してください。'

// rules は、規則のひな形を置けるホストか。ひな形があれば、その案内を添える。
export async function run(input, { rules = false } = {}) {
  const parts = await Promise.allSettled(['./prompt-check.mjs', './tool-check.mjs'].map(part => import(part)))
  const lines = [
    ...(parts.some(({ status }) => status === 'rejected') ? [broken] : []),
    ...(!rules ? [usual] : existsSync(template) ? [withRules] : [])
  ]
  return lines.length ? answer(feature, 'context', null, { context: `${label(feature)} ${lines.join(' ')}` }) : without(feature, 'TEMPLATE_MISSING')
}
