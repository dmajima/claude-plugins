// V100-10(a) 取り込み直しで、どちらの変更も、断りなく落とさないこと。
// 期待は、設計書 8.1 節（取り込み・途中で止まったときに何も残さない）と、フェーズ 1 の要件（何度でも取り込め、書き足した部分を失わない）、ADR 0003 から決める。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { adapter, core, ledgerFile, targetsFile } from '../support/example.mjs'
import { changeLegacy, claudeCatalog, importedRepository, importPlugin, legacyRepository, legacyRoot } from '../support/legacy.mjs'
import { assertPassed, assertUnchanged, at, cli, cloned, commit, copyFiles, editJson, editText, explain, git, has, initialize, launch, native, readJson, readText, remove, scaffold, sha256, snapshot, temporary, write } from '../support/repo.mjs'

const legacy = t => cloned(t, 'legacy', legacyRepository)
const imported = t => cloned(t, 'imported', importedRepository)
const skill = `${core('mini')}/skills/mini/SKILL.md`
const legacySkill = `${legacyRoot('mini')}/skills/mini/SKILL.md`
const recordFile = 'docs/imports/mini.json'
const manifests = (root, change) => { for (const host of ['.claude-plugin', '.codex-plugin']) editJson(root, `${legacyRoot('mini')}/${host}/plugin.json`, change) }
async function refused(root, ...more) {
  const before = snapshot(root)
  const result = await importPlugin(root, 'mini', ...more)
  assert.equal(result.code, 1, explain(result))
  assertUnchanged(before, snapshot(root), '断ったのに書いた')
  return result
}

