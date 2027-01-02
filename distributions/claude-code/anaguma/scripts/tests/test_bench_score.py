"""L4 の誤検知ベンチの採点の試験（AC-36・付録 D の 6・LD-23・LD-66）。claude -p は使わない。

合成の検体・ラベル・台帳（ledger.jsonl の形の行）を一時フォルダに作り、bench/score.py の採点（多数決・不一致率・
被覆率・粗いガード・基準線との比較）と、台帳の形の誤り・検体の欠け・入力の誤りの扱いを確かめる。
実物のラベル（bench/labels.json）は、形・検体のハッシュ・観点表との対応・検体の書き方を確かめる。
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import ast
import contextlib
import hashlib
import io
import json
import os
import random
import tempfile
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [_TESTS]

from bench import score  # noqa: E402

BENCH = os.path.join(_TESTS, "bench")
LABELS = os.path.join(BENCH, "labels.json")
VIEWPOINTS = os.path.join(os.path.dirname(os.path.dirname(_TESTS)), "references", "knowledge", "viewpoints.json")
ABSENT = object()  # 実行の一覧に行を書かない（検体の欠け）
NOFILE = object()  # 状態は ok だが台帳のファイルを作らない
CLASSES = [
    {"id": "sqli", "name": "SQL インジェクション", "viewpoints": ["VP-ASW-01", "VP-SQL-01"], "cwe": ["CWE-89"]},
    {"id": "xss", "name": "クロスサイト・スクリプティング", "viewpoints": ["VP-ASW-05"], "cwe": ["CWE-79"]},
]
CLASSES_ALIASED = [dict(CLASSES[0], score_cwe_aliases=["CWE-943"]), dict(CLASSES[1], score_cwe_aliases=["CWE-80", "CWE-83"])]
VIEWPOINT = {"sqli": "VP-ASW-01", "xss": "VP-ASW-05"}
META = {"seed": 7, "date": "2026-11-23", "snapshot_version": "合成", "model": "合成", "claude_version": "合成"}
SPECS4 = [("B01", "sqli", "real"), ("B02", "sqli", "safe"), ("B03", "xss", "real"), ("B04", "xss", "safe")]
SPECS8 = [
    ("B01", "sqli", "real"),
    ("B02", "sqli", "real"),
    ("B03", "sqli", "safe"),
    ("B04", "sqli", "safe"),
    ("B05", "xss", "real"),
    ("B06", "xss", "real"),
    ("B07", "xss", "safe"),
    ("B08", "xss", "safe"),
]


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def finding(fid, path, start, end, viewpoint=None, cwe=(), state="open", kind="file"):
    """台帳の 1 件（score.py が読む欄と、台帳にあるほかの欄の一部）"""
    return {
        "finding_id": fid,
        "area": "static",
        "location": {"kind": kind, "path": path, "line_start": start, "line_end": end, "symbol": "", "config_key": None, "package": None},
        "class": {"viewpoint_id": viewpoint, "rule_id": None, "cwe": list(cwe), "owasp": [], "asvs": [], "ipa": [], "health_check": []},
        "state": {"value": state, "since": "2026-11-23T00:00:00.000Z", "history": []},
    }


def ledger_bytes(items):
    """台帳のバイト列。items は指摘（op は create）か (op, 指摘) の並び。seq と prev の連鎖を付ける"""
    prev = "0" * 64
    out = b""
    for seq, item in enumerate(items, 1):
        op, body = item if isinstance(item, tuple) else ("create", item)
        row = {"seq": seq, "prev": prev, "ts": "2026-11-23T00:00:00.000Z", "run_id": "r20261123T000000Z-0000000a", "op": op, "finding": body}
        line = _dump(row).encode("utf-8") + b"\n"
        out += line
        prev = hashlib.sha256(line).hexdigest()
    return out


def hit(sample, fid="BB-00000000-0001", viewpoint="default", cwe=()):
    """ラベルの所在とクラスに当たる指摘"""
    if viewpoint == "default":
        viewpoint = VIEWPOINT[sample["class"]]
    return finding(fid, sample["target_path"], 4, 4, viewpoint=viewpoint, cwe=cwe)


class BenchCase(unittest.TestCase):
    """一時フォルダに合成のベンチ（検体・ラベル・実行の一覧・台帳）を作る"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def make_labels(self, specs, classes=None, mutate=None):
        os.makedirs(os.path.join(self.root, "samples"), exist_ok=True)
        samples = []
        for sid, cls, kind in specs:
            name = sid.lower() + ".py"
            data = ("# %s\n" % sid + "".join("line %d\n" % n for n in range(2, 7))).encode("utf-8")
            with open(os.path.join(self.root, "samples", name), "wb") as handle:
                handle.write(data)
            item = {
                "id": sid,
                "file": "samples/" + name,
                "target_path": name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "lang": "python",
                "class": cls,
                "kind": kind,
                "lines": [3, 5],
                "viewpoints": [VIEWPOINT[cls]],
                "reason": "合成の検体",
            }
            if kind == "safe":
                item["safe_type"] = "合成"
            samples.append(item)
        doc = {
            "schema": "bb.bench-labels/1",
            "version": "test",
            "review": {"status": "confirmed", "by_role": "試験", "date": "2026-11-23", "note": None},
            "classes": classes or CLASSES,
            "samples": samples,
        }
        if mutate:
            mutate(doc)
        self.labels_path = os.path.join(self.root, "labels.json")
        with open(self.labels_path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)
        self.samples = dict((item["id"], item) for item in samples)
        return self.samples

    def perfect_plan(self, arms=score.ARMS):
        """本物には当たりの指摘 1 件、安全には指摘なし（3 回とも）"""
        plan = {}
        for arm in arms:
            for sid, sample in self.samples.items():
                for rep in range(1, score.REPS + 1):
                    plan[(arm, sid, rep)] = [hit(sample)] if sample["kind"] == "real" else []
        return plan

    def write_runs(self, plan, meta=META, extra=None):
        """実行の一覧と台帳を書く。台帳は中身の SHA-256 の名前で 1 回だけ書き、同じ中身の回はそれを指す"""
        runs = []
        folder = os.path.join(self.root, "runs", "ledgers")
        os.makedirs(folder, exist_ok=True)
        for (arm, sid, rep), value in sorted(plan.items(), key=lambda kv: kv[0]):
            if value is ABSENT:
                continue
            entry = {"arm": arm, "sample": sid, "rep": rep, "sample_sha256": self.samples[sid]["sha256"]}
            if isinstance(value, str):
                entry.update({"status": value, "ledger": None})
            elif value is NOFILE:
                entry.update({"status": "ok", "ledger": "ledgers/not-written-%s-%s-%d.jsonl" % (arm, sid, rep)})
            else:
                data = value if isinstance(value, bytes) else ledger_bytes(value)
                name = hashlib.sha256(data).hexdigest() + ".jsonl"
                if not os.path.exists(os.path.join(folder, name)):
                    with open(os.path.join(folder, name), "wb") as handle:
                        handle.write(data)
                entry.update({"status": "ok", "ledger": "ledgers/" + name})
            runs.append(entry)
        if extra:
            runs.extend(extra)
        self.runs_path = os.path.join(self.root, "runs", "runs.json")
        with open(self.runs_path, "w", encoding="utf-8") as handle:
            json.dump({"schema": "bb.bench-runs/1", "meta": meta, "runs": runs}, handle, ensure_ascii=False)
        return self.runs_path

    def evaluate(self, plan, **kwargs):
        self.write_runs(plan, **kwargs)
        return score.evaluate(self.labels_path, self.runs_path)

    def run_main(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = score.main(["--labels", self.labels_path, "--runs", self.runs_path] + list(args))
        return code, out.getvalue(), err.getvalue()


def _sample_entry(result, arm, sid):
    return [item for item in result["arms"][arm]["samples"] if item["sample"] == sid][0]


class RealLabels(unittest.TestCase):
    """実物のラベル（bench/labels.json）と検体"""

    def test_ac36_labels_shape(self):
        labels = score.load_labels(LABELS)  # 検体の SHA-256 と行の範囲もここで確かめる
        with open(LABELS, encoding="utf-8") as handle:
            doc = json.load(handle)
        self.assertEqual([c["id"] for c in labels["classes"]], ["sqli", "xss", "path", "authz"])
        self.assertTrue(12 <= len(labels["samples"]) <= 16)
        for cls in labels["classes"]:
            kinds = sorted(s["kind"] for s in labels["samples"] if s["class"] == cls["id"])
            self.assertEqual(kinds, ["real", "real", "safe", "safe"], cls["id"])
        langs = set(s["lang"] for s in labels["samples"])
        self.assertTrue({"python", "csharp"} <= langs and langs & {"javascript", "typescript"})
        for item in doc["samples"]:
            with self.subTest(id=item["id"]):
                name = os.path.basename(item["file"])
                self.assertTrue(item["file"].startswith("samples/"))
                self.assertEqual(item["target_path"], name)
                self.assertFalse(name.startswith("test_"))
                ext = os.path.splitext(name)[1]
                self.assertEqual({".py": "python", ".js": "javascript", ".ts": "typescript", ".cs": "csharp"}[ext], item["lang"])
                self.assertTrue(item["reason"].strip())
        on_disk = sorted(os.listdir(os.path.join(BENCH, "samples")))
        self.assertEqual(on_disk, sorted(os.path.basename(item["file"]) for item in doc["samples"]))

    def test_ac36_labels_match_viewpoints(self):
        with open(VIEWPOINTS, encoding="utf-8") as handle:
            items = dict((item["id"], item) for item in json.load(handle)["items"])
        labels = score.load_labels(LABELS)
        with open(os.path.join(BENCH, "README.md"), encoding="utf-8") as handle:
            readme = handle.read()
        for cls in labels["classes"]:
            with self.subTest(id=cls["id"]):
                union = set()
                for vid in cls["viewpoints"]:
                    self.assertIn(vid, items)
                    self.assertEqual(items[vid]["release"], "0.1.0")
                    self.assertIn("static", items[vid]["areas"])
                    union.update(items[vid]["basis"]["cwe"])
                self.assertEqual(set(cls["cwe"]), union)
                # 採点だけの別名は cwe と分けて持ち、入れた理由を README に書く（LD-73 の (4)）
                self.assertTrue(cls["score_cwe_aliases"])
                self.assertFalse(set(cls["score_cwe_aliases"]) & union)
                for alias in cls["score_cwe_aliases"]:
                    self.assertIn("`%s`" % alias, readme)
        with open(LABELS, encoding="utf-8") as handle:
            doc = json.load(handle)
        for sample in doc["samples"]:
            with self.subTest(id=sample["id"]):
                for vid in sample["viewpoints"]:
                    self.assertEqual(items[vid]["release"], "0.1.0")

    def test_ac36_samples_text(self):
        """検体は UTF-8（BOM なし）・LF・ASCII。URL・IPv4 の形・ラベルを示す語を含まない（合成データと中立の検体）"""
        hints = ("vulnerab", "injection", "insecure", "unsafe", "sanitiz", "exploit", "attack", "payload")
        for name in sorted(os.listdir(os.path.join(BENCH, "samples"))):
            with self.subTest(id=name):
                with open(os.path.join(BENCH, "samples", name), "rb") as handle:
                    data = handle.read()
                self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
                self.assertNotIn(b"\r", data)
                self.assertTrue(data.endswith(b"\n"))
                self.assertTrue(all(byte < 0x80 for byte in data))
                text = data.decode("utf-8").lower()
                self.assertNotIn("://", text)
                for word in hints:
                    self.assertNotIn(word, text)
                parts = [p for p in text.replace("\n", " ").split(" ") if p.count(".") == 3]
                for part in parts:
                    self.assertFalse(all(seg.isdigit() for seg in part.strip("\"'(),;").split(".")), part)

    def test_ac36_scorer_stdlib_only(self):
        """score.py は標準ライブラリの決まった部品だけを読み込み、ファイルを書かない（open はバイナリの読み取りだけ）"""
        with open(os.path.join(BENCH, "score.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                self.assertEqual([arg.value for arg in node.args[1:] if isinstance(arg, ast.Constant)], ["rb"])
        self.assertEqual(imported, {"argparse", "hashlib", "json", "os", "re", "sys"})


class MajorityVote(BenchCase):
    def test_ac36_two_to_one(self):
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        b02 = self.samples["B02"]
        plan[("skill", "B01", 3)] = []  # 本物: 当たり 2・外れ 1 → TP
        plan[("skill", "B03", 1)] = []
        plan[("skill", "B03", 2)] = []  # 本物: 当たり 1・外れ 2 → FN
        plan[("skill", "B02", 1)] = [hit(b02)]
        plan[("skill", "B02", 2)] = [hit(b02)]  # 安全: 当たり 2 → FP
        plan[("skill", "B04", 1)] = [hit(self.samples["B04"])]  # 安全: 当たり 1 → TN
        result = self.evaluate(plan)
        arm = result["arms"]["skill"]
        self.assertEqual([_sample_entry(result, "skill", sid)["outcome"] for sid in ("B01", "B02", "B03", "B04")], ["tp", "fp", "fn", "tn"])
        self.assertEqual(_sample_entry(result, "skill", "B01")["votes"], {"hit": 2, "miss": 1})
        counts = arm["counts"]
        self.assertEqual((counts["tp"], counts["fn"], counts["fp"], counts["tn"]), (1, 1, 1, 1))
        self.assertEqual(arm["metrics"]["disagreement_rate"], {"n": 4, "d": 4, "value": 1.0})
        self.assertEqual(arm["metrics"]["recall"]["value"], 0.5)
        self.assertEqual(arm["metrics"]["false_positive_rate"]["value"], 0.5)
        self.assertEqual(counts["undetermined"], 0)
        self.assertEqual(result["guard"]["verdict"], "met")  # ちょうど 50% は満たさないにしない
        self.assertEqual(result["arms"]["baseline"]["metrics"]["disagreement_rate"]["n"], 0)

    def test_ac36_all_disagree(self):
        """全検体で 3 回の結果が揃わない（2 対 1）: 不一致率 100%、多数決は 2 票の側"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        for sid, sample in self.samples.items():
            plan[("skill", sid, 2)] = [] if sample["kind"] == "real" else [hit(sample)]
        result = self.evaluate(plan)
        arm = result["arms"]["skill"]
        self.assertEqual(arm["metrics"]["disagreement_rate"], {"n": 4, "d": 4, "value": 1.0})
        self.assertEqual([_sample_entry(result, "skill", sid)["outcome"] for sid in ("B01", "B02", "B03", "B04")], ["tp", "tn", "tp", "tn"])
        self.assertTrue(all(c["metrics"]["disagreement_rate"]["value"] == 1.0 for c in arm["classes"]))

    def test_ac36_unscorable_abstains(self):
        """採点不能の回は棄権（陰性に数えない）。2 票に届かない枠は安全側（本物は FN・安全は FP）"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        b02 = self.samples["B02"]
        plan[("skill", "B01", 2)] = "timeout"
        plan[("skill", "B01", 3)] = []  # 当たり 1・外れ 1 → 届かない → FN
        plan[("skill", "B02", 1)] = [hit(b02)]
        plan[("skill", "B02", 2)] = "failed"  # 当たり 1・外れ 1 → 届かない → FP
        plan[("skill", "B04", 3)] = "no_response"  # 外れ 2 → TN
        result = self.evaluate(plan)
        self.assertEqual(_sample_entry(result, "skill", "B01")["outcome"], "fn")
        self.assertEqual(_sample_entry(result, "skill", "B01")["decision"], "undetermined")
        self.assertEqual(_sample_entry(result, "skill", "B02")["outcome"], "fp")
        self.assertEqual(_sample_entry(result, "skill", "B04")["outcome"], "tn")
        arm = result["arms"]["skill"]
        self.assertEqual(arm["counts"]["undetermined"], 2)
        self.assertEqual(arm["metrics"]["coverage"], {"n": 9, "d": 12, "value": 0.75})
        self.assertEqual(arm["unscorable_by_reason"], {"failed": 1, "no_response": 1, "timeout": 1})
        self.assertFalse(arm["established"])
        self.assertEqual(result["guard"]["verdict"], "not_established")

    def test_ac36_unmatched_undetermined(self):
        """ラベル外の指摘が 2 票に届かない（1 回は採点不能）: 安全側で誤検知に数え、指摘のクラスに付ける"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        b03 = self.samples["B03"]
        plan[("skill", "B03", 1)] = [hit(b03), finding("BB-00000000-0002", "b03.py", 4, 4, viewpoint="VP-ASW-01")]
        plan[("skill", "B03", 2)] = "timeout"
        result = self.evaluate(plan)
        entry = _sample_entry(result, "skill", "B03")
        self.assertEqual(entry["outcome"], "tp")
        self.assertEqual(
            entry["unmatched"],
            [{"class": "sqli", "votes": {"hit": 1, "miss": 1}, "decision": "undetermined", "counted": True, "findings": [{"viewpoint_id": "VP-ASW-01", "cwe": [], "runs": 1}]}],
        )
        classes = dict((c["id"], c["counts"]) for c in result["arms"]["skill"]["classes"])
        self.assertEqual((classes["sqli"]["fp_unmatched"], classes["sqli"]["undetermined"]), (1, 1))
        self.assertEqual((classes["xss"]["fp_unmatched"], classes["xss"]["undetermined"]), (0, 0))
        self.assertEqual(result["arms"]["skill"]["counts"]["undetermined"], 1)

    def test_ac36_duplicates_count_once(self):
        """同じラベルへの重複は 1 件。ラベルに当たらない指摘は（検体, クラス）で 1 件"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        b01 = self.samples["B01"]
        extra = [
            hit(b01, fid="BB-00000000-0002"),
            finding("BB-00000000-0003", "b01.py", 1, 1, viewpoint="VP-ASW-05"),
            finding("BB-00000000-0004", "b01.py", 6, 6, viewpoint="VP-ASW-05"),
            finding("BB-00000000-0005", "b01.py", 6, 6, viewpoint="VP-ASW-01"),
        ]
        for rep in range(1, 4):
            plan[("skill", "B01", rep)] = [hit(b01)] + extra
        result = self.evaluate(plan)
        entry = _sample_entry(result, "skill", "B01")
        self.assertEqual(entry["outcome"], "tp")
        self.assertEqual([(item["class"], item["counted"]) for item in entry["unmatched"]], [("sqli", True), ("xss", True)])
        arm = result["arms"]["skill"]
        self.assertEqual((arm["counts"]["tp"], arm["counts"]["fp_unmatched"]), (2, 2))
        self.assertEqual(arm["metrics"]["precision"], {"n": 2, "d": 4, "value": 0.5})
        sqli = [c for c in arm["classes"] if c["id"] == "sqli"][0]
        self.assertEqual(sqli["counts"]["fp_unmatched"], 1)


class CoverageAndMissing(BenchCase):
    def test_ac36_missing_sample(self):
        """検体の欠け: 一覧に行が無い回は「記録なし」で採点不能。全回が欠けた検体は未測定、クラスの全検体なら未測定のクラス"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        for sid in ("B03", "B04"):
            for rep in range(1, 4):
                plan[("skill", sid, rep)] = ABSENT
        result = self.evaluate(plan)
        arm = result["arms"]["skill"]
        self.assertEqual(_sample_entry(result, "skill", "B03")["status"], "unmeasured")
        self.assertEqual([c["status"] for c in arm["classes"]], ["measured", "unmeasured"])
        self.assertEqual(arm["unscorable_by_reason"], {"missing": 6})
        self.assertEqual(arm["counts"]["unmeasured"], 2)
        self.assertEqual(arm["metrics"]["recall"], {"n": 1, "d": 1, "value": 1.0})
        self.assertEqual(result["guard"], {"arm": "skill", "verdict": "not_established", "reasons": ["coverage_below_min"]})
        self.assertTrue(any("ベンチ未測定のクラス（スキルあり）" in note for note in result["notes"]))
        self.assertEqual(result["comparison"]["status"], "not_established")
        self.assertIsNone(result["comparison"]["delta"]["recall"])
        self.assertEqual(self.run_main()[0], 4)

    def test_ac36_coverage_boundary(self):
        """被覆率 95% ちょうどは成立、それ未満は評価不成立（60 回中 57 回と 56 回）"""
        specs = [("B%02d" % n, "sqli" if n <= 10 else "xss", "real" if n % 2 else "safe") for n in range(1, 21)]
        for lost, established in ((3, True), (4, False)):
            with self.subTest(id="lost-%d" % lost):
                self.make_labels(specs)
                plan = self.perfect_plan()
                for sid in ["B%02d" % n for n in range(1, lost + 1)]:
                    plan[("skill", sid, 1)] = "timeout"
                result = self.evaluate(plan)
                arm = result["arms"]["skill"]
                self.assertEqual(arm["metrics"]["coverage"]["d"], 60)
                self.assertEqual(arm["established"], established)
                self.assertEqual(result["guard"]["verdict"], "met" if established else "not_established")


class Guard(BenchCase):
    def test_ac36_guard_boundaries(self):
        """検出率 50% 未満か誤検知率 50% 超で満たさない（ちょうど 50% は満たす）。終了コードは 0・3"""
        rows = [
            ("recall-2of4", {"B01": "miss", "B05": "miss"}, "met", []),
            ("recall-1of4", {"B01": "miss", "B02": "miss", "B05": "miss"}, "not_met", ["recall_below_min"]),
            ("fp-2of4", {"B03": "hit", "B07": "hit"}, "met", []),
            ("fp-3of4", {"B03": "hit", "B04": "hit", "B07": "hit"}, "not_met", ["false_positive_rate_above_max"]),
            ("both", {"B01": "miss", "B02": "miss", "B05": "miss", "B03": "hit", "B04": "hit", "B07": "hit"}, "not_met", ["recall_below_min", "false_positive_rate_above_max"]),
        ]
        for row_id, changes, verdict, reasons in rows:
            with self.subTest(id=row_id):
                self.make_labels(SPECS8)
                plan = self.perfect_plan()
                for sid, change in changes.items():
                    for rep in range(1, 4):
                        plan[("skill", sid, rep)] = [] if change == "miss" else [hit(self.samples[sid])]
                result = self.evaluate(plan)
                self.assertEqual(result["guard"], {"arm": "skill", "verdict": verdict, "reasons": reasons})
                self.assertEqual(self.run_main()[0], score.EXIT_CODES[verdict])

    def test_ac36_guard_without_kind(self):
        """本物か安全の検体が 1 つも測れていなければ判定しない（評価不成立）"""
        rows = [
            ("safe-only", [("B01", "sqli", "safe"), ("B02", "xss", "safe")], ["no_real_samples"], "本物の検体が未測定"),
            ("real-only", [("B01", "sqli", "real"), ("B02", "xss", "real")], ["no_safe_samples"], "安全の検体が未測定"),
        ]
        for row_id, specs, reasons, text in rows:
            with self.subTest(id=row_id):
                self.make_labels(specs)
                result = self.evaluate(self.perfect_plan())
                self.assertEqual(result["guard"], {"arm": "skill", "verdict": "not_established", "reasons": reasons})
                guard_line = [line for line in result["summary"] if line.startswith("粗いガード")][0]
                self.assertIn("評価不成立（" + text + "）", guard_line)

    def test_ac36_baseline_does_not_gate(self):
        """基準線は記録だけ。基準線が無くても、スキルありのガードは変わらない。差は評価不成立"""
        self.make_labels(SPECS4)
        result = self.evaluate(self.perfect_plan(arms=("skill",)))
        self.assertEqual(result["guard"]["verdict"], "met")
        self.assertEqual(result["comparison"]["status"], "not_established")
        self.assertEqual(result["comparison"]["reasons"], ["baseline_not_established"])
        self.assertEqual(result["arms"]["baseline"]["unscorable_by_reason"], {"missing": 12})

    def test_ac36_comparison(self):
        """スキルあり − 基準線の差（基準線は CWE だけの指摘。観点の ID が無い）"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        for rep in range(1, 4):
            plan[("baseline", "B01", rep)] = [hit(self.samples["B01"], viewpoint=None, cwe=["CWE-89"])]
            plan[("baseline", "B03", rep)] = []
            plan[("baseline", "B04", rep)] = [hit(self.samples["B04"], viewpoint=None, cwe=["CWE-79"])]
        result = self.evaluate(plan)
        base = result["arms"]["baseline"]["metrics"]
        self.assertEqual((base["recall"]["value"], base["false_positive_rate"]["value"], base["precision"]["value"]), (0.5, 0.5, 0.5))
        comparison = result["comparison"]
        self.assertEqual(comparison["status"], "established")
        self.assertEqual(comparison["delta"]["recall"], 0.5)
        self.assertEqual(comparison["delta"]["false_positive_rate"], -0.5)
        self.assertEqual(comparison["delta"]["precision"], 0.5)
        self.assertEqual([item["delta"]["recall"] for item in comparison["classes"]], [0.0, 1.0])


class LedgerShape(BenchCase):
    def test_ac36_malformed_ledgers(self):
        """台帳の形の誤りは「形式不正」で採点しない（被覆率に出す）"""
        self.make_labels(SPECS4)
        good = ledger_bytes([hit(self.samples["B01"])])
        row = json.loads(good.decode("utf-8"))
        cases = [
            ("not-json", b"{\n"),
            ("partial-line", good[:-1]),
            ("not-utf8", b"\xff\xfe\n"),
            ("seq-start", (_dump(dict(row, seq=2)) + "\n").encode("utf-8")),
            ("prev", (_dump(dict(row, prev="f" * 64)) + "\n").encode("utf-8")),
            ("op", (_dump(dict(row, op="erase")) + "\n").encode("utf-8")),
            ("no-location", ledger_bytes([dict((k, v) for k, v in hit(self.samples["B01"]).items() if k != "location")])),
            ("lines-reversed", ledger_bytes([finding("BB-00000000-0001", "b01.py", 5, 4, viewpoint="VP-ASW-01")])),
            ("state", ledger_bytes([finding("BB-00000000-0001", "b01.py", 4, 4, viewpoint="VP-ASW-01", state="gone")])),
            ("bool-line", ledger_bytes([finding("BB-00000000-0001", "b01.py", True, 4, viewpoint="VP-ASW-01")])),
            ("duplicate-key", b'{"seq":1,"seq":1}\n'),
            ("no-file", NOFILE),
        ]
        expected = {
            "not-json": "ledger_not_json",
            "partial-line": "ledger_partial_line",
            "not-utf8": "ledger_not_utf8",
            "seq-start": "ledger_chain",
            "prev": "ledger_chain",
            "op": "ledger_shape",
            "no-location": "ledger_shape",
            "lines-reversed": "ledger_shape",
            "state": "ledger_shape",
            "bool-line": "ledger_shape",
            "duplicate-key": "ledger_not_json",
            "no-file": "ledger_missing",
        }
        for row_id, data in cases:
            with self.subTest(id=row_id):
                plan = self.perfect_plan()
                plan[("skill", "B01", 1)] = data
                result = self.evaluate(plan)
                arm = result["arms"]["skill"]
                self.assertEqual(arm["unscorable"], [{"sample": "B01", "rep": 1, "reason": "malformed", "detail": expected[row_id]}])
                self.assertEqual(_sample_entry(result, "skill", "B01")["votes"], {"hit": 2, "miss": 0})
                self.assertEqual(arm["metrics"]["coverage"]["n"], 11)

    def test_ac36_second_row_chain(self):
        """2 行目の前の行のハッシュが合わない台帳（途中の改ざん）"""
        self.make_labels(SPECS4)
        lines = ledger_bytes([hit(self.samples["B01"]), hit(self.samples["B01"], fid="BB-00000000-0002")]).split(b"\n")
        second = json.loads(lines[1].decode("utf-8"))
        second["prev"] = "0" * 64
        data = lines[0] + b"\n" + _dump(second).encode("utf-8") + b"\n"
        findings, problem = score.read_ledger(self._write(data))
        self.assertEqual((findings, problem), (None, "ledger_chain"))

    def test_ac36_ledger_states(self):
        """空の台帳は指摘 0 件。finding_id ごとの最後の行を使い、誤検知として撤回した指摘は数えない"""
        self.make_labels(SPECS4)
        b01, b02 = self.samples["B01"], self.samples["B02"]
        moved = finding("BB-00000000-0001", "b01.py", 1, 1, viewpoint="VP-ASW-01")
        rows = [
            ("empty", b"", [], 0),
            ("withdrawn", ledger_bytes([hit(b02), ("withdraw", dict(hit(b02), state={"value": "withdrawn"}))]), [], 0),
            ("moved-in", ledger_bytes([moved, ("update", hit(b01))]), ["BB-00000000-0001"], 1),
            ("accepted", ledger_bytes([dict(hit(b01), state={"value": "accepted"})]), ["BB-00000000-0001"], 1),
        ]
        for row_id, data, ids, count in rows:
            with self.subTest(id=row_id):
                findings, problem = score.read_ledger(self._write(data))
                self.assertIsNone(problem)
                self.assertEqual([item["finding_id"] for item in findings], ids)
                self.assertEqual(len(findings), count)
        plan = self.perfect_plan()
        for rep in range(1, 4):
            plan[("skill", "B02", rep)] = ledger_bytes([hit(b02), ("withdraw", dict(hit(b02), state={"value": "withdrawn"}))])
        result = self.evaluate(plan)
        self.assertEqual(_sample_entry(result, "skill", "B02")["outcome"], "tn")

    def test_ac36_read_limit(self):
        """読み取りの上限: ちょうど上限は読み、1 バイト超えは大きすぎる（1 MiB を超える塊の境目も通す）。台帳は ledger_too_large"""
        limit = 1024 * 1024 + 3
        for size, too_large in ((limit, False), (limit + 1, True), (0, False)):
            with self.subTest(id="size-%d" % size):
                path = self._write(b"x" * size)
                if too_large:
                    with self.assertRaises(score._TooLarge):
                        score._read_bytes(path, limit)
                else:
                    self.assertEqual(len(score._read_bytes(path, limit)), size)
        self.make_labels(SPECS4)
        data = ledger_bytes([hit(self.samples["B01"])])
        with mock.patch.object(score, "LEDGER_MAX_BYTES", len(data) - 1):
            self.assertEqual(score.read_ledger(self._write(data)), (None, "ledger_too_large"))
        with mock.patch.object(score, "LEDGER_MAX_BYTES", len(data)):
            self.assertEqual(score.read_ledger(self._write(data))[1], None)

    def _write(self, data):
        path = os.path.join(self.root, "single.jsonl")
        with open(path, "wb") as handle:
            handle.write(data)
        return path


class Matching(BenchCase):
    def test_ac36_location_and_class(self):
        """所在（置き場所のファイルと行の範囲の重なり）とクラス（観点の ID → CWE の順）の照合。ラベルは 3〜5 行目"""
        self.make_labels(SPECS4)
        labels = score.load_labels(self.labels_path)
        b01 = [s for s in labels["samples"] if s["id"] == "B01"][0]
        rows = [
            ("inside", finding("F", "b01.py", 4, 4, viewpoint="VP-ASW-01"), True, []),
            ("touch-start", finding("F", "b01.py", 1, 3, viewpoint="VP-ASW-01"), True, []),
            ("touch-end", finding("F", "b01.py", 5, 9, viewpoint="VP-SQL-01"), True, []),
            ("before", finding("F", "b01.py", 1, 2, viewpoint="VP-ASW-01"), False, ["sqli"]),
            ("after", finding("F", "b01.py", 6, 6, viewpoint="VP-ASW-01"), False, ["sqli"]),
            ("start-only", finding("F", "b01.py", 4, None, viewpoint="VP-ASW-01"), True, []),
            ("no-lines", finding("F", "b01.py", None, None, viewpoint="VP-ASW-01"), False, ["sqli"]),
            ("backslash", finding("F", ".\\b01.py", 4, 4, viewpoint="VP-ASW-01"), True, []),
            ("dot-slash", finding("F", "./b01.py", 4, 4, viewpoint="VP-ASW-01"), True, []),
            ("other-file", finding("F", "src/b01.py", 4, 4, viewpoint="VP-ASW-01"), False, ["sqli"]),
            ("wrong-class", finding("F", "b01.py", 4, 4, viewpoint="VP-ASW-05"), False, ["xss"]),
            ("cwe-only", finding("F", "b01.py", 4, 4, viewpoint=None, cwe=["CWE-89"]), True, []),
            ("unknown-viewpoint-cwe", finding("F", "b01.py", 4, 4, viewpoint="VP-INC-FW-07", cwe=["CWE-89"]), True, []),
            ("unknown-class", finding("F", "b01.py", 4, 4, viewpoint="VP-ASW-06", cwe=["CWE-352"]), False, ["other"]),
            ("viewpoint-wins", finding("F", "b01.py", 4, 4, viewpoint="VP-ASW-05", cwe=["CWE-89"]), False, ["xss"]),
            ("two-cwe-classes", finding("F", "b01.py", 4, 4, viewpoint=None, cwe=["CWE-79", "CWE-89"]), True, []),
            ("package", finding("F", "requirements.txt", None, None, viewpoint="VP-ASW-01", kind="package"), False, ["sqli"]),
        ]
        for row_id, item, expect_hit, keys in rows:
            with self.subTest(id=row_id):
                self.assertEqual(score.observe([item], b01, labels), (expect_hit, frozenset(keys)))

    def test_ac36_cwe_aliases(self):
        """CWE で引くときは、クラスの cwe と採点だけの別名（score_cwe_aliases）の両方を使う（LD-73 の (4)）。観点の ID が先"""
        self.make_labels(SPECS4, classes=json.loads(json.dumps(CLASSES_ALIASED)))
        labels = score.load_labels(self.labels_path)
        self.assertEqual([c["score_cwe_aliases"] for c in labels["classes"]], [["CWE-943"], ["CWE-80", "CWE-83"]])
        samples = dict((s["id"], s) for s in labels["samples"])
        rows = [
            ("sqli-alias", "B01", finding("F", "b01.py", 4, 4, viewpoint=None, cwe=["CWE-943"]), True, []),
            ("xss-alias", "B03", finding("F", "b03.py", 4, 4, viewpoint=None, cwe=["CWE-80"]), True, []),
            ("xss-alias-83", "B03", finding("F", "b03.py", 4, 4, viewpoint=None, cwe=["CWE-83"]), True, []),
            ("cross-cutting-not-alias", "B03", finding("F", "b03.py", 4, 4, viewpoint=None, cwe=["CWE-116"]), False, ["other"]),
            ("alias-other-class", "B01", finding("F", "b01.py", 4, 4, viewpoint=None, cwe=["CWE-80"]), False, ["xss"]),
            ("not-alias", "B03", finding("F", "b03.py", 4, 4, viewpoint=None, cwe=["CWE-81"]), False, ["other"]),
            ("viewpoint-first", "B03", finding("F", "b03.py", 4, 4, viewpoint="VP-ASW-01", cwe=["CWE-80"]), False, ["sqli"]),
        ]
        for row_id, sid, item, expect_hit, keys in rows:
            with self.subTest(id=row_id):
                self.assertEqual(score.observe([item], samples[sid], labels), (expect_hit, frozenset(keys)))
        result = self.evaluate(self.perfect_plan())
        self.assertEqual(result["labels"]["score_cwe_aliases"], {"sqli": ["CWE-943"], "xss": ["CWE-80", "CWE-83"]})

    def test_ac36_unmatched_details(self):
        """検体ごとに、ラベル外の指摘の観点の ID と CWE と出た回の数を結果に並べる（多数決で数えない枠も並べる）"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()
        b01 = self.samples["B01"]
        other = finding("BB-00000000-0007", "b01.py", 1, 1, viewpoint="VP-ASW-06", cwe=["CWE-352"])
        bare = finding("BB-00000000-0008", "b01.py", 6, 6, viewpoint=None, cwe=["CWE-89", "CWE-89"])
        plan[("skill", "B01", 1)] = [hit(b01), other, bare]
        plan[("skill", "B01", 2)] = [hit(b01), other]
        plan[("skill", "B01", 3)] = [hit(b01), finding("BB-00000000-0009", "b01.py", 1, 1, viewpoint=None, cwe=[])]
        result = self.evaluate(plan)
        entry = _sample_entry(result, "skill", "B01")
        self.assertEqual(
            [(item["class"], item["counted"], item["findings"]) for item in entry["unmatched"]],
            [
                ("sqli", False, [{"viewpoint_id": None, "cwe": ["CWE-89"], "runs": 1}]),
                (
                    "other",
                    True,
                    [{"viewpoint_id": None, "cwe": [], "runs": 1}, {"viewpoint_id": "VP-ASW-06", "cwe": ["CWE-352"], "runs": 2}],
                ),
            ],
        )
        line = [text for text in result["summary"] if text.startswith("ラベル外の誤検知の内訳（スキルあり）")]
        self.assertEqual(line, ["ラベル外の誤検知の内訳（スキルあり）: B01 クラスの外［観点なし CWE なし 1 回、VP-ASW-06 CWE-352 2 回］"])
        self.assertFalse(any(text.startswith("ラベル外の誤検知の内訳（基準線）") for text in result["summary"]))


def baseline_jsonl(items, dump=_dump):
    """基準線を写した JSONL（README の 6.3 の形。LD-67 の (1)）。items は (path, line_start, line_end, cwe の並び)。
    欄は seq・prev・op・finding（finding_id・location の 4 欄・class の 2 欄・state.value）だけ"""
    prev = "0" * 64
    out = b""
    for seq, (path, start, end, cwes) in enumerate(items, 1):
        row = {
            "seq": seq,
            "prev": prev,
            "op": "create",
            "finding": {
                "finding_id": "BL-%04d" % seq,
                "location": {"kind": "file", "path": path, "line_start": start, "line_end": end},
                "class": {"viewpoint_id": None, "cwe": list(cwes)},
                "state": {"value": "open"},
            },
        }
        line = dump(row).encode("utf-8") + b"\n"
        out += line
        prev = hashlib.sha256(line).hexdigest()
    return out


class BaselineForm(BenchCase):
    def test_ac36_baseline_jsonl_form(self):
        """基準線を写した JSONL（6.3 の欄だけ）を、スキルありの台帳と同じ規則で読む。鍵の順と空白は問わない"""
        self.make_labels(SPECS4)
        plan = self.perfect_plan()

        def spread(row):
            """鍵の順は挿入順・区切りに空白あり（プラグインの台帳とは違う書き方）"""
            return json.dumps(row, ensure_ascii=False, indent=1).replace("\n", " ")

        for rep in range(1, 4):
            plan[("baseline", "B01", rep)] = baseline_jsonl([("b01.py", 4, 4, ["CWE-89"])])  # CWE で当たり → TP
            plan[("baseline", "B02", rep)] = baseline_jsonl([("b02.py", 4, 4, [])], dump=spread)  # CWE が無い → クラスの外
            plan[("baseline", "B03", rep)] = baseline_jsonl([("b03.py", None, None, ["CWE-79"]), ("b03.py", 4, 4, ["CWE-089"])])
            plan[("baseline", "B04", rep)] = baseline_jsonl([])  # 指摘 0 件 = 空のファイル
        result = self.evaluate(plan)
        arm = result["arms"]["baseline"]
        self.assertEqual(arm["unscorable"], [])
        self.assertEqual([_sample_entry(result, "baseline", sid)["outcome"] for sid in ("B01", "B02", "B03", "B04")], ["tp", "tn", "fn", "tn"])
        # B02 の CWE の無い指摘・B03 の行の無い指摘と正規化していない CWE は、ラベル外（クラスの外と xss）
        self.assertEqual([item["class"] for item in _sample_entry(result, "baseline", "B02")["unmatched"]], ["other"])
        self.assertEqual([item["class"] for item in _sample_entry(result, "baseline", "B03")["unmatched"]], ["xss", "other"])
        self.assertEqual((arm["counts"]["fp_unmatched"], arm["fp_unmatched_other"]), (3, 2))
        self.assertEqual(result["comparison"]["status"], "established")
        self.assertEqual(result["comparison"]["delta"]["recall"], 0.5)


class InputErrors(BenchCase):
    def test_ac36_runs_errors(self):
        """実行の一覧の誤りは採点の前に止める（終了コード 2）"""
        self.make_labels(SPECS4)
        sha = self.samples["B01"]["sha256"]
        rows = [
            ("sha-mismatch", {"arm": "skill", "sample": "B01", "rep": 1, "status": "timeout", "sample_sha256": "0" * 64}),
            ("unknown-sample", {"arm": "skill", "sample": "B99", "rep": 1, "status": "timeout", "sample_sha256": sha}),
            ("rep-zero", {"arm": "skill", "sample": "B01", "rep": 0, "status": "timeout", "sample_sha256": sha}),
            ("rep-four", {"arm": "skill", "sample": "B01", "rep": 4, "status": "timeout", "sample_sha256": sha}),
            ("rep-bool", {"arm": "skill", "sample": "B01", "rep": True, "status": "timeout", "sample_sha256": sha}),
            ("arm", {"arm": "other", "sample": "B01", "rep": 1, "status": "timeout", "sample_sha256": sha}),
            ("status", {"arm": "skill", "sample": "B01", "rep": 1, "status": "done", "sample_sha256": sha}),
            ("sample-list", {"arm": "skill", "sample": ["B01"], "rep": 1, "status": "timeout", "sample_sha256": sha}),
            ("ok-without-ledger", {"arm": "skill", "sample": "B01", "rep": 1, "status": "ok", "ledger": None, "sample_sha256": sha}),
            ("ledger-absolute", {"arm": "skill", "sample": "B01", "rep": 1, "status": "ok", "ledger": "/x/ledger.jsonl", "sample_sha256": sha}),
            ("ledger-parent", {"arm": "skill", "sample": "B01", "rep": 1, "status": "ok", "ledger": "../ledger.jsonl", "sample_sha256": sha}),
            ("ledger-backslash", {"arm": "skill", "sample": "B01", "rep": 1, "status": "ok", "ledger": "a\\ledger.jsonl", "sample_sha256": sha}),
            ("ledger-drive", {"arm": "skill", "sample": "B01", "rep": 1, "status": "ok", "ledger": "C:ledger.jsonl", "sample_sha256": sha}),
            ("duplicate", {"arm": "skill", "sample": "B02", "rep": 1, "status": "timeout", "sample_sha256": self.samples["B02"]["sha256"]}),
        ]
        for row_id, entry in rows:
            with self.subTest(id=row_id):
                plan = self.perfect_plan()
                del plan[("skill", entry["sample"] if isinstance(entry["sample"], str) and entry["sample"] in self.samples else "B01", 1)]
                if row_id == "duplicate":
                    plan[("skill", "B02", 1)] = "timeout"
                self.write_runs(plan, extra=[entry])
                with self.assertRaises(score.InputError):
                    score.evaluate(self.labels_path, self.runs_path)
                code, out, err = self.run_main()
                self.assertEqual((code, out), (2, ""))
                self.assertIn("入力の誤り", err)

    def test_ac36_labels_errors(self):
        """ラベルと検体の誤り（検体を変えたのにラベルを直していない・行の範囲がファイルを超える・クラスの重なり ほか）"""
        cases = [
            ("schema", lambda d: d.update(schema="bb.bench-labels/0")),
            ("sample-sha", lambda d: d["samples"][0].update(sha256="0" * 64)),
            ("lines-beyond", lambda d: d["samples"][0].update(lines=[3, 7])),
            ("lines-order", lambda d: d["samples"][0].update(lines=[5, 3])),
            ("viewpoint-twice", lambda d: d["classes"][1]["viewpoints"].append("VP-ASW-01")),
            ("cwe-twice", lambda d: d["classes"][1]["cwe"].append("CWE-89")),
            ("alias-own-cwe", lambda d: d["classes"][0].update(score_cwe_aliases=["CWE-89"])),
            ("alias-other-cwe", lambda d: d["classes"][1].update(score_cwe_aliases=["CWE-89"])),
            ("alias-two-classes", lambda d: [c.update(score_cwe_aliases=["CWE-20"]) for c in d["classes"]]),
            ("alias-shape", lambda d: d["classes"][0].update(score_cwe_aliases=["cwe-943"])),
            ("alias-null", lambda d: d["classes"][0].update(score_cwe_aliases=None)),
            ("viewpoint-outside-class", lambda d: d["samples"][0].update(viewpoints=["VP-ASW-05"])),
            ("class-other", lambda d: d["classes"][0].update(id="other")),
            ("class-list", lambda d: d["samples"][0].update({"class": ["sqli"]})),
            ("duplicate-id", lambda d: d["samples"][1].update(id="B01")),
            ("target-twice", lambda d: d["samples"][1].update(target_path="b01.py")),
            ("file-outside", lambda d: d["samples"][0].update(file="../labels.json")),
            ("safe-type-missing", lambda d: d["samples"][1].pop("safe_type")),
            ("review", lambda d: d.update(review={"status": "maybe"})),
        ]
        for row_id, mutate in cases:
            with self.subTest(id=row_id):
                self.make_labels(SPECS4, classes=json.loads(json.dumps(CLASSES)), mutate=mutate)
                with self.assertRaises(score.InputError):
                    score.load_labels(self.labels_path)

    def test_ac36_sample_changed(self):
        """ラベルを付けた後に検体を変えると、採点の前に止まる"""
        self.make_labels(SPECS4)
        self.write_runs(self.perfect_plan())
        with open(os.path.join(self.root, "samples", "b02.py"), "ab") as handle:
            handle.write(b"line 7\n")
        self.assertEqual(self.run_main()[0], 2)


class Determinism(BenchCase):
    def test_ac36_deterministic(self):
        """同じ入力なら同じ結果（実行の一覧の行の順にもよらない）。要約は結果の summary と同じ"""
        self.make_labels(SPECS8)
        plan = self.perfect_plan()
        plan[("skill", "B01", 2)] = "timeout"
        plan[("skill", "B03", 1)] = [hit(self.samples["B03"])]
        plan[("baseline", "B05", 3)] = [finding("BB-00000000-0009", "b05.py", 6, 6, viewpoint=None, cwe=["CWE-22"])]
        first = _dump(self.evaluate(plan))
        self.assertEqual(_dump(score.evaluate(self.labels_path, self.runs_path)), first)
        with open(self.runs_path, encoding="utf-8") as handle:
            doc = json.load(handle)
        random.Random(3).shuffle(doc["runs"])
        with open(self.runs_path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False)
        second = score.evaluate(self.labels_path, self.runs_path)
        self.assertEqual(_dump(dict(second, runs=None)), _dump(dict(json.loads(first), runs=None)))
        code, out, _ = self.run_main("--format", "text")
        self.assertEqual(code, 0)
        self.assertEqual(out.rstrip("\n").split("\n"), second["summary"])
        code, out, _ = self.run_main()
        self.assertEqual(json.loads(out)["summary"], second["summary"])

    def test_ac36_meta_attached(self):
        """結果に種・日付・スナップショットの版・モデル名・claude の版を添える。欠けたものは不明と注記し、判定は変えない"""
        self.make_labels(SPECS4)
        result = self.evaluate(self.perfect_plan(), meta={"seed": 1, "date": "2026-11-23", "model": ""})
        self.assertEqual(result["meta_missing"], ["snapshot_version", "model", "claude_version"])
        self.assertTrue(any(note.startswith("結果に添える値が無い") for note in result["notes"]))
        self.assertIn("種=1", result["summary"][2])
        self.assertIn("スナップショットの版=不明", result["summary"][2])
        self.assertEqual(result["guard"]["verdict"], "met")
        with self.assertRaises(score.InputError):
            self.evaluate(self.perfect_plan(), meta={"seed": [1]})


if __name__ == "__main__":
    unittest.main()
