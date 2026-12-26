// 結果の伝え方。理由コードと、見えない文字を残さない JSON。
import { redact } from './secrets.mjs'

// 拒むときの理由コードと、その意味。README.md の一覧と同じ内容にする（試験が一致を確かめる）。
export const reasons = Object.freeze({
  USAGE: '引数が正しくない',
  OWNER_REQUIRED: '--apply には、ロックに書く --owner が要る',
  NODE_TOO_OLD: 'Node.js 24 以上が要る',
  GIT_FAILED: 'git を動かせないか、途中で失敗した',
  NOT_GIT_ROOT: 'Git の作業ツリーのルートではない',
  NO_COMMIT: 'コミットが 1 つも無い',
  DETACHED_HEAD: 'ブランチの上にいない（detached HEAD）',
  TRACKED_FILES: '.agent/.local/ に追跡済みのファイルがある',
  NESTED_REPOSITORY: '経路の途中に、別の Git リポジトリがある',
  LINKED_PATH: '経路にリンクか別名がある',
  PATH_BLOCKED: '経路にあるものの種類（ファイルとディレクトリ）が違う',
  FILE_TOO_LARGE: 'ファイルが大きすぎる',
  GITIGNORE_FAILED: '.gitignore に行を足せない',
  TIMEZONE_INVALID: '.agent/project.md のタイムゾーンの指定が正しくない',
  TOPIC_INVALID: '作業内容の名前が規則に合わない',
  NUMBERS_EXHAUSTED: 'その日の番号が 99 まで使われている',
  TASK_INVALID: '作業 ID の形が正しくない',
  TASK_NOT_FOUND: 'その作業 ID の作業フォルダが無い',
  PROGRESS_INVALID: 'progress.md の書式を読めない',
  BRANCH_MISMATCH: '進捗のブランチが、今のブランチと違う',
  BASE_MISMATCH: '基準コミットが、今の HEAD にもその祖先にも無い',
  ARTIFACT_INVALID: '成果物の相対パスが正しくないか、実体が無い',
  PROGRESS_LOCKED: 'ほかの更新が、progress.md のロックを持っている',
  PROGRESS_CONFLICT: 'progress.md が、読んだときから変わっている',
  LOCK_NOT_FOUND: 'ロックが無い',
  LOCK_RECENT: '取得から 10 分を超えていないロックは解かない',
  LOCK_UNCONFIRMED: 'ロックを解くには、利用者の確認が要る',
  LOCK_CHANGED: '確かめた後に、ロックが別のものに変わった',
  LOCK_OCCUPIED: 'ロックの中に、所有者の記録のほかのものがある',
  SECRET_FOUND: '秘密値の形をした文字列がある',
  APPROVAL_FOUND: '完了の判定か、実行の許可を表す項目がある',
  INPUT_INVALID: '渡された JSON が、設定の書式に合わない',
  SCHEMA_INVALID: '渡された Schema を使えない',
  SCHEMA_MISMATCH: '設定が、渡された Schema に合わない',
  SETTINGS_INVALID: '既にある設定ファイルが、設定の書式に合わない',
  SETTINGS_NEWER: '既にある設定ファイルのほうが、書式版が新しい',
  SETTINGS_FORMAT_CHANGED: '既にある設定ファイルと、書式版が違う',
  SETTINGS_LOCKED: 'ほかの保存が、設定ファイルのロックを持っている',
  SETTINGS_CONFLICT: '設定ファイルが、読んだときから変わっている',
  HOME_UNKNOWN: '利用者のホームを、OS のアカウント情報から求められない',
  IO_FAILED: 'ファイルの読み書きに失敗した',
  INTERNAL: '想定していない失敗が起きた'
})

// 説明には、第三者が書いた文（リンクの宛先など）が入ることがあるので、秘密値の形をしたものを伏せ、長さに上限を置く。
const detailLimit = 2000
export class Refusal extends Error {
  constructor(reason, detail = '', facts = {}) {
    const text = redact(detail)
    super(reasons[reason] + (text && `。${text.length > detailLimit ? text.slice(0, detailLimit) + '…' : text}`))
    this.reason = reason
    this.facts = facts
  }
}

export function check(ok, reason, detail, facts) {
  if (!ok) throw new Refusal(reason, detail, facts)
}

// 進捗・設定・ファイル名は、第三者が書いたものでありうる。人にも端末にも見えないのに、モデルには読める文字
// （双方向制御、ゼロ幅、制御文字など）は、値を変えずに \u の表記にする。JSON の文字列の中に生の改行は現れないので、
// 残した改行は、字下げを付けたときの整形だけ。
const unseen = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/gu
export const toJson = (value, indent) => JSON.stringify(value, null, indent).replace(unseen, text => (text === '\n' ? text
  : Array.from({ length: text.length }, (_, i) => '\\u' + text.charCodeAt(i).toString(16).padStart(4, '0')).join('')))
