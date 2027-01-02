// 発行元が形を決めている秘密値。進捗と設定に書く前に確かめ、画面に出す説明からも伏せる。
// どの式も、長さに上限を置き、長い入力でも、長さに比例する時間で終わるようにする。かっこの中が、値の部分。3 つ目は、値だけに
// 当てる条件で、鍵の見本、ふつうの文、パスを除く。
// / で区切ったパスは、値とみなさない。無作為な値は、大小文字と数字が細かく入れ替わる。
const scrambled = text => (text.match(/[a-z](?=[A-Z0-9])|[A-Z](?=[0-9])|[0-9](?=[A-Za-z])/g) ?? []).length
const isPath = value => value.includes('/') && value.split('/').every(part => scrambled(part) < 4)
// Basic の値は、「利用者名:パスワード」を Base64 にしたもの。鍵を利用者名に置いてパスワードを空にする形と、ASCII でない文字もある。
const isPair = value => {
  const data = Buffer.from(value, 'base64')
  const text = data.toString('utf8')
  const plain = text.includes('\ufffd') ? data.toString('latin1') : text
  return plain.includes(':') && !/[\x00-\x1f\x7f-\x9f]/.test(plain)
}
const shapes = [
  ['クラウドの鍵', /\b(?:AKIA|ASIA|ABIA|ACCA)([0-9A-Z]{16})\b/g],
  ['GitHub のトークン', /\b(?:gh[pousr]_|github_pat_)([A-Za-z0-9_]{22,255})/g],
  ['GitLab のトークン', /\bgl(?:pat|dt|rt|cbt|ptt|ft|soat)-([A-Za-z0-9_-]{20,255})/g],
  ['Slack のトークン', /(?:\bxox[abeoprs]-|\bxapp-\d-|hooks\.slack\.com\/(?:services|workflows)\/)([A-Za-z0-9/-]{10,255})/g],
  ['Google の鍵', /\b(?:AIza|GOCSPX-|ya29\.)([0-9A-Za-z_-]{20,255})/g],
  ['モデルの API の鍵', /\bsk-((?:[a-z]{2,12}-)?[A-Za-z0-9_-]{20,255})/g],
  ['パッケージ管理のトークン', /\b(?:npm_(?=[A-Za-z0-9]{36}(?![A-Za-z0-9_]))|pypi-AgE|dckr_[po]at_)([A-Za-z0-9_-]{27,255})/g],
  ['決済の鍵', /\b(?:[sr]k_(?:live|test)_|whsec_)([A-Za-z0-9+/=]{20,255})/g],
  ['ストレージの鍵', /\b(?:AccountKey|SharedAccessKey)=([A-Za-z0-9+/]{40,255}={0,2})/g],
  ['秘密鍵', /-----BEGIN (?:[A-Z0-9]{1,12} ){0,3}PRIVATE KEY(?: BLOCK)?-----((?:(?!-----END)[\s\S]){0,20000})/g, value => /[A-Za-z0-9+/]{16}/.test(value)],
  ['署名つきトークン', /\beyJ[A-Za-z0-9_-]{10,2000}\.(eyJ[A-Za-z0-9_-]{10,8000}\.[A-Za-z0-9_-]{10,2000})/g],
  ['認証のヘッダー', /\bBearer\s{1,4}([A-Za-z0-9._~+/-]{20,2000}=*)/g, value => /\d.*[A-Za-z]|[A-Za-z].*\d/.test(value) && !isPath(value)],
  ['認証のヘッダー', /\bBasic\s{1,4}([A-Za-z0-9+/]{16,2000}={0,2})/g, isPair]
]

// 伏せ字は値ではない。同じ文字の繰り返しか、途中を省いたもの。
const masked = value => new Set(value.replace(/^[a-z]{1,12}-/, '')).size < 3 || /\.{3}|x{6}/i.test(value)
const isValue = (value, extra) => !masked(value) && (!extra || extra(value))

// 文に含まれる秘密値の種類。無ければ undefined。値そのものは返さない。
export function secretKind(text) {
  return shapes.find(([, shape, extra]) => [...text.matchAll(shape)].some(([, value]) => isValue(value, extra)))?.[0]
}

export const redact = text => shapes.reduce((rest, [, shape, extra]) =>
  rest.replace(shape, (found, value) => (isValue(value, extra) ? '***' : found)), text)
