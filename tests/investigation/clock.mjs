// The time that this process has worked, in milliseconds. A busy machine makes the clock run on while a test waits for its turn, and this hardly at all.
export const worked = () => { const { user, system } = process.cpuUsage(); return Math.round((user + system) / 1000) }
