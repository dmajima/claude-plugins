"""lint の試験（test_lint_*.py）の部品。一時フォルダに fixture の配布物（プラグインの根の形）を作る。

- Tree(files, copy): files は {相対パス: str か bytes}。copy は実物のプラグインから写す相対パスの一覧（正本の JSON など）
- 違反を含む値（隠し文字・秘密の形・公開のアドレス・会話の型の印）は、呼ぶ側の試験が実行時に組み立てて渡す
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import tempfile

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from checks import distribution  # noqa: E402

PLUGIN = distribution.plugin_root()
SCRIPTS = "references/scripts/"
PY_HEAD = ('import sys\n\nif hasattr(sys.stdout, "reconfigure"):\n    sys.stdout.reconfigure(encoding="utf-8")\n'
           'if hasattr(sys.stderr, "reconfigure"):\n    sys.stderr.reconfigure(encoding="utf-8")\n\n')


def py(body):
    """先頭の UTF-8 の再構成つきの Python のソース"""
    return PY_HEAD + body


def write(root, rel, content):
    path = os.path.join(root, *rel.split("/"))
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    data = content if isinstance(content, bytes) else content.encode("utf-8")
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def read_real(rel):
    with open(os.path.join(PLUGIN, *rel.split("/")), "rb") as handle:
        return handle.read()


class Tree(object):
    """with Tree({...}) as root: の形で使う一時の配布物"""

    def __init__(self, files=None, copy=()):
        self.files = dict(files or {})
        self.copy = tuple(copy)
        self.root = None

    def __enter__(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="bb-lint-"))
        for rel in self.copy:
            write(self.root, rel, read_real(rel))
        for rel, content in sorted(self.files.items()):
            write(self.root, rel, content)
        return self.root

    def __exit__(self, *_exc):
        shutil.rmtree(self.root, ignore_errors=True)
        return False


def rules(violations):
    """違反の規則の名前の一覧（辞書順・重なりあり）"""
    return sorted(item.rule for item in violations)


def paths(violations):
    return sorted(set(item.path for item in violations))


def render(violations):
    return distribution.render(violations)
