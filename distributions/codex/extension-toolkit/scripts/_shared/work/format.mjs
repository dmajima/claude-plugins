// 設定の中身の検査。書式版、Schema、保存しない値（秘密値、完了の判定、実行の許可）。
import { Refusal, check } from './report.mjs'
import { defines, problemsIn } from './schema.mjs'
import { secretKind } from './secrets.mjs'

// 完了の判定と、実行の許可を表す項目。次の作業へ引き継がないので、設定には残さない。
const carried = /^(?:approved|approval|permissions?|authorized|completed|done|status)$/i

const decoder = new TextDecoder('utf-8', { fatal: true })
const depthLimit = 50
const isDeeper = (value, left) => value !== null && typeof value === 'object' &&
  (!left || Object.values(value).some(item => isDeeper(item, left - 1)))

// 正の整数の formatVersion を持つ JSON のオブジェクト。読み書きの往復で値が変わる数（2^53 を超える整数など）は、黙って
// 丸めないよう、ここで拒む。
export function parse(data, reason) {
  let text, value
  try { text = decoder.decode(data) } catch { throw new Refusal(reason, 'UTF-8 で書かれていない') }
  try {
    value = JSON.parse(text, (key, item, { source }) => {
      const kept = typeof item !== 'number' || (Number.isFinite(item) && (Number.isSafeInteger(item) || !/^-?\d+$/.test(source)))
      check(kept, reason, '正確に表せない数がある。文字列にする')
      return item
    })
  } catch (error) {
    throw error instanceof Refusal ? error : new Refusal(reason, 'JSON として読めない')
  }
  // 配列や文字列は formatVersion を持てないので、最上位がオブジェクトであることも、これで決まる。
  check(Number.isSafeInteger(value?.formatVersion) && value.formatVersion > 0, reason,
    '最上位をオブジェクトにし、formatVersion に正の整数の書式版を付ける')
  check(!isDeeper(value, depthLimit), reason, `入れ子は ${depthLimit} 段までにする`)
  return value
}

export function conform(schema, value, subject) {
  const problems = schema ? problemsIn(schema, value) : []
  check(!problems.length, 'SCHEMA_MISMATCH', `${subject}の ${problems.length} か所。${problems.slice(0, 5)
    .map(({ path, message }) => `${path}: ${message}`).join('、')}`, { problems: problems.slice(0, 20) })
}

// 値と項目の名前の全てを、[経路, 項目の名前か、文字列の値] で順に出す。
function* leaves(value, path = []) {
  if (typeof value === 'string') yield [path, value]
  if (value !== null && typeof value === 'object') for (const [key, item] of Object.entries(value)) {
    const next = [...path, Array.isArray(value) ? Number(key) : key]
    if (!Array.isArray(value)) yield [next, key, true]
    yield* leaves(item, next)
  }
}

const pointer = path => `/${path.join('/')}`

// 項目の名前が秘密値でも、説明を作るときに伏せるので、出力には出ない。
export function refuseSecrets(value) {
  for (const [path, text] of leaves(value)) {
    const kind = secretKind(text)
    check(!kind, 'SECRET_FOUND', `${pointer(path)} に、${kind}の形をした値がある`)
  }
}

// 調べるのは、最上位と 1 段下。配列は段に数えない。
export function refuseCarried(value, schema) {
  for (const [path, key, isKey] of leaves(value)) {
    if (!isKey || path.filter(part => typeof part === 'string').length > 2 || !carried.test(key)) continue
    check(schema && defines(schema, path), 'APPROVAL_FOUND', `${pointer(path)}。設定として要る項目なら、Schema に定めて --schema で渡す`)
  }
}
