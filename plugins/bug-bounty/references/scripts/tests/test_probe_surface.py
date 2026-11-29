# 送信路の面の関門の L1（12-desktop-cowork-design の 3.7・LD-119 の (1)・U12）。Cowork（面が cowork か基点が work）は
# 0.1.0 では B25・B26 が送らない（OUT_OF_RELEASE_SCOPE の細目 cowork_dynamic）。面は state.json の surface（B03 の
# surface.decide の結果）、可否は core/surface.py の dynamic_allowed。表は tables/ld119_probe_surface.json。通信をしない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import unittest
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import probe_testlib as pl  # noqa: E402
import probe  # noqa: E402
from core import paths, reasons, safe_io, surface, window  # noqa: E402

TABLE = "ld119_probe_surface.json"
FAKE_NONCE = "0123456789abcdef0123456789abcdef"


def _records():
    return pl.load_table(TABLE)["records"]


def _set_surface(fx, name):
    """surface の欄を置く（absent は欄を消す、null は値 null、ほかは表の records の記録）"""
    state = fx.state()
    if name == "absent":
        state.pop("surface", None)
    elif name == "null":
        state["surface"] = None
    else:
        state["surface"] = dict(_records()[name])
    window.save_state(fx.deps, pl.RUN_ID, state)


def _fixture(spec):
    kwargs = {}
    for key in ("env", "approval", "asset_class"):
        if key in spec:
            kwargs[key] = spec[key]
    fx = pl.Fixture(**kwargs)
    _set_surface(fx, spec.get("surface", "absent"))
    if spec.get("stop"):
        fx.stop_file(spec["stop"])
    return fx


def _nonce_files(fx):
    folder = paths.nonce_dir(fx.deps, pl.SID)
    return [name for name in safe_io.listdir(folder) if name.endswith(".json")] if safe_io.exists(folder) else []


class PrepareTable(unittest.TestCase):
    def test_ld119_prepare_rows(self):
        table = pl.load_table(TABLE)
        for row in table["rows"]:
            spec = row["input"]
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                fx = _fixture(spec)
                try:
                    code, env = fx.prepare()
                    if expect.get("leftover"):
                        # 面の関門を通る面では、残った停止ファイルで今のとおり止める（終了コード 13）
                        self.assertEqual(code, 13)
                        self.assertEqual(env["data"]["sent"], 0)
                        continue
                    self.assertEqual(code, 0)
                    self.assertEqual(env["data"]["prepared"], expect["prepared"])
                    if expect["prepared"]:
                        self.assertEqual(len(_nonce_files(fx)), 1)
                        continue
                    self.assertEqual(env["stop"]["code"], expect["code"])
                    self.assertEqual(env["stop"]["detail"], expect["detail"])
                    self.assertEqual(env["reasons"], [expect["code"]])
                    self.assertEqual(env["data"]["detail"], expect["detail"])
                    self.assertEqual(fx.sent(), 0)
                    self.assertEqual(_nonce_files(fx), [])
                    self.assertIsNone(fx.state().get("local_nonce"))
                    # retest は静的の再検査の続き（版確認）へ進める
                    self.assertEqual([item["command"].split('" ', 1)[1] for item in env["next"]], ["retest version --run " + pl.RUN_ID])
                    self.assertEqual(env["display"][0], probe.COWORK_DYNAMIC_LINE + "。" + probe.COWORK_DYNAMIC_RETEST)
                    self.assertEqual(env["display"][1:], reasons.display_lines(env["stop"]))
                    self.assertTrue(env["stop"]["next"].endswith(probe.COWORK_DYNAMIC_NEXT))
                    self.assertEqual(env["stop"]["impact"], probe.NOT_SENT_IMPACT)
                    events = fx.events("probe_refused")
                    self.assertEqual([(item["stage"], item["code"], item["detail"]) for item in events], [("prepare", expect["code"], expect["detail"])])
                finally:
                    fx.close()


