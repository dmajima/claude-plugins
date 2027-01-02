// セッションの開始時に、いま有効なスキルの索引を作り直す。初回は、推薦に使う Python の環境も用意する。
// 埋め込みを有効にしている利用者では、依存とモデルの取得も、ここで行う（routing/venv_lifecycle.py と embedding_client.py）。
// 入口（run.mjs）から呼ぶ。何も知らせない。失敗しても、セッションの開始を止めない。
import { isDisabled } from '../lib/places.mjs'
import { embeddingOutdated, openRouter, pluginRoot, preparedPython, refused, runPython, runtimePython } from '../lib/python.mjs'
import { answer, attempt, stopped } from './result.mjs'

const feature = 'build-index'

// 入力は { cwd, until }。given は、ホストの環境変数から取った保存先の指定（lib/places.mjs の findPlaces）。
export const run = ({ cwd, until }, given) => attempt(feature, () => {
  const router = openRouter(given, [cwd, given.project], until)
  // 止めている間は、環境も作らない。
  if (isDisabled(router)) return stopped(feature, 'DISABLED')
  if (!router.base || !router.venvBase) return stopped(feature, 'PLACE_UNKNOWN')
  const python = runtimePython(router, { create: true }) // 作れないときは、理由（PYTHON_MISSING など）を投げる
  if (!python) return stopped(feature, 'RUNTIME_FAILED')

  const lifecycle = (args, options) => runPython(router, python, 'routing/venv_lifecycle.py', args, options)
  const own = ['--plugin-root', pluginRoot]
  const build = ({ stdout }) => runPython(router, preparedPython(router, stdout ?? '', python), 'routing/build_index.py')
  // 使わなくなった環境の撤去、要るときの構築、使う Python の決定を、1 回の起動で済ませる。順序は Python の側が決める。
  let built = build(lifecycle(['prepare', ...own, ...(embeddingOutdated(router) ? ['--outdated'] : [])]))
  if (built.status === refused) return stopped(feature, 'PLACE_REFUSED')
  // 部品が欠けた環境だと分かったときだけ、作り直して 1 度だけやり直す。
  if (built.status !== 0 && lifecycle(['is-env-error', '--stderr-file', '-'], { input: built.stderr ?? '' }).status === 0) {
    lifecycle(['rebuild', ...own])
    built = build(lifecycle(['python-bin', ...own, '--no-construct']))
  }
  return built.status === 0 ? answer(feature, 'ok') : stopped(feature, 'INDEX_FAILED')
})
