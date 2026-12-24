// SessionStart only. Says whether the product has reached the threshold of commits since the baseline, with the
// count of harness.mjs. The values come checked from read-state.mjs. Nothing is written.
import { gitAt } from '../project-files.mjs'
import { reaches } from '../screens/drift.mjs'

try {
  const [root, baseline, threshold] = process.argv.slice(2)
  process.stdout.write(reaches(gitAt(root), baseline, 'HEAD', Number(threshold)) ? 'reached' : 'below')
} catch {
  process.exitCode = 1
}