class RunGate(unittest.TestCase):
    def test_ld119_run_refuses_on_cowork(self):
        # B26 も面の関門を最初に見る（nonce・witness・停止ファイルによらず送らない）
        for stop in (None, "global"):
            with self.subTest(stop=stop):
                fx = _fixture({"surface": "cowork", "stop": stop})
                try:
                    fx.write_witness(FAKE_NONCE)
                    code, env = fx.run(FAKE_NONCE)
                    self.assertEqual(code, 0)
                    self.assertEqual((env["stop"]["code"], env["stop"]["detail"]), ("OUT_OF_RELEASE_SCOPE", "cowork_dynamic"))
                    self.assertEqual((env["data"]["sent"], env["data"]["detail"]), (0, "cowork_dynamic"))
                    self.assertEqual(env["display"][0], probe.COWORK_DYNAMIC_LINE + "。" + probe.COWORK_DYNAMIC_RETEST)
                    self.assertEqual(fx.sent(), 0)
                    self.assertEqual(fx.rows_of("intent"), [])
                    results = fx.results()
                    self.assertEqual((results["performed"], results["refused"]), (False, {"code": "OUT_OF_RELEASE_SCOPE", "detail": "cowork_dynamic"}))
                    self.assertEqual(results["items"], [])
                    # 承認と witness は使わない（消費しない）
                    self.assertIsNone(fx.read_approval()[0]["used_at"])
                    self.assertEqual([(item["stage"], item["detail"]) for item in fx.events("probe_refused")], [("run", "cowork_dynamic")])
                finally:
                    fx.close()

    def test_ld119_gate_checks_surface_first(self):
        # 送る前の門（gate）は、計画・承認より先に面を見る（B25・B26 のほかの呼び手でも同じ）
        fx = _fixture({"surface": "unknown_work", "approval": False})
        try:
            ctx = probe.Context(fx.deps, pl.RUN_ID)
            result = probe.gate(ctx, fx.plan_hash)
            self.assertEqual((result.ok, result.codes, result.detail), (False, ["OUT_OF_RELEASE_SCOPE"], "cowork_dynamic"))
            self.assertIsNone(result.dynamic)
        finally:
            fx.close()

    def test_ld119_cli_flow_unchanged(self):
        # CLI と Code の面の記録では今のとおり送る（B25 → witness → B26）
        for name in ("cli", "desktop", "absent"):
            with self.subTest(surface=name):
                fx = _fixture({"surface": name})
                try:
                    prepared, code, env, _nonce = fx.prepare_and_run()
                    self.assertTrue(prepared["data"]["prepared"])
                    self.assertEqual(code, 0)
                    self.assertEqual(env["data"]["sent"], len(fx.requests))
                finally:
                    fx.close()


