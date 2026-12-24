// Wording shared by the console (English, short) and the reports (Japanese).
export const LEVEL_NAMES = { confirmed: '確定', likely: '有力', guess: '推測', refuted: '不成立' }
// What a level means, for a reader who meets it for the first time.
export const LEVEL_NOTES = { confirmed: '直接の根拠があり、調べた AI とは別の AI が否定を試みても崩れなかった', likely: '根拠はあるが、確認が残っている', guess: '直接の根拠がない', refuted: '食い違う事実があり、成り立たない' }
export const STATUS_NAMES = { answered: '回答済み', partial: '確認の残りあり', open: '未回答' }
// "old（v1.0 3f2a9c1d2e）の": what was looked at under this name.
export const versionOf = (repo, commit = repo?.head) => [repo?.branch ?? repo?.copy?.at, commit?.slice(0, 10)].filter(Boolean).join(' ')
export const placeName = (scan, repos) => { const version = versionOf(repos.get(scan.repo), scan.commit); return scan.repo + (version ? `（${version}）の` : ' の') }
export const TYPE_NAMES = { explain: '仕様や仕組みを知る', cause: '原因を特定する', impact: '使われている場所や影響の範囲を出す', compare: '候補から選ぶ' }
export const ROLE_NAMES = { fact: '事実', cause: '原因', absent: '不在', complete: '網羅', choice: '推奨', documented: '文書の記載' }
export const VERDICT_NAMES = { upheld: '支持', weakened: '言い過ぎ', refuted: '否定', undecided: '判断できず' }
export const REVIEWER_NAMES = { 'claim-refuter': '反証の担当', 'source-researcher': '外部資料の担当', 'rival-analyst': '別の原因を挙げる担当' }
export const SKIP_NAMES = { submodule: 'サブモジュール', link: 'リンク', sparse: '取り出していないファイル（sparse checkout）', closed: '開けないファイルやフォルダ', uncommitted: '複製元のフォルダにだけある、コミットされていない内容', ignored: 'Git の除外対象', generated: '生成物や道具のフォルダ', 'too-large': '5 MB 超', timeout: '時間切れ', binary: 'バイナリ', unreadable: '文字コード不明', damaged: '壊れた文字を含むファイル', pointer: 'Git LFS に置かれ、中身を取っていないファイル', twin: '大文字と小文字だけが違う名前があり、取り出せないファイル', own: 'この調査の道具自身のファイル', secret: '秘密情報のファイル' }
export const SKIP_WORDS = { submodule: 'a submodule', link: 'a link', sparse: 'not checked out', closed: 'cannot be opened', uncommitted: 'only in the folder that was copied', ignored: 'ignored by Git', 'too-large': 'too large', timeout: 'no time left', binary: 'binary', unreadable: 'unknown encoding', damaged: 'partly unreadable', pointer: 'only a note about it is here, as Git LFS leaves it', twin: 'its name differs from another one only in upper and lower case' }

