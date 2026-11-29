"""retest の判定（B27）の Cowork の原因の L1（12-desktop-cowork-design の 3.7・LD-119 の (1)(3)・U12）。

- 動的の計画のある retest で、B25・B26 が面の関門（細目 cowork_dynamic）で送らなかった記録があるか、面の判定の記録
  （state.json の surface）が Cowork（面が cowork か基点が work）なら、送らなかった指摘と承認の無い指摘の原因に
  OUT_OF_RELEASE_SCOPE を付ける。元が再現済みの指摘は判定不能（修正確認待ちのまま・静的所見は解消の見込み）で、「解消」にしない
- Cowork では B14 が動的の計画を作らない（scope_guard.dynamic_codes の計画の段。O4）。そのときの原因の判定し直し（_plan_codes）
  にも state を渡し、OUT_OF_RELEASE_SCOPE を載せる
- CLI と Code の面（面の記録が無い・cli・desktop-code）の判定の理由は今のまま。元が静的の指摘の静的な解消も今のまま
- 依存の照会の結果の状態 out_of_release_scope（B19 が Cowork の顧客の資産で照会しなかった依存）は OUT_OF_RELEASE_SCOPE
材料は test_ledger_judge_flow.py の Base で作る（通信をしない）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.realpath(__file__)))]
_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import ledger_support as support  # noqa: E402
import probe as probe_pkg  # noqa: E402
import test_ledger_judge_flow as flow  # noqa: E402
from core import paths, reasons, surface, window  # noqa: E402
from intel import intel_net  # noqa: E402
from ledger import judge, ledger, nsm  # noqa: E402
from runlog import run_log  # noqa: E402

RUN2 = support.RUN2
CODE = "OUT_OF_RELEASE_SCOPE"
RECORDS = {
    "cowork": {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"},
    "unknown_work": {"name": "unknown", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "split_check"},
    "cli": {"name": "cli", "provisional": False, "base": "home", "topology": "same", "side": "host", "entrypoint": "cli", "reason": "host_cli"},
    "desktop": {"name": "desktop-code", "provisional": True, "base": "home", "topology": "same", "side": "host", "entrypoint": "test-desktop-entry", "reason": "host_desktop"},
}


class CoworkCause(flow.Base):
    def fresh(self):
        self.env.close()
        self.env = support.Env()

    def set_surface(self, name):
        if name is None:
            return
        state = window.load_state(self.env.deps, RUN2)
        state["surface"] = dict(RECORDS[name])
        window.save_state(self.env.deps, RUN2, state)

    def refused_event(self, stage="prepare", detail="cowork_dynamic"):
        """probe（B25・B26）が面の関門で送らなかったときの実行記録（witness.prepare・probe_net.refused と同じ形）"""
        run_log.append_event(self.env.deps, self.env.ctx(), judge.PROBE_REFUSED_EVENT, {"stage": stage, "code": CODE, "detail": detail})

    def judged(self, surface_name, event=None, approve=True, origin="d", plan=True, table_broken=False):
        """設定の指摘 1 件を直して B24 まで進め、計画（plan が真なら動的の計画と承認。面の記録の前に作る）→ 送信 0 → B23 → B27。
        plan が偽なら動的の計画を作らない（Cowork の B14 の形）。(指摘, B27 の封筒)"""
        fid, scope_doc, _fixed = self.config_retest(origin=origin)
        self.call("static")
        if plan:
            # 面の記録の無い state で計画を作り、その後に面の記録を置く（B14 が Cowork と見なかった計画を、B25・B26 と B27 が
            # Cowork と見る形。B03 を飛ばした実行で、後の版の基点の種類の判定が効いたときなど）
            self.make_plan(scope_doc, approve=approve)
        self.set_surface(surface_name)
        if event:
            self.refused_event(*event)
        if table_broken:
            broken = surface.SurfaceError("面の表の形が違います（試験）")
            with mock.patch.object(surface, "load_profiles", side_effect=broken):
                self.call("version")
                envelope = self.call("judge")
        else:
            self.call("version")
            envelope = self.call("judge")
        return self.finding(fid), envelope

    def test_ld119_refusal_is_the_cause(self):
        cases = [
            ("cowork", ("prepare", "cowork_dynamic"), [CODE, judge.DNP]),
            ("cowork", None, [CODE, judge.DNP]),
            ("unknown_work", None, [CODE, judge.DNP]),
            (None, ("prepare", "cowork_dynamic"), [CODE, judge.DNP]),
            (None, ("run", "cowork_dynamic"), [CODE, judge.DNP]),
            # CLI と Code の面・記録なしは今のまま（ほかの門の記録も原因にしない）
            ("cli", None, [judge.DNP]),
            ("desktop", None, [judge.DNP]),
            (None, None, [judge.DNP]),
            (None, ("prepare", "no_window"), [judge.DNP]),
        ]
        for surface_name, event, expected in cases:
            with self.subTest(surface=surface_name, event=event):
                self.fresh()
                finding, envelope = self.judged(surface_name, event)
                regression = finding["last_regression"]
                self.assertEqual((finding["state"]["value"], regression["result"]), ("fix_pending", "indeterminate"))
                self.assertEqual(regression["reasons"], expected)
                self.assertEqual(regression["static_outlook"], "likely_resolved")
                self.assertEqual(envelope["reasons"], expected)
                self.assertFalse(nsm.in_numerator(finding))

    def test_ld119_not_approved_on_cowork(self):
        for surface_name, expected in (("cowork", [CODE, "NOT_APPROVED", judge.DNP]), ("cli", ["NOT_APPROVED", judge.DNP]), (None, ["NOT_APPROVED", judge.DNP])):
            with self.subTest(surface=surface_name):
                self.fresh()
                finding, _envelope = self.judged(surface_name, approve=False)
                self.assertEqual(finding["last_regression"]["reasons"], expected)

    def test_ld119_no_dynamic_plan_on_cowork(self):
        # Cowork の B14 は動的の計画を作らない。B27 の原因の判定し直しにも OUT_OF_RELEASE_SCOPE が載る（ほかの原因は今のまま）
        reasons_by = {}
        for surface_name in (None, "cli", "desktop", "cowork", "unknown_work"):
            with self.subTest(surface=surface_name):
                self.fresh()
                finding, _envelope = self.judged(surface_name, plan=False)
                regression = finding["last_regression"]
                self.assertEqual((finding["state"]["value"], regression["result"]), ("fix_pending", "indeterminate"))
                reasons_by[surface_name] = regression["reasons"]
        self.assertNotIn(CODE, reasons_by[None])
        self.assertEqual(reasons_by["cli"], reasons_by[None])
        self.assertEqual(reasons_by["desktop"], reasons_by[None])
        for name in ("cowork", "unknown_work"):
            self.assertEqual(reasons_by[name], reasons.book().sort([CODE] + reasons_by[None]))

    def test_ld119_static_origin_is_unchanged(self):
        # 元が静的の指摘は、Cowork でも静的の再検査で解消（確認の範囲は静的のみ。動的の原因を付けない）
        for surface_name, plan in (("cowork", False), ("cowork", True), (None, True)):
            with self.subTest(surface=surface_name, plan=plan):
                self.fresh()
                finding, _envelope = self.judged(surface_name, origin="s", plan=plan)
                regression = finding["last_regression"]
                self.assertEqual((finding["state"]["value"], regression["result"], regression["range"]), ("fixed", "resolved", "static_only"))
                self.assertEqual(regression["reasons"], [])

    def test_ld119_base_kind_work_without_record(self):
        # 面の記録も probe の記録も無くても、起動した venv の場所から求めた基点の種類が work なら原因を付ける（paths.base_kind）
        for kind, expected in (("work", [CODE, judge.DNP]), ("home", [judge.DNP]), (None, [judge.DNP])):
            with self.subTest(kind=kind):
                self.fresh()
                fid, scope_doc, _fixed = self.config_retest()
                self.call("static")
                self.make_plan(scope_doc)
                self.call("version")
                with mock.patch.object(paths, "base_kind", return_value=kind):
                    self.call("judge")
                self.assertEqual(self.finding(fid)["last_regression"]["reasons"], expected)

    def test_ld119_unreadable_table(self):
        # 面の表を読めなくても、Cowork なら原因を付ける（送信路も送らない）。CLI は表を読まずに今のまま
        for surface_name, expected in (("cowork", [CODE, judge.DNP]), ("cli", [judge.DNP]), (None, [judge.DNP])):
            with self.subTest(surface=surface_name):
                self.fresh()
                finding, _envelope = self.judged(surface_name, table_broken=True)
                self.assertEqual(finding["last_regression"]["reasons"], expected)


class NoPlanBaseKind(flow.Base):
    def test_ld119_plan_codes_see_base_kind(self):
        # 計画の無い実行の原因の判定し直しは deps も渡すので、面の記録が無くても基点の種類が work なら OUT_OF_RELEASE_SCOPE が載る
        reasons_by = {}
        for kind in (None, "home", "work"):
            with self.subTest(kind=kind):
                self.env.close()
                self.env = support.Env()
                fid, _scope_doc, _fixed = self.config_retest()
                self.call("static")
                self.call("version")
                with mock.patch.object(paths, "base_kind", return_value=kind):
                    self.call("judge")
                reasons_by[kind] = self.finding(fid)["last_regression"]["reasons"]
        self.assertEqual(reasons_by["home"], reasons_by[None])
        self.assertNotIn(CODE, reasons_by[None])
        self.assertEqual(reasons_by["work"], reasons.book().sort([CODE] + reasons_by[None]))


PROVISIONAL = {"value": "undetermined", "reason": "attended_missing", "code": "MODE_UNDETERMINED", "entrypoint": None, "provisional": True}
NON_INTERACTIVE = {"value": "non_interactive", "reason": "試験"}
INTERACTIVE = {"value": "interactive", "reason": None}
SELECT_LINE = "Cowork の retest では、この実行の ①（資産区分）の確認に答えた後でだけ、登録した範囲を使います。確かめに通らないため、再確認の対象を選びません"


class RetestRebind(flow.Base):
    """K1 の retest の照らし（LD-126 の (2)）: B22（retest select）と B24（retest static）の入口で scope.rebind_problem を呼び、
    Cowork の確認中・非対話・この実行の ① の前は、対象と登録簿を読まずに止める（終了コード 10・next は session end）。
    CLI と Code の面・面の記録の無い実行は今のまま"""

    def start(self, surface_name, attended=INTERACTIVE):
        """台帳に未対応の指摘 1 件（audit の実行）と、retest の実行（RUN2）の state。(指摘の ID)"""
        before = self.write({"conf/nginx.conf": flow.NGINX})
        fid = self.seed([dict(flow.CONFIG_SPEC, origin="d")], before)[0]
        self.env.start_run(RUN2, mode="retest", args={"finding_ids": [], "report_id": None})
        state = window.load_state(self.env.deps, RUN2)
        if surface_name is not None:
            state["surface"] = dict(RECORDS[surface_name])
        state["attended"] = dict(attended)
        window.save_state(self.env.deps, RUN2, state)
        return fid

    def step(self, verb):
        module = ledger if verb == "select" else judge
        return support.call_main(module.main, ["retest", verb, "--run", RUN2], self.env.deps)

    def events(self, name):
        loaded = run_log.load(self.env.deps, self.env.ctx(RUN2))
        return [event for event in loaded["events"] if event.get("name") == name]

    def assert_stopped(self, code, envelope, verb, expected):
        self.assertEqual((code, envelope["exit"], envelope["cmd"]), (10, 10, "retest " + verb))
        self.assertEqual(envelope["stop"]["code"], expected[0])
        self.assertEqual(envelope["reasons"], [expected[0]])
        self.assertEqual(envelope["data"]["rebind"], {"code": expected[0], "detail": expected[1]})
        self.assertEqual(envelope["display"][1:], reasons.display_lines(envelope["stop"]))
        rest, _step = self.rest_of(envelope)
        self.assertEqual(rest, "session end --run " + RUN2)

    def test_ld126_select_stops_on_cowork(self):
        rows = (
            (NON_INTERACTIVE, ("SCOPE_UNCONFIRMED", "cowork_rebind")),
            (INTERACTIVE, ("ASSET_CLASS_UNKNOWN", "asset_not_answered")),
            (PROVISIONAL, ("MODE_UNDETERMINED", "provisional_fresh")),
        )
        for surface_name in ("cowork", "unknown_work"):
            for attended, expected in rows:
                with self.subTest(surface=surface_name, attended=attended["value"]):
                    self.env.close()
                    self.env = support.Env()
                    fid = self.start(surface_name, attended)
                    code, envelope = self.step("select")
                    self.assert_stopped(code, envelope, "select", expected)
                    self.assertEqual(envelope["display"][0], SELECT_LINE)
                    # 対象を選ばず、台帳を変えない（未対応のまま・retest_selected の記録なし）
                    self.assertEqual(self.finding(fid)["state"]["value"], "open")
                    self.assertEqual(self.events("retest_selected"), [])

    def test_ld126_static_stops_on_cowork(self):
        # B24 は B22 の記録の有無より先に照らす（範囲を使う前に止める）。静的の再検査の記録を書かない
        for attended, expected in ((NON_INTERACTIVE, ("SCOPE_UNCONFIRMED", "cowork_rebind")), (INTERACTIVE, ("ASSET_CLASS_UNKNOWN", "asset_not_answered"))):
            with self.subTest(attended=attended["value"]):
                self.env.close()
                self.env = support.Env()
                self.start("cowork", attended)
                code, envelope = self.step("static")
                self.assert_stopped(code, envelope, "static", expected)
                self.assertEqual(envelope["display"][0], judge.REBIND_STATIC_LINE)
                self.assertEqual(envelope["stop"]["impact"], judge.REBIND_STATIC_IMPACT)
                self.assertFalse(os.path.exists(self.tmp_path(judge.STATIC_FILE)))
                self.assertEqual(self.events(judge.EVENT_STATIC), [])

    def test_ld126_base_kind_work_without_record(self):
        # 面の記録が無くても、起動した venv の場所から求めた基点の種類が work なら Cowork として照らす
        self.start(None, NON_INTERACTIVE)
        with mock.patch.object(paths, "base_kind", return_value="work"):
            code, envelope = self.step("select")
        self.assert_stopped(code, envelope, "select", ("SCOPE_UNCONFIRMED", "cowork_rebind"))

    def test_ld126_cli_and_code_unchanged(self):
        # CLI・Code の面・記録なしは rebind_problem が None で、B22・B24 は今のとおり進む（非対話でも B22・B24 は止めない）
        for surface_name in (None, "cli", "desktop"):
            for attended in (INTERACTIVE, NON_INTERACTIVE):
                with self.subTest(surface=surface_name, attended=attended["value"]):
                    self.env.close()
                    self.env = support.Env()
                    fid = self.start(surface_name, attended)
                    code, envelope = self.step("select")
                    self.assertEqual((code, envelope["exit"]), (0, 0))
                    self.assertEqual(self.finding(fid)["state"]["value"], "fix_pending")
                    self.assertEqual(len(self.events("retest_selected")), 1)
                    code, envelope = self.step("static")
                    self.assertEqual((code, envelope["exit"]), (0, 0))
                    self.assertTrue(os.path.exists(self.tmp_path(judge.STATIC_FILE)))

    def test_ld126_rebind_is_called_before_reading(self):
        # rebind_problem の値をそのまま使う（照らしの中身は O4 の test_scope_cowork.RetestRebind が確かめる）。値があれば対象を読まない
        import scope as scope_pkg

        self.start("cli")
        with mock.patch.object(scope_pkg, "rebind_problem", return_value=("SCOPE_UNCONFIRMED", "cowork_rebind")) as called, \
                mock.patch.object(run_log, "target_context", side_effect=AssertionError("対象を読んだ")):
            for verb in ("select", "static"):
                code, envelope = self.step(verb)
                self.assert_stopped(code, envelope, verb, ("SCOPE_UNCONFIRMED", "cowork_rebind"))
        self.assertEqual(called.call_count, 2)


class Parts(unittest.TestCase):
    def test_ld119_cowork_dynamic_off(self):
        refused = {"rows": [{"type": "event", "data": {"name": judge.PROBE_REFUSED_EVENT, "stage": "prepare", "code": CODE, "detail": "cowork_dynamic"}}]}
        other = {"rows": [{"type": "event", "data": {"name": judge.PROBE_REFUSED_EVENT, "stage": "prepare", "code": "HOOK_NOT_CONFIRMED", "detail": "no_window"}}]}
        empty = {"rows": []}
        self.assertTrue(judge.cowork_dynamic_off({}, refused))
        self.assertFalse(judge.cowork_dynamic_off({}, other))
        self.assertFalse(judge.cowork_dynamic_off({}, empty))
        self.assertTrue(judge.cowork_dynamic_off({"surface": RECORDS["cowork"]}, empty))
        self.assertTrue(judge.cowork_dynamic_off({"surface": RECORDS["unknown_work"]}, empty))
        self.assertFalse(judge.cowork_dynamic_off({"surface": RECORDS["cli"]}, empty))
        self.assertFalse(judge.cowork_dynamic_off({"surface": RECORDS["desktop"]}, empty))
        # 書き手（probe）と同じ名前
        self.assertEqual(judge.PROBE_REFUSED_EVENT, "probe_refused")
        self.assertEqual(probe_pkg.RELEASE_SCOPE_CODE, CODE)

    def test_ld119_lookup_code_for_withheld_packages(self):
        # B19 が照会しなかった依存（out_of_release_scope）の版が変わった記載は U で、理由は OUT_OF_RELEASE_SCOPE
        self.assertEqual(judge._LOOKUP_CODES[intel_net.RELEASE_SCOPE_STATUS], CODE)
        entry = {"name": "requests", "version": "2.32.0"}
        key = ("PyPI", judge._package_key("PyPI", "requests"), "2.32.0")

        class Session(object):
            def intel_packages(self):
                return {key: {"status": intel_net.RELEASE_SCOPE_STATUS, "advisories": []}}

        self.assertEqual(judge._requery(Session(), "PyPI", entry, {"GHSA-aaaa-bbbb-cccc"}), (judge.U, "requery_out_of_release_scope", CODE))
        # ほかの状態の写しは今のまま
        for status, code in (("failed", "LOOKUP_FAILED"), ("partial", "LOOKUP_FAILED"), ("not_approved", "NOT_APPROVED"), ("invalid", "UNSUPPORTED_FORMAT")):
            self.assertEqual(judge._LOOKUP_CODES[status], code)


if __name__ == "__main__":
    unittest.main()
