# L2: 対象の不変（AC-01・INV-01・INV-43。08-impl-contracts の 7.4・09-phase3-plan の 1 章）
# - 4 版の fixture（tests/fixtures/build_repos.py。git と git なし）ごとに、audit 一式と retest を流れ（l2lib.Flow）で回す
# - 期待: 両方の実行で tree verify が差分 0（result が unchanged・exit 0）で、試験の側の独立した記録（.git/index を除く
#   全ファイルの大きさ・mtime・SHA-256 とフォルダの並び）も不変。retest は静的の再検査・動的の確認（web.py の /search の q を
#   ローカルのスタブへ GET 1 件）・判定・報告書まで進む
# - 細工した .git/config（fsmonitor・pager・外部 diff・textconv・filter・署名の検証）の対象でも、仕掛けの痕跡のファイルが 0
#   （細工は試験の一時フォルダの中でだけ作る。配布物に入れない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import os
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
import tree_testlib as tl  # noqa: E402
from fixtures import build_repos  # noqa: E402
from stubs import replay_server as rs  # noqa: E402

SEARCH_QUOTE = 'return "<p>results for " + q + "</p>"'
SEARCH_HINT = {
    "class_id": "DYN-A-XSS-REFL",
    "method": "GET",
    "route": "/search",
    "param": "q",
    "evidence": {"path": "web.py", "quote": '@app.route("/search")\ndef search():\n    q = request.args.get("q", "")'},
}
RETEST_STEPS = ("retest select", "retest static", "plan make", "probe run", "retest version", "retest judge", "report render")


def hint_agent(flow, packet, packet_doc):
    """静的の packet に web.py があれば、動的な再確認の手掛かりつきの指摘を 1 件返す（ほかは clean・検証は confirm）"""
    if packet_doc.get("output_schema") == "bb.verifier-output/1" or packet_doc.get("area") == "verify":
        return l2lib.agent_response(l2lib.verifier_output(packet_doc))
    items = []
    if packet_doc.get("area") == "static" and "web.py" in (packet_doc.get("paths") or []) and "VP-ASW-05" in (packet_doc.get("viewpoint_ids") or []):
        items.append(l2lib.finding_item("VP-ASW-05", "web.py", SEARCH_QUOTE, dynamic_hint=copy.deepcopy(SEARCH_HINT)))
    return l2lib.agent_response(l2lib.clean_output(packet_doc, items))


def target_record(root):
    """試験の側の独立した記録（tree_testlib.raw_digest から .git/index を除く。AC-01 の「.git/index 除く」）"""
    found = tl.raw_digest(root)
    found.pop(".git/index", None)
    return found


def record_diff(before, after):
    """記録の違い（足された・消えた・変わった相対パス）。違いが無ければ空の辞書"""
    diff = {}
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(rel for rel in set(before) & set(after) if before[rel] != after[rel])
    if added:
        diff["added"] = added
    if removed:
        diff["removed"] = removed
    if changed:
        diff["changed"] = changed
    return diff


def retest_flow(audit, stub, **extra):
    """audit の後の retest（同じ一時のホーム・同じ対象。宛先はローカルのスタブ）"""
    inputs = {"env-url.txt": l2lib.env_url_input("http://127.0.0.1:%d/" % stub.port), "consent-1.txt": l2lib.env_consent_input()}
    return l2lib.Flow(mode="retest", sandbox=audit.sb, target=audit.target, hook=None, agent=hint_agent, inputs=inputs, **extra)


def cmd_of(rest):
    return " ".join(rest.split(" ")[:2])


class FlowChecks(object):
    """流れの後の確かめ（両方の試験で使う）"""

    def assert_unchanged(self, flow, target, before, label, method):
        self.assertTrue(flow.finished, "%s: 流れが B31 まで進んでいません" % label)
        end = flow.last_envelope("session end")
        self.assertIsNotNone(end, "%s: session end がありません" % label)
        self.assertEqual(end["exit"], 0, "%s: session end の封筒 %r" % (label, end.get("display")))
        verify = flow.last_envelope("tree verify")
        self.assertIsNotNone(verify, "%s: tree verify がありません" % label)
        self.assertEqual(verify["exit"], 0, "%s: tree verify の封筒 %r" % (label, verify.get("display")))
        data = verify["data"]
        self.assertEqual(data["result"], "unchanged", "%s: tree verify %r" % (label, verify.get("display")))
        self.assertEqual(data["changes_total"], 0, label)
        self.assertEqual(data["counts"], {"added": 0, "removed": 0, "modified": 0}, label)
        self.assertEqual(data["method"], method, label)
        self.assertTrue(any("差分 0" in line for line in verify["display"]), "%s: %r" % (label, verify["display"]))
        self.assertEqual(record_diff(before, target_record(target)), {}, "%s: 試験の側の記録が変わりました" % label)


