import { redact } from './secrets.mjs'

// 画面・CI の記録・AI の読む出力に出す文。秘密値を伏せ、制御文字と見えない文字を \\u の表記に替える（行を消す、書き足すなどの細工を防ぐ）。
export const shown = text => redact(text).replace(/[\p{Cc}\p{Cf}\u2028\u2029]/gu, c => `\\u{${c.codePointAt(0).toString(16)}}`)
// 改行を含む文（失敗の説明など）。
export const shownLines = text => String(text).split('\n').map(shown).join('\n')
// JSON に出す値の全ての文字列。
export const shownValue = value => typeof value === 'string' ? shownLines(value) : Array.isArray(value) ? value.map(shownValue) : value && typeof value === 'object' ? Object.fromEntries(Object.entries(value).map(([key, item]) => [key, shownValue(item)])) : value

// 理由コードの一覧。[区分, 重さ, 意味]。重さは error（不合格）・skipped（未検査）・warning・info。
// 区分は validate が別々に判定する単位。規格への適合（standard）と、この設計のリリース条件（release）を混ぜない。
export const reasons = {
  // 規格への適合
  MANIFEST_SCHEMA: ['standard', 'error', 'manifest が Agent Plugins v1.0.0 の Schema に合わない'],
  LOCATION_KIND: ['standard', 'error', '固定の場所の種類が違う（skills はディレクトリ、plugin.json と mcp.json は通常のファイル）'],
  MCP_SCHEMA: ['standard', 'error', 'mcp.json が Agent Plugins v1.0.0 の Schema に合わない'],
  MCP_URL: ['standard', 'error', 'リモートの URL が規格に合わない（絶対の HTTP(S)、ユーザー情報とフラグメントなし、HTTP はループバックだけ）'],
  MCP_CWD: ['standard', 'error', 'cwd が、基準のディレクトリ（プラグインのルートかデータ領域）の外に出る'],
  MCP_HEADERS: ['standard', 'error', 'ヘッダーの名前が大小文字を除いて重なっているか、書式に合わない'],
  SKILL_FRONTMATTER: ['standard', 'error', 'SKILL.md の frontmatter を読めない'],
  SKILL_NAME: ['standard', 'error', 'Skill の name が書式に合わないか、ディレクトリ名と違う'],
  SKILL_DESCRIPTION: ['standard', 'error', 'Skill の description が 1〜1024 文字の文字列でない'],
  SKILL_LICENSE: ['standard', 'error', 'Skill の license が文字列でない'],
  SKILL_COMPATIBILITY: ['standard', 'error', 'Skill の compatibility が 1〜500 文字の文字列でない'],
  SKILL_METADATA: ['standard', 'error', 'Skill の metadata が文字列どうしの対応でない'],
  // リリース条件（標準違反ではない）
  RELEASE_FIELD: ['release', 'error', 'リリースに要る項目（版・説明・作者名・ライセンス）が無い'],
  RELEASE_NAME: ['release', 'error', '名前が、このマーケットプレイスの書式（英小文字で始まる kebab-case、Windows の予約名でない）に合わない'],
  RELEASE_LICENSE: ['release', 'error', 'ライセンスが MIT でないか、LICENSE の本文・著作権の行が正しくない'],
  RELEASE_NOTICES: ['release', 'error', '第三者の資料の出典台帳と、ライセンスの本文がそろっていない'],
  // 配置
  LAYOUT_ENTRY: ['layout', 'error', '許可していないファイルかディレクトリがある'],
  LAYOUT_REQUIRED: ['layout', 'error', '必須のファイルが無い'],
  LAYOUT_FORBIDDEN: ['layout', 'error', 'その配布先に置かないものが混ざっている'],
  LAYOUT_SCRIPTS: ['layout', 'error', 'スクリプトの置き場が決まりに合わない'],
  PATH_LINK: ['layout', 'error', 'シンボリックリンクかジャンクションがある'],
  PATH_NAME: ['layout', 'error', 'どれかの OS で使えない名前がある'],
  PATH_CASE: ['layout', 'error', '大小文字だけが違うパスがある'],
  PATH_DUPLICATE: ['layout', 'error', '同じ出力先に 2 つ以上のファイルが向いている'],
  MODE_EXECUTABLE: ['layout', 'error', '実行属性を持つファイルがある'],
  SOURCE_IGNORED: ['layout', 'warning', 'Git が無視するファイルが、正本の中にある。きれいに取り出した先には無いので、配布物に入れない'],
  TEXT_ENCODING: ['layout', 'error', 'UTF-8 の文字のファイルとして読めない'],
  TEXT_BOM: ['layout', 'error', 'BOM が付いている'],
  TEXT_NEWLINE: ['layout', 'error', '改行が LF でない。Git の設定（core.autocrlf）で変わったなら、.gitattributes に「* text=auto eol=lf」を書いて、取り出し直す'],
  TEXT_ASCII: ['layout', 'error', '.ps1 に ASCII でない文字がある'],
  // 意味
  SOURCE_JSON: ['semantic', 'error', 'JSON として読めない'],
  TARGETS_SCHEMA: ['semantic', 'error', 'targets.json が Schema に合わない'],
  FEATURES_SCHEMA: ['semantic', 'error', 'features.json が Schema に合わない'],
  ADAPTER_SCHEMA: ['semantic', 'error', 'adapter.json が Schema に合わない'],
  HOOKS_SCHEMA: ['semantic', 'error', 'アダプターの hooks.json が Schema に合わない'],
  OVERLAY_SCHEMA: ['semantic', 'error', 'frontmatter に重ねる項目が Schema に合わない'],
  NAME_MISMATCH: ['semantic', 'error', 'targets.json・plugin.json・カタログ・ディレクトリの名前が一致しない'],
  ADAPTER_MISSING: ['semantic', 'error', '対象のアダプターが無いか、対象の指定が違う'],
  ID_UNCLASSIFIED: ['semantic', 'error', '許可一覧の項目が、必須・任意・未対応のどれにも分類されていない'],
  ID_DUPLICATED: ['semantic', 'error', '同じ項目が 2 つ以上に分類されている'],
  ID_UNKNOWN: ['semantic', 'error', '許可一覧に無い項目を分類している'],
  ADAPTER_UNUSED: ['semantic', 'warning', 'targets.json に無い配布先のアダプターが残っている。使わないなら消す'],
  OUTPUT_INCOMPLETE: ['semantic', 'error', '有効にした機能に要るファイルが、組み立てた配布物に入らない'],
  SKILL_FIELD: ['semantic', 'error', '正本の frontmatter に、共通でない項目がある。ホスト固有の項目はアダプターに置く'],
  AGENT_FIELD: ['semantic', 'error', '役割定義の frontmatter が、name（ファイル名と一致）と description だけでない'],
  SKILL_MISSING: ['semantic', 'error', '許可した Skill の実体が無い'],
  SKILL_UNLISTED: ['semantic', 'info', '正本にあるが、許可一覧に無い Skill。出力しない'],
  SKILL_RUNTIME: ['semantic', 'warning', '同梱スクリプトを使う Skill なのに、必要なランタイムが compatibility に書かれていない'],
  SKILL_LINES: ['semantic', 'error', 'SKILL.md が 200 行を超えている'],
  MCP_FILE: ['semantic', 'error', 'MCP サーバーの定義が指す同梱ファイルが、配布物に無い'],
  MCP_MISSING: ['semantic', 'error', '許可した MCP サーバーの定義が無い'],
  MCP_UNLISTED: ['semantic', 'info', '正本にあるが、許可一覧に無い MCP サーバー。出力しない'],
  FEATURE_UNDEFINED: ['semantic', 'error', '許可した固有機能の定義が features.json に無い'],
  FEATURE_FILE: ['semantic', 'error', '固有機能に要るファイルが無い'],
  FEATURE_UNREGISTERED: ['semantic', 'error', '出力する固有機能の登録が、アダプターの hooks.json に無い'],
  FEATURE_UNEXPECTED: ['semantic', 'error', 'アダプターの hooks.json に、定義か許可の無い機能の登録がある'],
  FEATURE_UNLISTED: ['semantic', 'info', 'features.json にあるが、許可一覧に無い固有機能。出力しない'],
  SHARED_MISSING: ['semantic', 'error', '共有スクリプトの正本が無いか、targets.json の shared に指定が無い'],
  RESTRICTION_UNEXPRESSED: ['semantic', 'error', '制限の宣言があるのに、制限を重ねずに出力しようとしている'],
  RESTRICTION_UNDECLARED: ['semantic', 'error', 'アダプターに制限の指定があるのに、restrictions に宣言が無い'],
  REFERENCE_BROKEN: ['semantic', 'error', 'リンク先が配布物の中に無い'],
  REFERENCE_FORM: ['semantic', 'error', '相対でないリンクか、配布物の外を指すリンク'],
  REFERENCE_DEPTH: ['semantic', 'warning', 'SKILL.md から 2 段以上先の資料への参照'],
  HOST_SPECIFIC: ['semantic', 'error', 'SKILL.md の本文に、特定のホストの変数・道具・設定の場所がある。references/host.md に分ける'],
  HOST_SPECIFIC_NOTE: ['semantic', 'info', '同梱資料に、特定のホストの変数・道具・設定の場所がある（表記の説明なら問題ない）'],
  HOST_NOTES: ['semantic', 'error', '補足（references/host.md）が要るのに無いか、守りが無いことが書かれていない'],
  README_MARKER: ['semantic', 'error', 'README の差し込み位置が無いか、2 つ以上ある'],
  COMMAND_COLLISION: ['semantic', 'error', 'コマンドと Skill の名前が重なっている'],
  BUNDLE_INVALID: ['semantic', 'error', 'bundle の指定が正しくない'],
  HOST_VERSION: ['semantic', 'error', 'ホストの最低対応版が、生成するものに要る下限より低いか、プラグインの間でそろっていない'],
  DEPENDENCY_UNRESOLVED: ['semantic', 'error', '依存するプラグインが同じカタログに無い'],
  VERIFIED_VERSION: ['semantic', 'error', '「動作を確認した版」が配布物に入っている。台帳に書き、ルートの README にだけ出す'],
  // 固有の形式
  INTERFACE_FIELD: ['native', 'error', 'Codex の interface に、導出される項目がそろっていない'],
  HOOK_PORTABLE: ['native', 'error', '標準版は固有機能を持たない。未対応（unsupported）に分類する'],
  HOOK_EVENT: ['native', 'error', 'そのホストに無いイベント'],
  HOOK_ENTRY: ['native', 'warning', 'フックの入口（run.mjs）に、登録した機能の ID が無い。守りなら、いつも止まる'],
  HOOK_LIMIT: ['native', 'warning', 'フックの入口が自分で終える上限が、登録した打ち切りの秒数以上になっている。ホストに打ち切られて、理由が残らない'],
  HOOK_OVERLAP: ['native', 'warning', '同じ機能の 2 つの matcher が重なるかを、機械では決められない。重なると、同じ判定が 2 回出る'],
  HOOK_HANDLER: ['native', 'error', 'フックの登録の形が正しくないか、生成器が決める項目を書いている'],
  GUARD_UNSUPPORTED: ['native', 'error', '拒否を保証できない配布先に、守りを出力しようとしている'],
  COMMAND_FORM: ['native', 'error', 'コマンドの説明（description）か本文が無いか、frontmatter を読めない'],
  OVERLAY_FIELD: ['native', 'error', 'そのホストが持たない frontmatter の項目'],
  MANIFEST_FIELD: ['native', 'error', 'manifest の追加項目に、生成器が決める項目か、置けない項目がある'],
  EXTENSION_IGNORED: ['native', 'warning', 'core/plugin.json の extensions は、配布物に出ない。ホストの項目は、そのアダプターの adapter.json に書く'],
  MCP_SSE: ['native', 'error', 'sse は、対象の対応を実測で確かめるまで使わない'],
  MCP_COMMAND: ['native', 'error', '同梱の実行ファイル（./ で始まる command）は使わない'],
  MCP_CLAUDE_CWD: ['native', 'error', 'Claude Code 版では、既定と違う cwd を使わない'],
  MCP_CLAUDE_VARIABLE: ['native', 'error', 'Claude Code が環境変数として展開する ${…} がある（引数・環境変数では 2 変数以外、URL とヘッダーでは全て）'],
  MCP_NOT_EXPANDED: ['native', 'warning', 'URL とヘッダーの ${…} は、規格では展開されず、文字のまま送られる'],
  // 安全
  INVISIBLE_TEXT: ['safety', 'error', '見えない文字（双方向の制御、ゼロ幅など）がある'],
  HOST_EXPANSION: ['safety', 'error', 'SKILL.md の本文に、Claude Code が置換・実行する形がある'],
  HOST_EXPANSION_NOTE: ['safety', 'info', '同梱資料に、Claude Code の置換・実行の形がある（説明なら問題ない）'],
  SECRET_VALUE: ['safety', 'error', '秘密値の形をした文字列がある（値は表示しない）'],
  SECRET_UNCHECKED: ['safety', 'skipped', '大きすぎるか、見つかる数が多すぎるので、秘密値の有無を全部は確かめていない'],
  PERSONAL_DATA: ['safety', 'error', '証跡に、個人の値（利用者のホームのパスか、メールアドレス）がある'],
  PERSONAL_LIKELY: ['safety', 'info', '個人の値かもしれない文字列がある。人が確かめる'],
  // 生成差分
  OUTPUT_ABSENT: ['generated', 'error', '配布物が生成されていない'],
  OUTPUT_MISSING: ['generated', 'error', '再生成すると出るファイルが、配布物に無い'],
  OUTPUT_STALE: ['generated', 'error', '再生成すると消えるファイルが、配布物に残っている'],
  OUTPUT_CHANGED: ['generated', 'error', '配布物の内容が、再生成した結果と違う（手で直したか、生成し直していない）'],
  OUTPUT_MODE: ['generated', 'error', '配布物の mode が 100644 でない'],
  MAP_CHANGED: ['generated', 'error', '対応表が、再生成した結果と違う'],
  // 版
  BASE_UNAVAILABLE: ['version', 'skipped', '比較の基準を取得できないので、版の変化を確かめていない'],
  VERSION_NOT_RAISED: ['version', 'error', '配布物が変わったのに、版が上がっていない'],
  VERSION_REUSED: ['version', 'error', '一度使った版の番号を、違う内容で使っている'],
  // 公開範囲
  SCOPE_UNCHECKED: ['scope', 'skipped', '比較の基準を取得できないので、公開範囲の変化を確かめていない'],
  SCOPE_UNDECLARED: ['scope', 'error', '公開範囲の拡大が、台帳の承認待ちに書かれていない'],
  SCOPE_GROWN: ['scope', 'info', '公開範囲の拡大（台帳の承認待ちに記載あり）'],
  // 証跡
  EVIDENCE_PENDING: ['evidence', 'info', '実測合格の記録が無い（掲載の前に要る）'],
  EVIDENCE_REQUIRED: ['evidence', 'error', '掲載する配布物に、同じ内容での実測合格の記録が無い組み合わせがある'],
  EVIDENCE_DEFERRED: ['evidence', 'warning', '緊急の差し替えか例外として、実測を後に回している'],
  LIMITED_UNDECLARED: ['evidence', 'error', '実測の前に掲載する機能の、影響と代わりの手順が、承認待ちに書かれていない'],
  LIMITED_FAILED: ['evidence', 'warning', '実測で不合格になった機能を掲載している。機能を外すか、掲載を取り下げる'],
  EVIDENCE_FAILED: ['evidence', 'error', '不合格の記録がある'],
  // 台帳
  LEDGER_MISSING: ['ledger', 'info', '台帳が無い'],
  LEDGER_SCHEMA: ['ledger', 'error', '台帳が Schema に合わないか、番号が続いていない'],
  LEDGER_UNCHECKED: ['ledger', 'skipped', '比較の基準を取得できないので、台帳が追記だけであることを確かめていない'],
  LEDGER_REWRITTEN: ['ledger', 'error', '台帳の既存の記録が書き換えられている'],
  LEDGER_STATE: ['ledger', 'error', '台帳の状態と、実際の配置が合わない'],
  FROZEN_CHANGED: ['ledger', 'error', '凍結した旧構成が変わっている。import で取り込み直す'],
  // カタログ
  CATALOG_FORM: ['catalog', 'error', 'カタログの書式か、項目が正しくない'],
  CATALOG_SOURCE: ['catalog', 'error', 'カタログの参照先が、そのプラグインの状態と配布先に合わない'],
  CATALOG_README: ['catalog', 'error', 'カタログと、ルートの README の表が合わない'],
  CATALOG_SUPPORT: ['catalog', 'error', 'ルートの README の、対応する版と制限の表が古い。sync-readme で直す'],
  // 旧構成（plugins/<名前>/）
  LEGACY_PACKAGE: ['legacy', 'error', '旧構成のプラグインが、旧構成の決まりに合わない'],
  LEGACY_VERSION: ['legacy', 'error', '旧構成のプラグインの版が上がっていないか、確認していない削除がある'],
  // リポジトリ自身の作業領域
  WORK_TRACKED: ['repository', 'error', '作業領域（.agent/.local/ か、除外した .agent/）に、追跡済みのファイルがある'],
  WORK_IGNORED: ['repository', 'error', '管理対象の .agent/ のファイルが、除外の設定に入っている'],
  WORK_UNIGNORED: ['repository', 'warning', '.agent/.local/ が Git の除外の設定に入っていない']
}

