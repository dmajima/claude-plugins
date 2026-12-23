# フックの許可形の照合の試験（hooks/guard.py の match_command・normalize_entry。08-impl-contracts の 3.1・3.2。AC-11・INV-03）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from entry import dispatch  # noqa: E402
from hooks import guard  # noqa: E402

ROOT = "C:/plug"
RELATIVE = "references/scripts/entry/bb.sh"
SAMPLES = {
    "R": "r20261123T010203Z-1a2b3c4d",
    "N": "0123456789abcdef0123456789abcdef",
    "H": "ab" * 32,
    "I": "args.txt",
    "P": "p0001",
    "E": "e1",
    "S": "approve",
    "M": "audit",
}


def load_table(name):
    with open(os.path.join(_TESTS, "tables", name), encoding="utf-8") as handle:
        return json.load(handle)


def fill(text):
    text = text.replace("@ENTRY@", ROOT + "/" + RELATIVE)
    for part in ("R", "N", "H"):
        text = text.replace("@%s@" % part, SAMPLES[part])
    return text


def all_forms(allow):
    return [allow.close_form, allow.canary_form] + list(allow.forms)


class FormTable(unittest.TestCase):
    def setUp(self):
        self.allow = guard.load_allowlist()

    def test_ac11_rows(self):
        table = load_table("ac11_hook_forms.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                spec = row["input"]
                root = spec.get("root", ROOT)
                matched = guard.match_command(fill(spec["command"]), root, self.allow, all_forms(self.allow))
                self.assertEqual(matched[0] if matched else None, row["expect"]["form"])

    def test_every_rest_form_is_classified(self):
        # 3.2 の表のすべての形: B04〜B31 は bb_forms、B02 は canary_form、B32 は close_form、B01・B03・B33・B34 は診断区間の中で一致しない
        # （B03 は診断区間が始まる前に 1 回だけ走る。LD-87 の (5)）
        window_ids = set(form_id for form_id, _pattern in self.allow.forms)
        for form_id, form in dispatch.REST_FORMS:
            with self.subTest(form=form):
                rest = " ".join(SAMPLES[token[1:-1]] if token.startswith("<") else token for token in form.split(" "))
                matched = guard.match_command('bash "%s/%s" %s' % (ROOT, RELATIVE, rest), ROOT, self.allow, all_forms(self.allow))
                if form_id in ("B01", "B03", "B33", "B34"):
                    self.assertIsNone(matched)
                else:
                    self.assertEqual(matched, (form_id, rest))
                    self.assertEqual(form_id in window_ids, form_id not in ("B02", "B32"))

    def test_non_string_command(self):
        for value in (None, 7, ["bash"], {"command": "x"}):
            with self.subTest(value=value):
                self.assertIsNone(guard.match_command(value, ROOT, self.allow, all_forms(self.allow)))

    def test_option_values(self):
        rest = "probe run --run %(R)s --plan-hash %(H)s --nonce %(N)s" % SAMPLES
        self.assertEqual(guard.option_values(rest), {"--run": SAMPLES["R"], "--plan-hash": SAMPLES["H"], "--nonce": SAMPLES["N"]})


class EntryTable(unittest.TestCase):
    def test_ac11_rows(self):
        table = load_table("ac11_hook_entry.json")
        for row in table["rows"]:
            with self.subTest(id=row["id"]):
                self.assertEqual(guard.normalize_entry(row["input"]["text"]), row["expect"]["norm"])

    def test_entry_matches_rules(self):
        entry = ROOT + "/" + RELATIVE
        self.assertTrue(guard.entry_matches(entry, ROOT, RELATIVE))
        self.assertTrue(guard.entry_matches(entry.upper().replace("C:/", "c:/"), ROOT, RELATIVE))
        self.assertTrue(guard.entry_matches("/c/plug/" + RELATIVE, "C:\\plug", RELATIVE))
        for bad in ("", "~/" + RELATIVE, ROOT + "/./" + RELATIVE, ROOT + "/x/../" + RELATIVE, entry + "$", entry + "\\", entry + "\n", ROOT + "/" + RELATIVE + "/"):
            with self.subTest(bad=bad):
                self.assertFalse(guard.entry_matches(bad, ROOT, RELATIVE))
        for root in (None, "", "plug", 7):
            with self.subTest(root=root):
                self.assertFalse(guard.entry_matches(entry, root, RELATIVE))
        # ドライブ文字が無い綴りは大文字小文字を区別する
        self.assertTrue(guard.entry_matches("/srv/plug/" + RELATIVE, "/srv/plug", RELATIVE))
        self.assertFalse(guard.entry_matches("/srv/Plug/" + RELATIVE, "/srv/plug", RELATIVE))

    def test_split_command_rules(self):
        entry = ROOT + "/" + RELATIVE
        self.assertEqual(guard.split_command('bash "%s" preflight run --run x' % entry), (entry, "preflight run --run x"))
        for bad in (
            'bash "%s" preflight run --run x"' % entry,
            'bash "%s"' % entry,
            'bash "%s" ' % entry,
            'bash "%s"\tpreflight' % entry,
            'bash "%s" preflight=x' % entry,
            'bash "%s" préflight' % entry,
            "bash \"C:/p$x/bb.sh\" preflight",
            "bash \"C:/p`x`/bb.sh\" preflight",
            "\u0062ash \"%s\" preflight\u007f" % entry,
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(guard.split_command(bad))


if __name__ == "__main__":
    unittest.main()
