// Intentional native entry points. A new folder must never widen the catalog silently.
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'

const all = {
  'anaguma': 'audit-config audit-deps audit-report audit-retest audit-scope audit-static maintain-references orchestrator-audit',
  'coding':'coding-csharp coding-css coding-html coding-javascript coding-php coding-python coding-sql coding-typescript orchestrator-coding orchestrator-design project-conventions',
  'connector': 'ailead azure backlog github google-workspace local-preflight projectboard render-check slack',
  'convert-doc': 'doc-add-design-html doc-add-design-pptx doc-convert-from-pptx doc-convert-html doc-convert-pdf doc-convert-pptx',
  'credentials-manager': 'credentials-manager credentials-reader local-vault',
  'deep-code-review': 'code-review code-review-architecture code-review-frontend code-review-implementation code-review-security code-review-spec-inference code-review-testing env-setup local-review pr-review',
  'deep-test': 'local-report orchestrator-test test-analyze test-design test-environment test-fixture test-report test-review test-run-functional test-run-integration test-run-performance test-run-scenario test-run-security test-run-unit test-setup',
  'design-bridge': 'bridge-mock local-design mock-capture',
  'extension-toolkit': 'agent-toolkit command-toolkit environment-setup-toolkit extension-review hook-toolkit marketplace-publish marketplace-toolkit mit-license-toolkit native-toolkit plugin-toolkit readme-toolkit skill-toolkit',
  'investigation': 'orchestrator-investigation recheck-findings',
  'maintenance': 'cleanup-workspace plugin-updater sync-settings',
  'meeting-minutes': 'docx-renderer local-minutes md-renderer minutes-composer minutes-reviewer transcript-converter',
  'project-harness': 'harness-define harness-init harness-project harness-update',
  'session-usage': 'local-usage usage-report',
  'skill-router': 'skill-router suggest-skill'
}

export function selected(name, meta) {
  assert.ok(Object.hasOwn(all, name), name)
  assert.equal(meta.skills, './skills/')
  const names = all[name].split(' ').sort()
  const entries = readdirSync(join(repo, 'plugins', name, 'skills'), { withFileTypes: true })
  assert.deepEqual(entries.filter(e => e.isDirectory()).map(e => e.name).sort(), names)
  return names.map(skill => name + ':' + skill)
}

// Match each event and script, including two independent PreToolUse handlers.
export function checkHooks(name, meta, hooks, installed) {
  const expected = []
  if (meta.hooks) {
    assert.equal(meta.hooks, './adapters/codex.json')
    const adapter = JSON.parse(readFileSync(join(repo, 'plugins', name, meta.hooks), 'utf8'))
    for (const [event, groups] of Object.entries(adapter.hooks)) {
      for (const group of groups) for (const hook of group.hooks) {
        expected.push([event[0].toLowerCase() + event.slice(1), hook.command.replace('${PLUGIN_ROOT}', () => installed)])
      }
    }
  }
  assert.deepEqual(hooks.map(h => [h.eventName, h.command]).sort(), expected.sort(), name)
  for (const hook of hooks) assert.equal(hook.trustStatus, 'untrusted')
}