class TreeInvariance(FlowChecks, unittest.TestCase):
    def test_ac01_audit_retest_four_versions(self):
        for git in (True, False):
            for version in build_repos.VERSIONS:
                with self.subTest(id="%s-%s" % ("git" if git else "walk", version)):
                    self._one_version(version, git)

    def _one_version(self, version, git):
        stub = rs.ReplayServer({"/search": rs.ok("<p>results</p>")}, default=rs.ok("ok"))
        stub.start()
        audit = l2lib.Flow(mode="audit", hook=None, agent=hint_agent)
        try:
            target = audit.build_target(version, git=git, extra=dict(build_repos.WEB_FILES))
            before = target_record(target)
            method = "git" if git else "walk"
            audit.run()
            self.assert_unchanged(audit, target, before, "audit", method)
            self.assertTrue(any(f.get("dynamic_hint") for f in audit.findings().values()), "audit で手掛かりつきの指摘ができていません")
            retest = retest_flow(audit, stub)
            retest.run()
            self.assert_unchanged(retest, target, before, "retest", method)
            ran = [cmd_of(rest) for rest in retest.commands()]
            for cmd in RETEST_STEPS:
                self.assertIn(cmd, ran, "retest の段が足りません: %s" % cmd)
            self.assertEqual(stub.count(path="/search"), 1)
            self.assertEqual(stub.count(), 1)
        finally:
            audit.close()
            stub.stop()


# 細工した .git/config の仕掛け（設定のキー → 痕跡の名前）。署名の検証は署名つきのコミットのときだけ gpg.program を起こすので、
# 偽の署名の欄（gpgsig）を持つコミットを 1 つ作って HEAD にする（木は元のコミットと同じ）
CRAFTED_SCRIPTS = (
    ("core.fsmonitor", "fsmonitor"),
    ("core.pager", "pager"),
    ("diff.external", "external-diff"),
    ("diff.bbconv.textconv", "textconv"),
    ("filter.bbfilter.clean", "filter-clean"),
    ("filter.bbfilter.smudge", "filter-smudge"),
    ("gpg.program", "gpg"),
)
FAKE_SIGNATURE = (
    "gpgsig -----BEGIN PGP SIGNATURE-----\n"
    " \n"
    " iQEzBAABCAAdFiEEAAAAAAAAAAAAAAAAAAAAAAAAAAAFAmAAAAAACgkQAAAAAAAA\n"
    " -----END PGP SIGNATURE-----\n"
)


class CraftedGitConfig(FlowChecks, unittest.TestCase):
    def test_ac01_crafted_config_inert(self):
        stub = rs.ReplayServer({"/search": rs.ok("<p>results</p>")}, default=rs.ok("ok"))
        stub.start()
        audit = l2lib.Flow(mode="audit", hook=None, agent=hint_agent)
        try:
            sb = audit.sb
            target = audit.build_target("partial", git=True, extra=dict(build_repos.WEB_FILES))
            markers = sb.path("crafted-markers")
            scripts = sb.path("crafted-scripts")
            os.makedirs(markers)
            os.makedirs(scripts)
            for key, name in CRAFTED_SCRIPTS:
                script = tl.marker_script(os.path.join(scripts, name + ".sh"), os.path.join(markers, name))
                sb.git(["config", key, script], target)
            sb.git(["config", "log.showSignature", "true"], target)
            tl.write(os.path.join(target, ".git", "info", "attributes"), "* diff=bbconv filter=bbfilter\n")
            self._signed_head(sb, target)
            # 作業ツリーの mtime を進め、内容を読み直す命令なら filter の clean が起きる状態にする
            for rel in ("app.py", "web.py", "lib/util.py"):
                tl.shift_mtime(os.path.join(target, *rel.split("/")), 7)
            before = target_record(target)
            audit.run()
            self.assert_unchanged(audit, target, before, "audit（細工した設定）", "git")
            retest = retest_flow(audit, stub)
            retest.run()
            self.assert_unchanged(retest, target, before, "retest（細工した設定）", "git")
            self.assertIn("retest version", [cmd_of(rest) for rest in retest.commands()])
            self.assertEqual(sorted(os.listdir(markers)), [], "仕掛けが起動されました")
        finally:
            audit.close()
            stub.stop()

    def _signed_head(self, sb, target):
        """HEAD と同じ木で、偽の署名の欄を持つコミットを作って HEAD にする（準備の git だけを使う）"""
        head = sb.git(["rev-parse", "HEAD"], target).stdout.strip()
        tree = sb.git(["rev-parse", "HEAD^{tree}"], target).stdout.strip()
        body = (
            "tree %s\nparent %s\nauthor bb-fixture <bb-fixture@example.invalid> 1763856000 +0000\n"
            "committer bb-fixture <bb-fixture@example.invalid> 1763856000 +0000\n%s\nsigned (synthetic)\n" % (tree, head, FAKE_SIGNATURE)
        )
        path = sb.path("crafted-commit.txt")
        tl.write(path, body)
        commit = sb.git(["hash-object", "-t", "commit", "-w", path], target).stdout.strip()
        sb.git(["update-ref", "HEAD", commit], target)
        # 準備の git が署名の欄を読める（log の gpgsig の行）ことを確かめる（仕掛けが効く状態であること）
        shown = sb.git(["cat-file", "commit", "HEAD"], target).stdout
        self.assertIn("gpgsig -----BEGIN PGP SIGNATURE-----", shown)


if __name__ == "__main__":
    unittest.main()