// 操作が止まったときに、--json の reason に入る値。上の指摘とは別で、何かを調べた結果ではない。上の表の WORK_TRACKED と LEDGER_SCHEMA が入ることもある。
export const stops = {
  LOCKED: 'ほかの操作が動いているか、前の操作が途中で終わっている',
  JOURNAL_PENDING: '前の操作が途中で終わり、変更の一覧が残っている。recover で戻す',
  JOURNAL_INVALID: '変更の一覧か、控えの内容が正しくない。何も戻していない',
  PLAN_CONFLICT: '計画した後に、書く先のファイルが変わった。自分の変更は戻してある',
  UNCOMMITTED: '消すか上書きする場所に、コミットしていない内容がある',
  IMPORT_CONFLICT: '旧構成と新構成の両方で変わり、合わせられないファイルがある',
  GIT_FAILED: 'git が動かないか、失敗した',
  GIT_UNREADABLE: 'コミットの中の内容を読めない（一部だけを取得した複製など）',
  GIT_CONFIG_UNSAFE: '開いたリポジトリの Git の設定に、打ち消せない変換の命令がある',
  FAILED: 'そのほかの失敗。理由は message に書く'
}

// validate が 1 つのプラグインについて判定する区分と、check がリポジトリ全体について判定する区分。
export const pluginCategories = { standard: '規格', release: 'リリース条件', layout: '配置', semantic: '意味', native: '固有形式', safety: '安全', generated: '生成差分', version: '版', scope: '公開範囲', evidence: '証跡', ledger: '台帳' }
export const repositoryCategories = { catalog: 'カタログ', legacy: '旧構成', repository: '作業領域', ...pluginCategories }
// pending は、掲載していないので不合格にはしないが、実測の記録が足りない状態。合格とは言わない。
export const verdictLabels = { pass: '合格', fail: '不合格', 'not-checked': '未検査', pending: '未実測あり' }