class BaseKind(unittest.TestCase):
    def test_ld119_base_kind_work_without_record(self):
        # B03 を飛ばした実行（面の記録なし）でも、起動した venv の場所から求めた基点の種類が work なら送らない（paths.base_kind）
        fx = _fixture({"surface": "absent"})
        try:
            self.assertIsNone(paths.base_kind(fx.deps))  # 試験の deps は venv の場所の基点と違う（今の試験は影響を受けない）
            with mock.patch.object(paths, "base_kind", return_value="work") as called:
                code, env = fx.prepare()
            self.assertTrue(called.called)
            self.assertEqual((code, env["data"]["prepared"], env["data"]["detail"]), (0, False, "cowork_dynamic"))
            self.assertEqual(env["stop"]["code"], "OUT_OF_RELEASE_SCOPE")
            self.assertEqual(_nonce_files(fx), [])
            self.assertEqual(fx.sent(), 0)
        finally:
            fx.close()

    def test_ld119_base_kind_home_keeps_flow(self):
        for kind in ("home", None):
            with self.subTest(kind=kind):
                fx = _fixture({"surface": "cli"})
                try:
                    with mock.patch.object(paths, "base_kind", return_value=kind):
                        code, env = fx.prepare()
                    self.assertEqual((code, env["data"]["prepared"]), (0, True))
                finally:
                    fx.close()

    def test_ld119_surface_of_with_deps(self):
        deps = object()
        with mock.patch.object(paths, "base_kind", return_value="work"):
            self.assertEqual(probe.surface_of({}, deps), ("unknown", "work"))
            self.assertEqual(probe.surface_of({}), probe.NO_SURFACE)  # deps を渡さなければ記録だけ
        with mock.patch.object(paths, "base_kind", return_value="home"):
            record = {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm", "entrypoint": None, "reason": "vm_cowork"}
            # 記録の work は base_kind の home で消えない（どちらかが work なら work）
            self.assertEqual(probe.surface_of({"surface": record}, deps), ("cowork", "work"))


class SurfaceTable(unittest.TestCase):
    def test_ld119_unreadable_table_sends_nothing(self):
        # 面の表を読めなければ内部エラー（終了コード 1）で、nonce を発行せず送らない
        fx = _fixture({"surface": "cli"})
        try:
            broken = surface.SurfaceError("面の表の形が違います（試験）")
            with mock.patch.object(surface, "load_profiles", side_effect=broken):
                with self.assertRaises(surface.SurfaceError) as caught:
                    fx.prepare()
                self.assertEqual(caught.exception.exit_code, 1)
                with self.assertRaises(surface.SurfaceError):
                    fx.run(FAKE_NONCE)
            self.assertEqual(fx.sent(), 0)
            self.assertEqual(_nonce_files(fx), [])
        finally:
            fx.close()

    def test_ld119_real_table_rules(self):
        # 実物の面の表で、Cowork（面か基点）だけが送らない（0.1.0 の不変条件 cowork の dynamic は none）
        profiles = surface.load_profiles()
        self.assertEqual(profiles.value("cowork", "dynamic"), "none")
        cases = [
            (("cowork", "work"), False),
            (("unknown", "work"), False),
            (("cowork", "home"), False),
            (("cli", "home"), True),
            (("desktop-code", "home"), True),
            (("unknown", "home"), True),
        ]
        for (name, base), allowed in cases:
            with self.subTest(surface=name, base=base):
                state = {"surface": {"name": name, "provisional": False, "base": base, "topology": "same", "side": None, "entrypoint": None, "reason": "no_record"}}
                self.assertEqual(probe.dynamic_allowed(state), allowed)
        self.assertEqual(probe.surface_of({}), probe.NO_SURFACE)
        self.assertEqual(probe.surface_of({"surface": {"name": "cowork"}}), probe.NO_SURFACE)


class Lines(unittest.TestCase):
    def test_ld119_not_sent_lines(self):
        stop, ordered = probe.not_sent_stop(["OUT_OF_RELEASE_SCOPE"], detail=probe.COWORK_DYNAMIC)
        self.assertEqual((stop["code"], stop["detail"], ordered), ("OUT_OF_RELEASE_SCOPE", "cowork_dynamic", ["OUT_OF_RELEASE_SCOPE"]))
        self.assertEqual(probe.not_sent_lines(stop)[0], probe.COWORK_DYNAMIC_LINE)
        self.assertEqual(probe.not_sent_lines(stop, retest=True)[0], probe.COWORK_DYNAMIC_LINE + "。" + probe.COWORK_DYNAMIC_RETEST)
        # ほかの理由は今の 3 行のまま（細目を付けない）
        other, _ordered = probe.not_sent_stop(["HOOK_NOT_CONFIRMED"], detail="no_window")
        self.assertIsNone(other["detail"])
        self.assertEqual(probe.not_sent_lines(other, retest=True), reasons.display_lines(other))
        # 細目 cowork_dynamic は先頭が OUT_OF_RELEASE_SCOPE のときだけ
        mixed, ordered = probe.not_sent_stop(["CUSTOMER_DYNAMIC_UNSUPPORTED", "OUT_OF_RELEASE_SCOPE"], detail=probe.COWORK_DYNAMIC)
        self.assertEqual((mixed["code"], mixed["detail"]), ("CUSTOMER_DYNAMIC_UNSUPPORTED", None))
        self.assertEqual(ordered, ["CUSTOMER_DYNAMIC_UNSUPPORTED", "OUT_OF_RELEASE_SCOPE"])


if __name__ == "__main__":
    unittest.main()
