// 助言の結果の形と、理由コード。ホストの入口・手動検査・CI が、同じ形で受け取る。形は native/schemas/toolkit/ の hook-result の advice。
//
//   { formatVersion: 1, feature, status, reasons: [{ code, count }], count, skills: [...], detail: [...] }
//
// detail は利用者だけに見せる。パス・プラグイン名・版を含むので、モデルへは渡さない。

// 理由コードの一覧。[状態, 意味]。並びは、reasons に出す順でもある。
// 状態は finding（知らせることがある）・skipped（調べていない）・error（調べる途中で失敗した）。
export const reasons = {
  SOURCE_EDIT: ['finding', '編集するパスに、拡張の正本がある'],
  CATALOG_EDIT: ['finding', '編集するパスに、カタログがある'],
  GENERATED_EDIT: ['finding', '編集するパスに、生成物の distributions/ がある'],
  FROZEN_EDIT: ['finding', '編集するパスに、凍結中の plugins/<名前>/ がある。正本は sources/<名前>/'],
  VERSION_NOT_RAISED: ['finding', '変更のあるプラグインの版が、比較の基準から上がっていない'],
  VERSION_INVALID: ['finding', '版が、数値 3 要素の形でない'],
  VERSION_MISMATCH: ['finding', '旧構成で、ホストごとのマニフェストの版が食い違う'],
  // 対象外
  NOT_TARGET: ['skipped', '編集するパスか、作業ツリーの中に、対象のプラグインが無い'],
  NOT_COMMIT: ['skipped', 'git の直後に commit が続く形の命令でない'],
  // 依存の不足
  GIT_MISSING: ['skipped', 'git が見つからない'],
  // 情報の不足
  WORKTREE_MISSING: ['skipped', 'Git の作業ツリーの中でないか、git が作業ツリーと認めない'],
  WORKTREE_AMBIGUOUS: ['skipped', '編集するパスが、2 つ以上の作業ツリーに分かれる'],
  PATH_OUTSIDE: ['skipped', '編集するパスに、作業ツリーの外のものが混ざる'],
  PATH_UNSUPPORTED: ['skipped', 'ネットワークの場所など、触らないことにしているパスがある'],
  DIRECTORY_UNKNOWN: ['skipped', 'commit を動かす場所（cd の先）を読み取れない'],
  BASE_UNAVAILABLE: ['skipped', '比較の基準にする commit が無い'],
  // 失敗
  INPUT_INVALID: ['error', '入力の形が正しくない'],
  TIME_LIMIT: ['error', '締め切りを過ぎた'],
  GIT_FAILED: ['error', 'git が失敗したか、出力が上限を超えた'],
  GIT_CONFIG_UNSAFE: ['error', 'リポジトリの Git の設定に、打ち消せない命令がある'],
  TARGETS_UNREADABLE: ['error', 'targets.json を読めない'],
  VERSION_UNREADABLE: ['error', '今のマニフェストを読めない'],
  BASE_UNREADABLE: ['error', '比較の基準のマニフェストから、版を読めない'],
  CHECK_FAILED: ['error', '上のどれでもない失敗']
}

const detailLimit = 10
const textLimit = 200
const secret = /(?<![A-Za-z0-9])(?:sk-|gh[opsur]_|github_pat_|AKIA|ASIA|AIza|glpat-|xox[a-z]-|eyJ)|[A-Za-z0-9_-]{48}/
const unseen = /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/gu

// 利用者に見せるパスと名前。秘密らしいものは伏せ、画面に出ない文字は ? に替える。
export const shown = path => path.split('/').map(part => (secret.test(part) ? '[非表示]' : part)).join('/').replace(unseen, '?')

function shorten(text) {
  const characters = Array.from(text.slice(0, 2 * textLimit + 2)) // 1 文字は、長くて 2 単位
  return characters.length > textLimit ? characters.slice(0, textLimit - 1).join('') + '…' : text
}

// items は { code, skills, detail } の列。1 件が、知らせること 1 つか、調べられなかったこと 1 つに当たる。
export function result(feature, items) {
  const known = items.map(item => (Object.hasOwn(reasons, item.code) ? item : { code: 'CHECK_FAILED' }))
  const counted = Object.keys(reasons)
    .map(code => ({ code, count: known.filter(item => item.code === code).length }))
    .filter(({ count }) => count)
  const statuses = new Set(counted.map(({ code }) => reasons[code][0]))
  return {
    formatVersion: 1,
    feature,
    status: ['finding', 'error', 'skipped'].find(status => statuses.has(status)) ?? 'ok',
    reasons: counted,
    count: known.length,
    skills: [...new Set(known.flatMap(({ skills }) => skills ?? []))],
    detail: known.flatMap(({ detail }) => detail ?? []).slice(0, detailLimit).map(shorten)
  }
}
