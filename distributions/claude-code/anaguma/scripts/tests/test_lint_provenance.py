"""出典台帳の双方向の lint の試験（AC-33・付録 B の 9.2・9.10 の ①・provenance.md の 4 章。checks/provenance.py の check_ledger）。

表の行: 小さな台帳と引き継いだファイルの fixture で、表示の形（H1 の直下の 2 行・JSON の attribution）・逆向きの行の有無・方式と
分類と出自・ライセンスの本文のハッシュ・上流の URL と旧 URL とコミット・参照先の実在・項目と候補の形を確かめる。台帳が無ければ失敗。
frontmatter で始まるファイル（エージェントなど）の表示 frontmatter_h1_two_lines（frontmatter の後の H1 の直下の 2 行。LD-90 の (1)）
は pv-018〜pv-025 の行: 正しい形・2 行の欠け・逆向き・frontmatter の無いファイル・h1_two_lines との取り違え・閉じない frontmatter・
台帳の文との逐語の不一致・H1 の前の本文。
実物: プラグインの出典台帳と配布物で違反 0 件。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import hashlib
import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import lint_support as ls  # noqa: E402
from checks import provenance  # noqa: E402

LICENSE = "references/licenses/up-MIT.txt"
LICENSE_TEXT = "MIT License\n\nCopyright (c) 2026 Example Author\n"
LICENSE_SHA = hashlib.sha256(LICENSE_TEXT.encode("utf-8")).hexdigest()
COMMIT = "a" * 40
MD = "references/a.md"
MD_TEXT = "# 題\n出典: Example Up aaaaaaa（Example Author。MIT）。\n改変: 再構成。SPDX: MIT。ライセンス本文は references/licenses/。\n本文\n"
JSON_FILE = "references/b.json"
LEDGER = {
    "upstreams": [{"id": "UP-X", "name": "Example Up", "url": "https://github.com/example/up", "former_urls": ["https://github.com/example/old"],
                   "commit": COMMIT, "commit_short": COMMIT[:7], "copyright": "Copyright (c) 2026 Example Author"}],
    "licenses": [{"path": LICENSE, "form": "verbatim", "sha256": LICENSE_SHA, "upstream_sha256": LICENSE_SHA, "upstream": "UP-X"}],
    "entries": [
        {"id": "PV-001", "file": MD, "method": 2, "class": ["A"], "spdx": "MIT", "upstreams": ["UP-X"],
         "copyright": ["Copyright (c) 2026 Example Author"], "license_texts": [LICENSE], "sources": [{"origin": "original", "path": "x.md"}],
         "display": {"kind": "h1_two_lines"}},
        {"id": "PV-002", "file": JSON_FILE, "method": 3, "class": ["A"], "spdx": "MIT", "upstreams": ["UP-X"],
         "copyright": ["Copyright (c) 2026 Example Author"], "license_texts": [LICENSE], "sources": [{"origin": "original", "path": "y.md"}],
         "display": {"kind": "json_attribution", "key": "attribution"}},
    ],
    "items": [{"id": "PI-001", "entry": "PV-001", "method": 1, "origin": "community", "files": [MD]}],
    "candidates": [{"id": "CD-01", "class": "A", "status": "planned", "target": "checks/", "owner": "W2"}],
    "classc_names": {"skills": ["recon"], "commands": ["hunt"]},
    "hash_lists": {"classc": {"path": "references/provenance/classc-ngrams.sha256"},
                   "ipa_teststrings": {"path": "references/provenance/ipa-teststrings.sha256"}},
}
JSON_TEXT = json.dumps({"attribution": {"source": "出典: Example Up aaaaaaa（Example Author。MIT）", "modification": "改変: 複製",
                                        "spdx": "MIT"}, "items": []}, ensure_ascii=False)
# frontmatter で始まるファイル（エージェントの形）。表示は frontmatter の後の H1 の直下の 2 行（LD-90 の (1)）
FM = "agents/x.md"
FM_HEAD = "---\nname: x\ndescription: 試験の検体\n---\n\n"
FM_TEXT = FM_HEAD + MD_TEXT
FM_ENTRY = {"id": "PV-003", "file": FM, "method": 2, "class": ["A"], "spdx": "MIT", "upstreams": ["UP-X"],
            "copyright": ["Copyright (c) 2026 Example Author"], "license_texts": [LICENSE], "sources": [{"origin": "original", "path": "x.md"}],
            "display": {"kind": provenance.FRONTMATTER_KIND}}


def tree(change=None, files=None):
    ledger = copy.deepcopy(LEDGER)
    base = {MD: MD_TEXT, JSON_FILE: JSON_TEXT, LICENSE: LICENSE_TEXT,
            "references/provenance/classc-ngrams.sha256": "# x\n", "references/provenance/ipa-teststrings.sha256": "# x\n"}
    if change is not None:
        change(ledger, base)
    base.update(files or {})
    base[provenance.LEDGER] = json.dumps(ledger, ensure_ascii=False)
    return base


def entry(index, key, value):
    return lambda ledger, base: ledger["entries"][index].__setitem__(key, value)


def with_fm(text=FM_TEXT, **display):
    """frontmatter の種類の行（PV-003）と、そのファイル（text）を足す。display は表示の欄の追加（source_line など）"""
    def change(ledger, base):
        row = copy.deepcopy(FM_ENTRY)
        row["display"].update(display)
        ledger["entries"].append(row)
        base[FM] = text
    return change


ROWS = (
    ("pv-001", tree(), []),
    ("pv-002", tree(lambda ledger, base: base.__setitem__(MD, MD_TEXT.replace(" aaaaaaa", ""))), ["provenance.ledger"]),
    ("pv-003", tree(files={"references/c.md": MD_TEXT}), ["provenance.ledger"]),
    ("pv-004", tree(entry(0, "display", {"kind": "none"})), ["provenance.ledger"]),
    ("pv-005", tree(entry(1, "class", ["B", "C"])), ["provenance.ledger"]),
    ("pv-006", tree(entry(0, "sources", [{"origin": "community", "path": "z.md"}])), ["provenance.ledger"]),
    ("pv-007", tree(lambda ledger, base: base.__setitem__(LICENSE, LICENSE_TEXT + "x")), ["provenance.ledger"]),
    ("pv-008", tree(lambda ledger, base: ledger["upstreams"][0].__setitem__("former_urls", ["https://github.com/example/up"])), ["provenance.ledger"]),
    ("pv-009", tree(lambda ledger, base: ledger["upstreams"][0].__setitem__("commit_short", "bbbbbbb")),
     ["provenance.ledger", "provenance.ledger", "provenance.ledger"]),
    ("pv-010", tree(lambda ledger, base: base.__setitem__(JSON_FILE, JSON_TEXT.replace('"spdx": "MIT"', '"spdx": "MIT AND CC-BY-4.0"'))),
     ["provenance.ledger"]),
    ("pv-011", tree(entry(0, "file", "references/missing.md"), files={}), ["provenance.ledger", "provenance.ledger"]),
    ("pv-012", tree(lambda ledger, base: ledger["items"][0].__setitem__("entry", "PV-099")), ["provenance.ledger"]),
    ("pv-013", tree(lambda ledger, base: ledger["candidates"][0].__setitem__("status", "maybe")), ["provenance.ledger"]),
    ("pv-014", {MD: MD_TEXT}, ["provenance.ledger"]),
    ("pv-015", tree(entry(0, "sources", [{"origin": "community", "path": "z.md", "method": 1}])), []),
    ("pv-016", tree(lambda ledger, base: ledger["items"][0].__setitem__("method", 2)), ["provenance.ledger"]),
    ("pv-017", tree(entry(0, "display", {"kind": "h1_two_lines", "source_line": "出典: 別の文"})), ["provenance.ledger"]),
    # frontmatter で始まるファイルの表示（LD-90 の (1)）
    ("pv-018", tree(with_fm()), []),
    ("pv-019", tree(with_fm(FM_HEAD + "# 題\n本文\n")), ["provenance.ledger", "provenance.ledger"]),
    ("pv-020", tree(files={FM: FM_TEXT}), ["provenance.ledger"]),
    ("pv-021", tree(with_fm(MD_TEXT)), ["provenance.ledger"]),
    ("pv-022", tree(lambda ledger, base: base.__setitem__(MD, FM_TEXT)), ["provenance.ledger"]),
    ("pv-023", tree(with_fm("---\nname: x\n" + MD_TEXT)), ["provenance.ledger"]),
    ("pv-024", tree(with_fm(source_line="出典: 別の文")), ["provenance.ledger"]),
    ("pv-025", tree(with_fm(FM_HEAD + "前文\n" + MD_TEXT)), ["provenance.ledger"]),
)


class LedgerBothWays(unittest.TestCase):
    def test_ac33_fixture_rows(self):
        for row_id, files, expect in ROWS:
            with self.subTest(id=row_id):
                with ls.Tree(files) as root:
                    self.assertEqual(ls.rules(provenance.check_ledger(root)), sorted(expect))

    def test_ac33_distribution(self):
        self.assertEqual(ls.render(provenance.check_ledger()), "")


if __name__ == "__main__":
    unittest.main()