describe('V100-10(a) 両方で変わったとき', { concurrency: 6 }, () => {
  test('V100-10(a) 順に意味のある並び（例文）が両方で変わったら、足し合わせずに止まる', async t => {
    const root = await imported(t)
    const settings = `${adapter('codex', 'mini')}/adapter.json`
    editJson(root, settings, data => { data.display.interface.defaultPrompt = ['手で直した例文。'] })
    commit(root, '手を入れた')
    changeLegacy(root, () => editJson(root, `${legacyRoot('mini')}/.codex-plugin/plugin.json`, data => { data.interface.defaultPrompt = ['旧構成で直した例文。'] }))
    const { data } = await refused(root)
    assert.deepEqual(data.conflicts.map(item => item.path), [settings])
    assert.match(data.conflicts[0].reason, /defaultPrompt/)
  })

  test('V100-10(a) 順に意味の無い名前の並び（キーワード）は、両方で足したものと外したものを集める', async t => {
    const root = await imported(t)
    changeLegacy(root, () => manifests(root, data => { data.keywords = ['mini', 'a', 'b'] }))
    assertPassed(await importPlugin(root, 'mini'))
    commit(root, '取り込み直し')
    editJson(root, `${core('mini')}/plugin.json`, data => { data.keywords = ['mini', 'b', '手で足した語'] }) // a を外し、1 つ足す
    commit(root, '手を入れた')
    changeLegacy(root, () => manifests(root, data => { data.keywords = ['a', 'b', 'c'] })) // mini を外し、c を足す
    assertPassed(await importPlugin(root, 'mini'))
    assert.deepEqual([...readJson(root, `${core('mini')}/plugin.json`).keywords].sort(), ['b', 'c', '手で足した語'].sort())
  })

  test('V100-10(a) --ours は、衝突した箇所だけを今の内容にし、同じファイルのほかの変更を取り込む', async t => {
    const root = await imported(t)
    editText(root, skill, text => text.replace('2. 結果を書く。', '2. 手で直した手順。'))
    editJson(root, `${core('mini')}/plugin.json`, data => { data.homepage = 'https://example.com/by-hand' })
    commit(root, '手を入れた')
    changeLegacy(root, () => {
      editText(root, legacySkill, text => text.replace('2. 結果を書く。', '2. 旧構成で直した手順。').replace('- 無し。', '- 旧構成で足した参照。'))
      manifests(root, data => { data.homepage = 'https://example.com/legacy'; data.keywords = ['mini', '旧構成で足した語'] })
    })
    const { data } = await refused(root)
    assert.deepEqual(data.conflicts.map(item => item.path).sort(), [`${core('mini')}/plugin.json`, skill].sort())
    // 片方だけを指定しても、残りの衝突で止まる。
    await refused(root, '--ours', skill)
    assertPassed(await importPlugin(root, 'mini', '--ours', skill, '--ours', `${core('mini')}/plugin.json`))
    const text = readText(root, skill)
    assert.ok(text.includes('2. 手で直した手順。') && !text.includes('旧構成で直した手順'), '衝突した箇所')
    assert.ok(text.includes('- 旧構成で足した参照。'), '衝突していない箇所')
    const manifest = readJson(root, `${core('mini')}/plugin.json`)
    assert.equal(manifest.homepage, 'https://example.com/by-hand')
    assert.ok(manifest.keywords.includes('旧構成で足した語'))
  })

  test('V100-10(a) 衝突していないファイルを --ours で指定したら、断る', async t => {
    const root = await imported(t)
    changeLegacy(root, () => editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。')))
    assert.match((await refused(root, '--ours', skill)).data.message, /衝突していない/)
  })
})

test('V100-10(a) 公開の前の枝の上でも、旧構成で公開した版より上でなければ、合格にしない', async t => {
  const root = await imported(t)
  const base = git(root, 'rev-parse', 'HEAD') // 枝の上の 1.2.1
  editText(root, skill, text => text.replace('- 無し。', '- 直した参照。'))
  assertPassed(await cli(root, ['build', '--name', 'mini', '--apply']))
  assertPassed(await cli(root, ['validate', '--name', 'mini', '--base', base]), '1.2.1 のまま')
  editJson(root, `${core('mini')}/plugin.json`, data => { data.version = '1.2.0' })
  assertPassed(await cli(root, ['build', '--name', 'mini', '--apply']))
  const result = await cli(root, ['validate', '--name', 'mini', '--base', base])
  assert.ok(result.errors.some(item => item.code === 'VERSION_NOT_RAISED' && item.detail.includes('旧構成の 1.2.0')), explain(result))
})

// フックの登録や、置き場の無い項目は変換しない。どちらの取り込みでも、断りなく落とさない。
describe('V100-10(a) 変換しないもの', { concurrency: 6 }, () => {
  const claudeHooks = `${legacyRoot('full')}/adapters/claude-code.json`
  const told = ({ data }) => data.review.filter(item => item.fresh)

  test('V100-10(a) 初回の取り込みで、変換しない項目とファイルを全て知らせる', async t => {
    const root = await legacy(t)
    changeLegacy(root, () => {
      editJson(root, `${legacyRoot('full')}/.claude-plugin/plugin.json`, data => { data.mcpServers = './servers.json'; data.outputStyles = './styles/' })
      editJson(root, `${legacyRoot('full')}/.codex-plugin/plugin.json`, data => { data.apps = './apps/'; data.keywords = ['codex だけの語'] })
      editJson(root, claudeCatalog, data => { data.plugins.find(entry => entry.name === 'full').keywords = ['カタログだけの語'] })
      write(root, `${legacyRoot('full')}/references/hosts/CLAUDE.md`, '# 索引\n')
      write(root, `${legacyRoot('full')}/.claude-plugin/icon.svg`, '<svg/>\n')
    })
    const result = await importPlugin(root, 'full')
    assertPassed(result)
    const { review } = result.data
    for (const [path, word] of [['.claude-plugin/plugin.json', 'mcpServers'], ['.claude-plugin/plugin.json', 'outputStyles'], ['.codex-plugin/plugin.json', 'apps'], ['.codex-plugin/plugin.json', 'keywords'], [claudeCatalog, 'keywords'], ['references/hosts/CLAUDE.md', ''], ['.claude-plugin/icon.svg', ''], ['adapters/claude-code.json', 'フック'], ['adapters/codex.json', 'フック']]) {
      assert.equal(review.filter(item => item.path === path && item.reason.includes(word) && item.reason.includes('変換しない')).length, 1, `${path} ${word}\n${JSON.stringify(review.filter(item => item.path === path))}`)
    }
    assert.deepEqual(told(result), [], '初回は、全てが初めて')
  })

  test('V100-10(a) 取り込み直しでは、変換しないものの変わった所を、ほかの箇所に埋もれさせずに示す', async t => {
    const root = await legacy(t)
    assertPassed(await importPlugin(root, 'full'))
    commit(root, '取り込み')
    const quiet = await importPlugin(root, 'full')
    assert.deepEqual(told(quiet), [], '変わっていない')
    changeLegacy(root, () => {
      editJson(root, claudeHooks, data => {
        data.hooks.PreToolUse[0].matcher = 'Edit|Write|Bash'
        data.hooks.Stop = [{ hooks: [{ type: 'command', command: 'true' }] }]
      })
      editJson(root, `${legacyRoot('full')}/.codex-plugin/plugin.json`, data => { data.apps = './apps/' })
      // 変換するものの、確かめる箇所も 1 つ増える。
      editText(root, `${legacyRoot('full')}/skills/compose/references/steps.md`, text => `${text}\r\n\`references/scripts/hooks/claude-pre.sh\` と adapters/codex.json も見る。\r\n`)
    })
    const again = await importPlugin(root, 'full')
    assertPassed(again)
    const fresh = told(again)
    assert.ok(fresh.some(item => item.path === 'adapters/claude-code.json' && item.reason.includes('/hooks/PreToolUse/0/matcher') && item.reason.includes('/hooks/Stop')), JSON.stringify(fresh))
    assert.ok(fresh.some(item => item.path === '.codex-plugin/plugin.json' && item.reason.includes('apps')), JSON.stringify(fresh))
    assert.ok(fresh.some(item => item.path === 'skills/compose/references/steps.md'), JSON.stringify(fresh))
    assert.deepEqual(again.data.review.slice(0, fresh.length), fresh, '先に並べる')
    assert.ok(again.data.review.length > fresh.length, '検体の確かめ: 前からある箇所も残っている')
    commit(root, '取り込み直し')
    // 文章の出力でも、--verbose なしで示す。
    changeLegacy(root, () => editJson(root, claudeHooks, data => { delete data.hooks.Stop }))
    const said = await launch(process.execPath, [scaffold, 'import', '--name', 'full', '--root', root])
    assert.equal(said.code, 0, said.stderr)
    assert.match(said.stdout, /前回の取り込みから変わった[^\n]*\n {2}adapters\/claude-code\.json [^\n]*\/hooks\/Stop/)
  })

  test('V100-10(a) 2 つの置き場の同じ名前のファイルが、変換で重なるなら、どちらも捨てずに止まる', async t => {
    const root = await legacy(t)
    changeLegacy(root, () => {
      write(root, `${legacyRoot('mini')}/scripts/run.mjs`, "console.log('new')\n")
      write(root, `${legacyRoot('mini')}/references/scripts/run.mjs`, "console.log('old')\n")
    })
    const { data } = await refused(root)
    assert.match(data.message, /references\/scripts\/run\.mjs/)
    assert.match(data.message, /(?<!references\/)scripts\/run\.mjs/)
  })

  // 取り込み元のコミットは、まとめてマージすると無くなる。リポジトリの一部をルートにしていても、同じ内容のコミットを探す。
  test('V100-10(a) リポジトリの一部をルートにしていて、取り込み元のコミットが無くなっていても、取り込み直せる', async t => {
    const from = await legacy(t)
    const outer = temporary(t)
    initialize(outer)
    write(outer, 'README.md', '# 外側\n')
    copyFiles(from, at(outer, 'market'), (path, data) => [path.startsWith('.git/') ? null : path, data])
    commit(outer, '旧構成')
    const root = at(outer, 'market')
    assertPassed(await importPlugin(root, 'mini'))
    for (const file of [recordFile, ledgerFile('mini')]) editText(root, file, text => text.replaceAll(git(outer, 'rev-parse', 'HEAD'), '1'.repeat(40)))
    commit(outer, 'まとめてマージした')
    editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。'))
    commit(outer, '旧構成の変更')
    assertPassed(await importPlugin(root, 'mini'))
    assert.match(readText(root, skill), /旧構成で足した参照/)
  })
})

// 計画の間に復元が進むと、「変えない」とみなしたものが古くなる。台帳だけが「取り込んだ」になり、main の変更が気付かれずに落ちる。
describe('V100-10(a) 取り込みと、ほかの操作の重なり', { concurrency: 2 }, () => {
  test('V100-10(a) 読んだ後に正本か記録が前の内容へ戻っていたら、成功と答えない', async t => {
    const root = await imported(t)
    const { planImport } = await import(pathToFileURL(join(native, 'importer.mjs')))
    const { applyChanges } = await import(pathToFileURL(join(native, 'apply.mjs')))
    const files = [skill, recordFile]
    const old = files.map(path => readText(root, path))
    changeLegacy(root, () => editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。')))
    assertPassed(await importPlugin(root, 'mini'))
    // 取り込みが済んだ状態（強制終了した取り込みが、書いていたもの）を読んで計画する。書くものは無い。
    const plan = planImport(root, 'mini')
    assert.deepEqual([plan.changes, plan.record.before.equals(plan.record.after)], [[], true], '検体の確かめ')
    for (const [i, path] of files.entries()) {
      const now = readText(root, path)
      write(root, path, old[i]) // 復元が、前の内容へ戻した
      assert.throws(() => applyChanges(root, 'import', [], { same: plan.seen }), { code: 'PLAN_CONFLICT' }, path)
      write(root, path, now)
    }
    applyChanges(root, 'import', [], { same: plan.seen })
  })

  test('V100-10(a) 途中で終わった操作が残っていれば、取り込みもほかの操作も、読み始める前に断る', async t => {
    const root = await imported(t)
    const area = '.agent/.local/plugins/extension-toolkit/apply'
    const before = snapshot(root, { except: ['.agent'] })
    for (const left of ['lock/owner.json', 'journal.json']) {
      write(root, `${area}/${left}`, { formatVersion: 1, operation: 'import', changes: [] })
      for (const args of [['import', '--name', 'mini'], ['build', '--name', 'mini'], ['build', '--all'], ['record', '--name', 'mini', '--type', 'release'], ['switch', '--name', 'mini', '--candidate']]) {
        const result = await cli(root, [...args, '--apply'])
        assert.equal(result.code, 1, `${left} ${args.join(' ')}\n${explain(result)}`)
        assert.match(result.data.reason, /LOCKED|JOURNAL_PENDING/, args.join(' '))
      }
      remove(root, area)
    }
    assertUnchanged(before, snapshot(root, { except: ['.agent'] }), '断った操作が書いた')
  })
})

describe('V100-10(a) 人が確かめる箇所', { concurrency: 6 }, () => {
  const reviewOf = async (t, change) => {
    const root = await legacy(t)
    changeLegacy(root, () => change(root))
    const result = await importPlugin(root, 'mini')
    assertPassed(result)
    return result.data.review
  }

  test('V100-10(a) 文章とスクリプトのほかに残った、旧構成の置き場の綴りを知らせる', async t => {
    const review = await reviewOf(t, root => write(root, `${legacyRoot('mini')}/skills/mini/assets/data.json`, { run: 'references/scripts/lib/a.mjs' }))
    assert.ok(review.some(item => item.path === 'skills/mini/assets/data.json' && item.line === 2), JSON.stringify(review))
  })

  test('V100-13(a) 確かめる箇所に写した行の、秘密値らしい値を伏せる', async t => {
    const root = await legacy(t)
    const value = ['Zx9', 'kLm2', 'Qw8t', 'R4vY'].join('#') // 試験の検体。どこの鍵でもない
    changeLegacy(root, () => write(root, `${legacyRoot('mini')}/skills/mini/assets/data.json`, `{ "run": "references/scripts/lib/a.mjs", "password": "${value}" }\n`))
    for (const extra of [[], ['--verbose']]) {
      const result = await cli(root, ['import', '--name', 'mini', ...extra])
      assert.ok(result.data.review.some(item => item.path === 'skills/mini/assets/data.json'), '検体の確かめ')
      assert.ok(!(result.stdout + result.stderr).includes(value), extra.join(' '))
    }
  })

  test('V100-10(a) 切り替えると無くなる場所を指す homepage を知らせる', async t => {
    const review = await reviewOf(t, root => manifests(root, data => { data.homepage = 'https://github.com/example/market/tree/main/plugins/mini' }))
    assert.ok(review.some(item => item.reason.includes('homepage')), JSON.stringify(review))
  })

  test('V100-10(a) 配布しない評価へのリンクを知らせる', async t => {
    const review = await reviewOf(t, root => {
      write(root, `${legacyRoot('mini')}/skills/mini/evals/case-01.md`, '# 評価\n')
      editText(root, legacySkill, text => text.replace('- 無し。', '- [評価](evals/case-01.md)'))
    })
    assert.ok(review.some(item => item.path === 'skills/mini/SKILL.md' && item.reason.includes('evals/')), JSON.stringify(review))
  })

  test('V100-10(a) 変換の規則が前回から変わっていたら、手を入れたファイルに反映していないことを知らせる', async t => {
    const root = await imported(t)
    editText(root, skill, text => text.replace('1. 対象を確かめる。', '1. 手で直した手順。'))
    // 前回の変換の結果が、今の規則での結果と違う状態。古い道具で取り込んだ場合に当たる。
    editJson(root, recordFile, data => { data.files[skill] = sha256('古い規則での結果') })
    commit(root, '手を入れた')
    changeLegacy(root, () => write(root, `${legacyRoot('mini')}/references/fresh.md`, '# 旧構成で足した資料\n'))
    const result = await importPlugin(root, 'mini')
    assertPassed(result)
    assert.ok(result.data.review.some(item => item.path === skill && item.reason.includes('変換の規則')), JSON.stringify(result.data.review))
    assert.match(readText(root, skill), /手で直した手順/)
  })
})

describe('V100-10(a) 取り込み元と、前回の記録', { concurrency: 6 }, () => {
  test('V100-10(a) 取り込み元だけが進んでいたら、何も書かずに、先に枝へ取り込むことを示す', async t => {
    const root = await imported(t)
    git(root, 'checkout', '-q', 'main')
    editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。'))
    commit(root, 'main だけが進んだ')
    git(root, 'checkout', '-q', 'work')
    assert.match((await refused(root)).data.message, /この枝へ取り込んで/)
    // 枝の内容から取り込むなら、変わったものは無い。
    const same = await importPlugin(root, 'mini', '--from', 'HEAD')
    assertPassed(same)
    git(root, 'merge', '-q', '--no-edit', 'main')
    assertPassed(await importPlugin(root, 'mini'))
    assert.match(readText(root, skill), /旧構成で足した参照/)
  })

  test('V100-10(a) 台帳の末尾に空行があっても、取り込み直せる', async t => {
    const root = await imported(t)
    editText(root, ledgerFile('mini'), text => text + '\n\n')
    commit(root, '空行')
    changeLegacy(root, () => editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。')))
    assertPassed(await importPlugin(root, 'mini'))
    assert.equal(readJson(root, ledgerFile('mini')).events.at(-1).type, 'imported')
  })

  test('V100-10(a) 取り込みの記録だけが無くても、旧構成の変更を取り込み、手を入れた内容を残す', async t => {
    const root = await imported(t)
    editText(root, skill, text => text.replace('1. 対象を確かめる。', '1. 手で直した手順。'))
    remove(root, recordFile)
    commit(root, '手を入れて、記録を無くした')
    changeLegacy(root, () => {
      editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。'))
      editText(root, `${legacyRoot('mini')}/skills/mini/README.md`, text => `${text}\n旧構成で足した説明。\n`)
    })
    assertPassed(await importPlugin(root, 'mini'))
    const text = readText(root, skill)
    assert.ok(text.includes('手で直した手順') && text.includes('旧構成で足した参照'))
    assert.match(readText(root, `${core('mini')}/skills/mini/README.md`), /旧構成で足した説明/)
    assert.ok(has(root, recordFile), '記録を作り直す')
  })

  test('V100-10(a) 前回の取り込み元のコミットが無くなっていても、同じ内容を持つコミットから取り込み直す', async t => {
    const root = await imported(t)
    // まとめてマージした後などに、元のコミットが履歴から消えた状態。
    const gone = '1234567890123456789012345678901234567890'
    for (const file of [recordFile, ledgerFile('mini')]) editText(root, file, text => text.replaceAll(git(root, 'rev-parse', 'main'), gone))
    editText(root, skill, text => text.replace('1. 対象を確かめる。', '1. 手で直した手順。'))
    commit(root, '元のコミットが無い')
    changeLegacy(root, () => editText(root, legacySkill, text => text.replace('- 無し。', '- 旧構成で足した参照。')))
    assertPassed(await importPlugin(root, 'mini'))
    const text = readText(root, skill)
    assert.ok(text.includes('手で直した手順') && text.includes('旧構成で足した参照'))
    // 同じ内容も無ければ、推測せずに止まる。
    for (const [key, value] of Object.entries({ commit: gone, tree: gone })) editJson(root, recordFile, data => { data.source[key] = value })
    commit(root, '同じ内容も無い')
    assert.match((await refused(root)).data.message, new RegExp(gone))
  })

  test('V100-10(a) 公開の枝の無いリポジトリでは、今の枝から取り込み、そのことを示す', async t => {
    const root = await legacy(t)
    git(root, 'branch', '-D', 'main')
    const result = await importPlugin(root, 'mini')
    assertPassed(result)
    assert.equal(result.data.source.revision, 'HEAD')
    assert.ok(result.data.notes.some(note => note.includes('HEAD の')), result.data.notes.join('\n'))
  })
})

// --- 凍結した旧構成の要約値 ----------------------------------------------------------------------------------

// contracts.md の 2 章の決め方を、Git の一覧から計算し直す。生成器の計算は使わない。
function expectedDigest(root, revision, name) {
  const paths = execFileSync('git', ['-C', root, 'ls-tree', '-r', '-z', '--name-only', revision, '--', `plugins/${name}/`], { encoding: 'utf8', windowsHide: true }).split('\0').filter(Boolean)
  const rows = paths.map(path => [path.slice(`plugins/${name}/`.length), execFileSync('git', ['-C', root, 'cat-file', 'blob', `${revision}:${path}`], { windowsHide: true, maxBuffer: 1 << 28 })])
  rows.sort(([a], [b]) => Buffer.compare(Buffer.from(a), Buffer.from(b)))
  return { digest: sha256(rows.map(([path, data]) => `${sha256(data)} 100644 ${path}\n`).join('')), files: rows.length }
}

test('V100-10(a) 凍結した旧構成の要約値は、決めた計算の値で、名前だけの変更でも変わる', async t => {
  const root = await imported(t)
  const frozenOf = () => readJson(root, ledgerFile('mini')).events.findLast(event => event.type === 'imported').frozen
  assert.deepEqual(frozenOf(), expectedDigest(root, 'main', 'mini'))
  const before = frozenOf()
  changeLegacy(root, () => { write(root, `${legacyRoot('mini')}/NOTES.md`, '資料\n') })
  assertPassed(await importPlugin(root, 'mini'))
  commit(root, '取り込み直し')
  const added = frozenOf()
  assert.deepEqual(added, expectedDigest(root, 'main', 'mini'))
  // 中身は同じで、名前だけが違う。
  changeLegacy(root, () => { git(root, 'mv', `${legacyRoot('mini')}/NOTES.md`, `${legacyRoot('mini')}/OTHER.md`) })
  const checked = await cli(root, ['validate', '--name', 'mini'])
  assert.ok(checked.errors.some(item => item.code === 'FROZEN_CHANGED'), explain(checked))
  assertPassed(await importPlugin(root, 'mini'))
  assert.deepEqual(frozenOf(), expectedDigest(root, 'main', 'mini'))
  assert.equal(new Set([before.digest, added.digest, frozenOf().digest]).size, 3)
  assert.equal(frozenOf().files, added.files)
})

test('V100-10(a) 旧構成の一覧に無い名前を、targets.json に書き足していても、取り込み直しで失わない', async t => {
  const root = await imported(t)
  write(root, `${core('mini')}/skills/extra/SKILL.md`, '---\nname: extra\ndescription: 新構成で足した Skill。\n---\n\n# 足した\n\n本文。\n')
  write(root, `${core('mini')}/skills/extra/README.md`, '# extra\n')
  editJson(root, targetsFile('mini'), data => { data.skills.push('extra'); for (const entry of Object.values(data.targets)) entry.required.push('skill:extra') })
  commit(root, '足した')
  changeLegacy(root, () => write(root, `${legacyRoot('mini')}/skills/second/SKILL.md`, '---\nname: second\ndescription: 旧構成で足した Skill。\n---\n\n# 足した\n\n本文。\n'))
  assertPassed(await importPlugin(root, 'mini'))
  const { skills, targets } = readJson(root, targetsFile('mini'))
  assert.deepEqual([...skills].sort(), ['extra', 'mini', 'second'])
  for (const [target, entry] of Object.entries(targets)) for (const id of ['skill:extra', 'skill:second']) assert.ok(entry.required.includes(id), `${target} の ${id}`)
})