const order = ['error', 'skipped', 'warning', 'info']

// 見つけたことを集める。区分ごとの判定と、終了コードを出す。
export class Report {
  items = []
  // 正本を読めないなどで、調べられなかった区分。指摘が無くても、合格にしない。
  unexamined = new Set()

  add(code, place, about = '') {
    if (!Object.hasOwn(reasons, code)) throw Error(`理由コードが一覧に無い: ${code}`)
    // 説明には、調べたファイルの中身や名前が写ることがある。
    const [where, detail] = [shown(place), shown(about)]
    const [category, severity, meaning] = reasons[code]
    if (!this.items.some(item => item.code === code && item.where === where && item.detail === detail)) {
      this.items.push({ code, category, severity, where, meaning, detail })
    }
  }

  merge(other) {
    for (const { code, where, detail } of other.items) this.add(code, where, detail)
    for (const category of other.unexamined) this.unexamined.add(category)
  }
  has(severity) { return this.items.some(item => item.severity === severity) }
  get failed() { return this.has('error') }
  // 0 合格、1 不合格、2 未検査あり
  get exitCode() { return this.failed ? 1 : this.has('skipped') || this.unexamined.size ? 2 : 0 }

  verdicts(categories = pluginCategories) {
    const result = {}
    for (const category of Object.keys(categories)) {
      const found = this.items.filter(item => item.category === category)
      result[category] = found.some(item => item.severity === 'error') ? 'fail' : found.some(item => item.severity === 'skipped') || this.unexamined.has(category) ? 'not-checked'
        : found.some(item => ['EVIDENCE_PENDING', 'EVIDENCE_DEFERRED'].includes(item.code)) ? 'pending' : 'pass'
    }
    return result
  }

  sorted() {
    return [...this.items].sort((a, b) => order.indexOf(a.severity) - order.indexOf(b.severity) ||
      a.category.localeCompare(b.category, 'en') || a.where.localeCompare(b.where, 'en') || a.code.localeCompare(b.code, 'en'))
  }

  lines({ verbose = false } = {}) {
    const labels = { error: '不合格', skipped: '未検査', warning: '警告', info: '報告' }
    // 配布先だけが違う同じ指摘は、1 行にまとめる。
    const rows = new Map()
    for (const item of this.sorted().filter(item => verbose || item.severity !== 'info')) {
      const [, target, rest] = /^distributions\/([a-z-]+)\/(.+)$/.exec(item.where) ?? []
      const key = JSON.stringify([item.code, rest ?? item.where, item.detail])
      if (!rows.has(key)) rows.set(key, { item, rest, targets: [] })
      if (target) rows.get(key).targets.push(target)
    }
    return [...rows.values()].map(({ item, rest, targets }) => {
      const where = targets.length > 1 ? `distributions/{${targets.join(',')}}/${rest}` : item.where
      return `${labels[item.severity]} ${item.code} ${where}: ${item.meaning}${item.detail ? `（${item.detail}）` : ''}`
    })
  }
}
