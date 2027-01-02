import assert from 'node:assert/strict'

// The time that this process has worked, in milliseconds. A busy machine makes the clock run on while a test waits for its turn, and this hardly at all.
export const worked = () => { const { user, system } = process.cpuUsage(); return Math.round((user + system) / 1000) }

// How many times slower this computer is at the moment than the one on which the limits were set, where this piece of work took 250 ms
const text = 'const fee = (total, member) => member ? 0 : 550 // 送料の計算\n'.repeat(5000)
function slower() {
  const began = worked()
  for (let i = 0; i < 160; i++) text.replace(/(\w+) = \(([^)]*)\)/g, '$2 = $1').split('\n').filter(line => /(?:member|total)[^/]*\/\/ \S+$/.test(line))
  return Math.max(1, (worked() - began) / 250)
}

/**
 * Fails when a piece of work has taken more than `limit` ms of processor time, because something stalls.
 * The servers of the automatic checks are several times slower in one run than in the next. A limit that is passed grows in the measure in which the computer is slow.
 */
export function within(took, limit, what = 'the work') {
  if (took < limit) return
  const times = slower()
  assert.ok(took < limit * times, `${what} took ${took} ms. The limit is ${limit} ms, and this computer is ${times.toFixed(1)} times slower than usual`)
}

// The same for what this process has done since `began`
export const inTime = (began, limit, what) => within(worked() - began, limit, what)