// Does anything in it speak about the main repository?
export const speaksOfHome = ledger => [...ledger.evidence, ...ledger.scans].some(item => !item.repo && ['file', 'commit', undefined].includes(item.kind))
// A long list says how much of it is not shown.
export const some = (list, most = 20) => list.slice(0, most).join(', ') + (list.length > most ? ` and ${list.length - most} more` : '')
export const span = lines => lines[0] === lines[1] ? String(lines[0]) : lines.join('-')
export const localDate = iso => { const d = new Date(iso); return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-') }

const ids = r => (r.ids ?? []).join(', ')
const list = value => [value ?? []].flat().join(' / ')
const table = {
  counter: [r => `counterexample ${ids(r)}`, r => `食い違う事実 ${ids(r)} がある`],
  indirect: [() => 'no direct support (documents, comments, statements or unofficial pages only)', () => '直接の根拠がない（文書・コメント・証言・公式外の資料だけ）'],
  'role-missing': [() => 'rests on searches alone. Add "role": "absent" (there is none) or "complete" (these are all)', () => '検索だけを根拠にしているが、「ない」と「これで全部」のどちらの主張かが書かれていない'],
  'empty-scan': [r => `${ids(r)} found nothing that belongs to it. That supports only a claim that there is none. Write one with "role": "absent", and rest this claim on it`, r => `検索 ${ids(r)} は該当が 0 件。0 件を支えにできるのは、「ない」という主張だけ`],
  unsupported: [() => 'no support', () => '根拠がない'],
  stale: [r => `${ids(r)} is ${r.state}`, r => `根拠 ${ids(r)} が記録したときの内容と違う`],
  around: [r => `what stands around ${ids(r)} changed. Read it again and quote it under a new ID`, r => `根拠 ${ids(r)} のまわり（囲む条件、同じ関数や節、置き場所のどれか）が、記録したあとに変わった`],
  away: [r => `the repository of ${ids(r)} is not available here, so nothing was compared. Give that folder a name under "repos" again`, r => `${ids(r)} のリポジトリが手元にないため、今の内容と照合していない`],
  blind: [r => `an older version of the plugin recorded ${ids(r)}, so nobody can tell whether what stands around it changed. Read it, then record it again under a new ID`, r => `${ids(r)} は前の版のプラグインの記録で、まわりが変わったかどうかを照合できない`],
  doubt: [r => `open objection ${ids(r)}`, r => `間接的な反証 ${ids(r)} が残っている`],
  'counter-stale': [r => `objection ${ids(r)} must be checked again`, r => `反証 ${ids(r)} の場所が変わったため、確かめ直しが必要`],
  part: [r => `${ids(r)} is ${r.level}`, r => `前提の ${ids(r)} が${LEVEL_NAMES[r.level]}`],
  'part-replaced': [r => `${r.ids[0]} was rewritten as ${r.ids[1]}. Write a new claim on ${r.ids[1]} with "replaces"`, r => `前提の ${r.ids[0]} が ${r.ids[1]} に書き直されたため、この主張も書き直しが必要`],
  depends: [r => `depends on: ${list(r.text)}`, r => `リポジトリの外の値で変わる: ${list(r.text)}`],
  lowered: [r => `lowered: ${r.text}`, r => `控えめに評価: ${r.text}`],
  'no-mechanism': [() => 'no mechanism (code or commit)', () => '仕組みを示すコードの根拠がない'],
  'no-observation': [() => 'no observation (run, log or data)', () => '実際に起きたことを示す観測（再現・ログ・データ）がない'],
  'no-rival': [() => 'no rival cause considered', () => '別の原因を検討していない'],
  rival: [r => `rival ${ids(r)} is not ruled out`, r => `別の原因 ${ids(r)} を否定できていない`],
  'few-scans': [r => `${r.count}/2 scans with different words`, r => `語の違う検索が ${r.count} 件（2 件以上必要）`],
  'scan-unusable': [r => `${ids(r)} read no file or found too many hits. Search with narrower words under a new ID with "replaces": "${ids(r)}"`, r => `検索 ${ids(r)} は対象が 0 件か、ヒットが多すぎて使えない`],
  unread: [r => `${ids(r)} did not search ${r.count}: ${list(r.text)}${r.count > r.text.length ? ' ...' : ''}. Look into them, then search again with them under "not"`, r => `検索 ${ids(r)} で調べていないものが ${r.count} 件ある（${list(r.text)}）`],
  'left-behind': [r => `${ids(r)} does not cover what is not committed in the folder that was copied: ${list(r.text)}${r.count > r.text.length ? ' ...' : ''}. Give that folder a name under "repos" and search there as well, then put these paths under "not"`, r => `検索 ${ids(r)} は、複製元のフォルダにあるコミットされていない内容 ${r.count} 件（${list(r.text)}）を調べていない`],
  'left-unknown': [r => `${ids(r)} comes from a copy of a folder that is too large to tell what is not committed there. Give that folder a name under "repos", then quote and search there instead`, r => `${ids(r)} の複製元のフォルダは大きく、コミットされていない内容があるかを確かめきれていない`],
  'committed-only': [r => `${ids(r)} quotes the committed version of a file that was changed in the folder. Give that folder a name under "repos" and quote it there`, r => `根拠 ${ids(r)} は、コミットされた版の引用。複製元のフォルダでは、そのファイルが変わっている`],
  sealed: [r => `${ids(r)} left ${r.count} file(s) with secrets closed: ${list(r.text)}${r.count > r.text.length ? ' ...' : ''}. Do not open them. Ask the user whether the name is used there, then put them under "not"`, r => `検索 ${ids(r)} は、秘密情報のファイル ${r.count} 件（${list(r.text)}）を開いていない。使われているかは利用者の確認が要る`],
  unsorted: [r => `${r.count} hit(s) unsorted`, r => `仕分けていないヒットが ${r.count} 件ある`],
  unsure: [r => `${r.count} hit(s) marked unsure`, r => `「要確認」が ${r.count} 件ある`],
  found: [r => `${r.count} hit(s) are in scope, so there is a use. Write a claim about it instead`, r => `該当する箇所が ${r.count} 件ある`],
  'scan-changed': [r => `${ids(r)} finds different lines now`, r => `検索 ${ids(r)} の結果が、記録したときと変わっている`],
  'empty-cells': [r => `empty cells: ${list(r.text)}`, r => `比較表に空きがある: ${list(r.text)}`],
  'unknown-must': [r => `unknown on a must criterion: ${list(r.text)}`, r => `必須条件に不明がある: ${list(r.text)}`],
  'no-pick': [() => 'the table names no pick', () => '比較表で、勧める候補が決まっていない'],
  'weak-cells': [r => `cells without direct, current evidence: ${list(r.text)}`, r => `比較表に、直接の根拠がないか、根拠が変わったマスがある: ${list(r.text)}`],
  review: [r => `needs review by ${r.role} (${r.count}/${r.needed})`, r => r.role === 'source-researcher' ? 'Web の資料を、別の AI がまだ開き直していない' : r.count ? `別の AI による反証が、${r.needed} 回のうち ${r.count} 回しか済んでいない` : '別の AI による反証を、まだ受けていない'],
  'review-outdated': [r => `changed after ${r.role} approved it. Ask again (${r.count}/${r.needed})`, () => '別の AI が支持したあとに内容が変わったため、反証のやり直しが必要'],
  weakened: [r => `overstated according to ${ids(r)}. Write a narrower claim with "replaces"`, r => `反証の担当が「言い過ぎ」と判定した（${ids(r)}）`],
  disputed: [r => `disputed by ${ids(r)} without a place. Look into it, then write a new claim with "replaces"`, r => `反証の担当が否定した。反例の場所は示されていない（${ids(r)}）`],
  undecided: [r => `${r.role} could not decide (${ids(r)}). Add what was missing, then ask again`, r => `別の AI が反証を試みたが、材料が足りず判断できなかった（${ids(r)}）`],
  'no-answer': [() => 'set "answer" to a claim', () => '答えの主張が決まっていない'],
  'answer-replaced': [r => `answer ${r.ids?.[0]} was replaced by ${r.ids?.[1]}`, r => `答えの ${r.ids?.[0]} は ${r.ids?.[1]} に書き直された`],
  'answer-weak': [r => `answer ${ids(r)} is ${r.level}`, r => `答えの ${ids(r)} が${LEVEL_NAMES[r.level]}`],
  role: [r => `answer ${ids(r)} must name its role: ${[r.text ?? []].flat().join(', ')}`, r => `答えの ${ids(r)} の役割が、問いの型に合っていない`],
  'check-level': [r => `${r.ids[0]} rests on ${r.ids[1]}, which is ${r.level}`, r => `確認した項目 ${r.ids[0]} の答え ${r.ids[1]} が${LEVEL_NAMES[r.level]}`],
  'no-scan': [() => 'no search was recorded. Add one under "scans"', () => 'この問いでは、検索をまだしていない'],
  'open-check': [r => `${ids(r)} open: ${r.text}`, r => `未確認の項目: ${r.text}`]
}
export const REASONS = Object.keys(table)
export const inEnglish = reason => table[reason.code][0](reason)
export const inJapanese = reason => table[reason.code][1](reason)
