# python の入口（08-impl-contracts の 2.1）。起動は bb.sh だけが行う:
#   "<記録した python>" -I -B "<scripts>/entry/cli.py" <サブコマンド> ...
# 先頭で UTF-8 を再構成し、読み込み先を references/scripts の実体パスに固定し、危険な環境変数を消してから表に渡す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
# 実行時にプラグインのフォルダへ __pycache__ を書かない（書き込みは状態の保存先だけ）
sys.dont_write_bytecode = True

import os

_ENTRY_DIR = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_ENTRY_DIR)


def _drop(item):
    # cwd とスクリプトの置き場所を読み込み先に入れない（-I なら最初から入らない）
    if item in ("", "."):
        return True
    try:
        real = os.path.normcase(os.path.realpath(item))
    except (OSError, ValueError):
        return False
    return real in (os.path.normcase(_ENTRY_DIR), os.path.normcase(os.path.realpath(os.getcwd())))


sys.path[:] = [item for item in sys.path if not _drop(item)]
sys.path[:0] = [_SCRIPTS]

from core import envpolicy  # noqa: E402

envpolicy.scrub()

from entry import dispatch  # noqa: E402


def main(argv=None):
    return dispatch.main(sys.argv[1:] if argv is None else list(argv))


if __name__ == "__main__":
    sys.exit(main())
