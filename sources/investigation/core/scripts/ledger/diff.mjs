// Where two versions of a file differ: from which line up to which one in the old version, then the same in the new one. Counted from 0, without the last one.
export function differences(a, b) {
  const parts = []
  let i = 0, j = 0
  for (const [p, q] of [...matched(a, b, [0, a.length, 0, b.length]), [a.length, b.length]]) {
    if (p > i || q > j) parts.push([i, p, j, q])
    i = p + 1; j = q + 1
  }
  return parts
}

// The lines that both versions have, in their order. In a long part, those that stand just once in each version are the fixed points. In a short one the longest common sequence counts.
function matched(a, b, [i, iEnd, j, jEnd], found = [], depth = 0) {
  const tail = []
  while (i < iEnd && j < jEnd && a[i] === b[j]) found.push([i++, j++])
  while (i < iEnd && j < jEnd && a[iEnd - 1] === b[jEnd - 1]) tail.push([--iEnd, --jEnd])
  if ((iEnd - i) * (jEnd - j) <= 1e6) longest(a, b, [i, iEnd, j, jEnd], found)
  else if (depth < 50) {
    const points = fixed(a, b, [i, iEnd, j, jEnd])
    for (const [p, q] of points) { matched(a, b, [i, p, j, q], found, depth + 1); found.push([p, q]); i = p + 1; j = q + 1 }
    if (points.length) matched(a, b, [i, iEnd, j, jEnd], found, depth + 1)
  }
  while (tail.length) found.push(tail.pop())
  return found
}

function longest(a, b, [i, iEnd, j, jEnd], found) {
  const n = iEnd - i, m = jEnd - j, size = new Uint16Array((n + 1) * (m + 1)), at = (p, q) => p * (m + 1) + q
  for (let p = n - 1; p >= 0; p--) for (let q = m - 1; q >= 0; q--) size[at(p, q)] = a[i + p] === b[j + q] ? size[at(p + 1, q + 1)] + 1 : Math.max(size[at(p + 1, q)], size[at(p, q + 1)])
  for (let p = 0, q = 0; p < n && q < m;) if (a[i + p] === b[j + q]) found.push([i + p++, j + q++]); else if (size[at(p + 1, q)] >= size[at(p, q + 1)]) p++; else q++
}

// As many of these lines as keep their order: the longest increasing sequence.
function fixed(a, b, [i, iEnd, j, jEnd]) {
  const once = (rows, from, to) => { const seen = new Map(); for (let k = from; k < to; k++) seen.set(rows[k], seen.has(rows[k]) ? -1 : k); return seen }
  const right = once(b, j, jEnd), ends = [], before = new Map()
  for (const [line, p] of once(a, i, iEnd)) {
    const point = [p, right.get(line) ?? -1]
    if (Math.min(...point) < 0) continue
    let low = 0, high = ends.length
    while (low < high) { const mid = (low + high) >> 1; if (ends[mid][1] < point[1]) low = mid + 1; else high = mid }
    before.set(point, ends[low - 1])
    ends[low] = point
  }
  const found = []
  for (let point = ends.at(-1); point; point = before.get(point)) found.push(point)
  return found.reverse()
}
