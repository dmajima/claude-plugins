// Wording shared by the console (English, short) and the reports (Japanese).
export const LEVEL_NAMES = { confirmed: '確定', likely: '有力', guess: '推測', refuted: '否定' }
export const STATUS_NAMES = { answered: '回答済み', partial: '確認の残りあり', open: '未回答' }
export const ROLE_NAMES = { fact: '事実', cause: '原因', absent: '不在', complete: '網羅', choice: '推奨', documented: '文書の記載' }
export const VERDICT_NAMES = { upheld: '支持', weakened: '言い過ぎ', refuted: '否定', undecided: '判断できず' }
export const REVIEWER_NAMES = { 'claim-refuter': '反証の担当', 'source-researcher': '外部資料の担当', 'rival-analyst': '別仮説の担当' }
export const SKIP_NAMES = { submodule: 'サブモジュール', link: 'リンク', sparse: '取り出していないファイル（sparse checkout）', closed: '開けないファイルやフォルダ', 'too-large': '5 MB 超', timeout: '時間切れ', binary: 'バイナリ', unreadable: '文字コード不明', secret: '秘密情報のファイル' }

export const span = lines => lines[0] === lines[1] ? String(lines[0]) : lines.join('-')
export const localDate = iso => { const d = new Date(iso); return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-') }

const ids = r => (r.ids ?? []).join(', ')
const list = value => [value ?? []].flat().join(' / ')
const table = {
  counter: [r => `counterexample ${ids(r)}`, r => `反証 ${ids(r)} が成り立つ`],
  indirect: [() => 'no direct support (documents, comments, statements or unofficial pages only)', () => '直接の根拠がない（文書・コメント・証言・公式外の資料だけ）'],
  unsupported: [() => 'no support', () => '根拠がない'],
  stale: [r => `${ids(r)} is ${r.state}`, r => `根拠 ${ids(r)} が記録したときの内容と違う`],
  doubt: [r => `open objection ${ids(r)}`, r => `間接的な反証 ${ids(r)} が残っている`],
  'counter-stale': [r => `objection ${ids(r)} must be checked again`, r => `反証 ${ids(r)} の場所が変わったため、確かめ直しが必要`],
  part: [r => `${ids(r)} is ${r.level}`, r => `前提の ${ids(r)} が${LEVEL_NAMES[r.level]}`],
  depends: [r => `depends on: ${list(r.text)}`, r => `リポジトリの外の値で変わる: ${list(r.text)}`],
  lowered: [r => `lowered: ${r.text}`, r => `控えめに評価: ${r.text}`],
  'no-mechanism': [() => 'no mechanism (code or commit)', () => '仕組みを示すコードの根拠がない'],
  'no-observation': [() => 'no observation (run, log or data)', () => '実際に起きたことを示す観測（再現・ログ・データ）がない'],
  'no-rival': [() => 'no rival cause considered', () => '別の原因を検討していない'],
  rival: [r => `rival ${ids(r)} is not ruled out`, r => `別の原因 ${ids(r)} を否定できていない`],
  'few-scans': [r => `${r.count}/2 scans with different words`, r => `語の違う検索が ${r.count} 件（2 件以上必要）`],
  'scan-unusable': [r => `${ids(r)} read no file or found too many hits`, r => `検索 ${ids(r)} は対象が 0 件か、ヒットが多すぎて使えない`],
  unread: [r => `${ids(r)} could not read ${r.count} file(s)`, r => `検索 ${ids(r)} で読めなかったファイルが ${r.count} 件ある`],
  unsorted: [r => `${r.count} hit(s) unsorted`, r => `仕分けていないヒットが ${r.count} 件ある`],
  unsure: [r => `${r.count} hit(s) marked unsure`, r => `「要確認」が ${r.count} 件ある`],
  found: [r => `${r.count} hit(s) are in scope`, r => `該当する箇所が ${r.count} 件ある`],
  'scan-changed': [r => `${ids(r)} finds different lines now`, r => `検索 ${ids(r)} の結果が、記録したときと変わっている`],
  'empty-cells': [r => `empty cells: ${list(r.text)}`, r => `比較表に空きがある: ${list(r.text)}`],
  'unknown-must': [r => `unknown on a must criterion: ${list(r.text)}`, r => `必須条件に不明がある: ${list(r.text)}`],
  'no-pick': [() => 'the table names no pick', () => '比較表で、勧める候補が決まっていない'],
  'weak-cells': [r => `cells without direct, current evidence: ${list(r.text)}`, r => `比較表に、直接の根拠がないか、根拠が変わったマスがある: ${list(r.text)}`],
  review: [r => `needs review by ${r.role} (${r.count}/${r.needed})`, r => r.role === 'source-researcher' ? '外部資料の独立した確認が未実施' : `独立した反証が足りない（${r.count}/${r.needed}）`],
  'review-outdated': [r => `changed after ${r.role} approved it. Ask again (${r.count}/${r.needed})`, r => `支持されたあとに内容が変わったため、反証のやり直しが必要（${r.count}/${r.needed}）`],
  weakened: [r => `overstated according to ${ids(r)}`, r => `反証担当が「言い過ぎ」と判定した（${ids(r)}）`],
  disputed: [r => `disputed by ${ids(r)} without a place`, r => `反証担当が否定した。反例の場所は示されていない（${ids(r)}）`],
  'no-answer': [() => 'set "answer" to a claim', () => '答えの主張が決まっていない'],
  'answer-replaced': [r => `answer ${r.ids?.[0]} was replaced by ${r.ids?.[1]}`, r => `答えの ${r.ids?.[0]} は ${r.ids?.[1]} に書き直された`],
  'answer-weak': [r => `answer ${ids(r)} is ${r.level}`, r => `答えの ${ids(r)} が${LEVEL_NAMES[r.level]}`],
  role: [r => `answer ${ids(r)} must name its role: ${[r.text ?? []].flat().join(', ')}`, r => `答えの ${ids(r)} の役割が、問いの型に合っていない`],
  'open-check': [r => `${ids(r)} open: ${r.text}`, r => `未確認の項目: ${r.text}`]
}
export const REASONS = Object.keys(table)
export const inEnglish = reason => table[reason.code][0](reason)
export const inJapanese = reason => table[reason.code][1](reason)
