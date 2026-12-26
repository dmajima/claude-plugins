// 秘密値の形をした文字列を探す。利用者の入力の検査と、道具を使う前の検査が、同じ定義を使う。
// 返すのは理由コードだけで、見つけた値は返さない。語句は result.mjs にある。
// 長い入力に当てるので、どの式も、長さに比例する時間で終わる形にする（ある始点から読み進める範囲が、次の始点の範囲と重ならない）。
// 空白の \s は、Unicode の空白も含む。

// 発行元が形を決めている値。有無だけが分かればよいので、長さは下限だけを見る。
const tokens = [
  /sk-[A-Za-z0-9_-]{16}/,
  /gh[opsur]_[A-Za-z0-9]{20}/,
  /github_pat_[A-Za-z0-9_]{20}/,
  /glpat-[A-Za-z0-9_-]{20}/,
  /xox[abprs]-[A-Za-z0-9-]{10}/,
  /(?:AKIA|ASIA)[0-9A-Z]{16}/,
  /AIza[0-9A-Za-z_-]{35}/,
  /eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]/
]
// 左の境目。英数字・_・- が続いていれば、語の途中（task-management-system など）なので、値とみなさない。
// 改行などのエスケープ（\n・\x3D・\u003D、PowerShell の `n）と URL エンコード（%3D・%u003D）の直後は、英数字の続きに見えても境目とする。
const edge = /^|[^A-Za-z0-9_-]|\\[nrtvfe0]|\\x[0-9A-Fa-f]{2}|\\u[0-9A-Fa-f]{4}|`[nrtvf0]|%[0-9A-Fa-f]{2}|%u[0-9A-Fa-f]{4}/

// 上から順に当て、最初に合った種類を返す。
const kinds = [
  ['TOKEN_SHAPE', new RegExp(`(?:${edge.source})(?:${tokens.map(({ source }) => source).join('|')})`)],
  ['BEARER_TOKEN', /[Bb]earer\s+[A-Za-z0-9._~+/=-]{16}/],
  ['BASIC_HEADER', /[Bb]asic\s+[A-Za-z0-9+/=]{16}/],
  // 秘密鍵の先頭の行。PGP の秘密鍵は、KEY の後に BLOCK が続く。
  ['PRIVATE_KEY', /-----BEGIN\s+(?:(?:RSA|DSA|EC|OPENSSH|ENCRYPTED|PGP)\s+)?PRIVATE\s+KEY(?:\s+BLOCK)?-----/]
]
export const secretCodes = kinds.map(([code]) => code)

// 秘密値らしいものがあれば理由コード、無ければ null。NUL は、間に挟んで照合を逃れられるので、除いてから当てる。
export function findSecret(text) {
  const plain = text.replaceAll('\0', '')
  return kinds.find(([, pattern]) => pattern.test(plain))?.[0] ?? null
}
