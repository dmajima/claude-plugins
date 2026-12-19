// Check before loading any task inputs, writing receipts or starting a CLI.
export function requireLocalModelRun() {
  if (process.env.GITHUB_ACTIONS || /^(true|1)$/i.test(process.env.CI ?? '')) {
    throw Error('Live model tests must run locally, outside CI')
  }
}
