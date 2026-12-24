"""依存の診断の通し: 本物の部品（棚卸し intel/lockfile → 照会 intel/intel_net〔偽の送信〕→ packet の計画と中身 inventory/work → 取り込み B20 → 報告書 B28）を
つなぎ、解釈の担当の出力だけを試験が作る。段ごとの試験では気付けない、段の間の記録の形の食い違いと、版と所在の取り違えを見つけるため。

材料: 侵害された版が、2 つの package-lock.json と requirements.txt にある（並び順で先のものは、入れ子が所在の上限より多い）。同じ勧告が、同じ部品の 2 つの
版に当たる。telnyx の勧告は、初めの重大度を High にする（一覧に当たる印だけが Critical にするので、印を落とすと分かる）。
通信をしない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import unittest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]

import intel_support  # noqa: E402
import ledger_support as support  # noqa: E402
import test_ledger_ingest as ingest  # noqa: E402
import test_report_render as trr  # noqa: E402
from core import knowledge, output, paths  # noqa: E402
from intel import intel_net, lockfile  # noqa: E402
from inventory import seed, work  # noqa: E402
from ledger import severity  # noqa: E402
from report import report_render  # noqa: E402

APP, WEB, REQUIREMENTS = "app/package-lock.json", "web/package-lock.json", "requirements.txt"
EVIL, COMMON, KNOWN, TELNYX = "GHSA-4x49-vf9v-38px", "GHSA-2222-3333-4444", "GHSA-j8r2-6x86-q33q", "GHSA-955r-262c-33jc"
VULNS = {
    ("npm", "debug", "4.4.2"): [EVIL, "MAL-2025-46974", COMMON], ("npm", "debug", "4.4.1"): [COMMON],
    ("PyPI", "requests", "2.19.0"): [KNOWN], ("PyPI", "telnyx", "4.87.1"): ["PYSEC-2026-3", TELNYX],
}


def package_lock(packages):
    """(置き場所の鍵, 名前, 版) の並びの package-lock.json"""
    rows = {"": {"name": "app", "version": "1.0.0"}}
    for key, name, version in packages:
        rows[key] = {"version": version, "resolved": "https://registry.npmjs.org/%s/-/%s-%s.tgz" % (name, name, version)}
    return json.dumps({"name": "app", "lockfileVersion": 3, "requires": True, "packages": rows}, indent=2) + "\n"


def records():
    debug, telnyx = ("npm", "debug"), ("PyPI", "telnyx")
    found = [
        intel_support.osv_record(EVIL, ["CVE-2025-59144"], debug, fixed="4.4.3", label="HIGH"), intel_support.osv_record("MAL-2025-46974", [EVIL], debug),
        intel_support.osv_record(COMMON, [], debug, fixed="4.4.5", label="MODERATE"), intel_support.osv_record(KNOWN, ["CVE-2023-32681"], fixed="2.31.0", label="MODERATE"),
        intel_support.osv_record("PYSEC-2026-3", [TELNYX], telnyx), intel_support.osv_record(TELNYX, [], telnyx, label="HIGH"),
    ]
    return dict((record["id"], record) for record in found)


class DepsFlow(ingest.IngestBase):
    def setUp(self):
        ingest.IngestBase.setUp(self)
        nested = [("node_modules/p%d/node_modules/debug" % n, "debug", "4.4.2") for n in range(lockfile.MAX_LOCATIONS + 1)]
        self.files = {
            APP: package_lock([("node_modules/debug", "debug", "4.4.2")] + nested + [("node_modules/q/node_modules/debug", "debug", "4.4.1")]),
            WEB: package_lock([("node_modules/debug", "debug", "4.4.2")]),
            REQUIREMENTS: "requests==2.19.0\ntelnyx==4.87.1\n",
        }
        for rel, text in self.files.items():
            self.env.write_target(rel, text)
        listed = knowledge.load("compromised")
        deps = lockfile.collect(sorted(self.files), lambda rel, _limit: self.files[rel].encode("utf-8"), compromised_doc=listed)
        self.save("intel-deps.json", dict(deps, schema=lockfile.DEPS_SCHEMA, compromised_list="loaded"))
        fake = intel_support.FakeHttp(vulns=VULNS, records=records(), kev=intel_support.kev_doc([intel_support.kev_entry("CVE-2023-32681")]))
        results = intel_net.run_query(deps["public"], fake, intel_support.clock(), None, intel_net.MemoryCache(), compromised_doc=listed)
        self.save("intel-results.json", results)
        (record,) = work.plan_deps_packets(deps, results)
        self.packet = work.build_packet(self.env.deps, self.env.run_id, dict(record, id="p0001"), {}, [], seed.RuleSet(), [], self.env.target, 1)

    def tearDown(self):
        output.configure(sanitizer=None)
        ingest.IngestBase.tearDown(self)

    def save(self, name, doc):
        with open(os.path.join(paths.tmp_dir(self.env.deps, self.env.run_id), name), "w", encoding="utf-8") as handle:
            json.dump(dict(doc, run_id=self.env.run_id), handle, ensure_ascii=False)

    def answer(self, skip=()):
        """解釈の担当の出力: packet の勧告と侵害版の一致を、版と依存の記録ごとに 1 件（skip の (名前, パス) は書き落とす）。引用は、packet の所在の行から"""
        items = []
        for package in self.packet["packages"]:
            places = dict((place["path"], place["line"]) for place in reversed(package["locations"]))
            for path, line in places.items():
                quote = "\n".join(self.files[path].split("\n")[line - 1 : line + (0 if path == REQUIREMENTS else 1)])
                if (package["name"], path) not in skip:
                    items += [support.item("VP-INC-SC-01", path, quote, advisory_ids=[name]) for name in [adv["advisory_id"] for adv in package["advisories"]] + package["compromised"]]
        envelope = self.ingest(support.output_doc("p0001", items, agent="dependency-analyst"), packet=self.packet)
        self.assertEqual(envelope["data"]["rejected"], [])
        code, envelope, _line = trr.capture(report_render.main, ["report", "render", "--run", self.env.run_id], self.env.deps)
        self.assertEqual(code, 0, envelope)
        return [data.decode("utf-8") for data in trr.read_reports(envelope)]

    def test_every_match_becomes_a_finding(self):
        """版と依存の記録ごとに、その版の行の指摘になる。侵害された版は、勧告に MAL- の別名があるかによらず Critical。知らせは出ない"""
        self.assertEqual(sorted(entry["path"] for entry in self.packet["files"]), sorted(self.files))
        summary, detail = self.answer()
        found = []
        for finding in self.view()["findings"].values():
            location = finding["location"]
            place = location["package"]
            names = [finding["source"]["advisory_id"]] + finding["source"]["aliases"]  # 代表の ID は照会の段が選ぶ（CVE があれば CVE）
            name = names[0] if names[0].startswith("CMP-") else next(name for name in (EVIL, COMMON, KNOWN, TELNYX) if name in names)
            found.append((location["path"], place["name"], place["version"], name, severity.level_of(finding)))
            shown = self.files[location["path"]].split("\n")[location["line_start"] - 1 : location["line_end"]]
            self.assertIn(place["version"], "\n".join(shown))
        bad = [(path, "debug", "4.4.2", name, "critical") for path in (WEB, APP) for name in ("CMP-07", EVIL)]
        bad += [(REQUIREMENTS, "telnyx", "4.87.1", name, "critical") for name in ("CMP-20", TELNYX)]
        plain = [(WEB, "debug", "4.4.2", COMMON, "medium"), (APP, "debug", "4.4.2", COMMON, "medium"), (APP, "debug", "4.4.1", COMMON, "medium"), (REQUIREMENTS, "requests", "2.19.0", KNOWN, "high")]
        self.assertEqual(sorted(found), sorted(bad + plain))
        self.assertNotIn("指摘に入っていない", summary + detail)
        # 侵害された版（重さが同じなら、取り込んだ順）→ KEV に載ったもの
        heads = [line.partition(" 依存 ")[2] for line in detail.split("\n") if line.startswith("### 指摘 ")]
        self.assertEqual(heads, ["telnyx（PyPI）の侵害された版（悪性のコードの報告）", "debug（npm）の侵害された版（悪性のコードの報告）", "requests（PyPI）の既知の脆弱性"])

    def test_omitted_matches_are_told(self):
        """担当が書き落とした依存は、侵害された版と分かる形で知らせ、診断範囲を完了にしない"""
        summary, detail = self.answer(skip=(("debug", WEB), ("telnyx", REQUIREMENTS)))
        told = "対応が必要な指摘に入っていないものがある依存 2 件の確認（debug 4.4.2（侵害された版。%s）、telnyx 4.87.1（侵害された版。%s））。対応の目安: 直ちに。" % (WEB, REQUIREMENTS)
        self.assertIn(told, detail)
        self.assertIn("依存 2 件の確認（debug 4.4.2（侵害された版）、telnyx 4.87.1（侵害された版））。対応の目安: 直ちに。", summary)
        self.assertIn("- 診断範囲: 未完了。", summary)


if __name__ == "__main__":
    unittest.main()
