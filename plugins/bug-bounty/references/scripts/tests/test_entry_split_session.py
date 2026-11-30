# 分かれた形（Cowork）の B01（--base work）・B03（canary check）・B04〜B30 の python の段の試験
# （12-desktop-cowork-design の 3.1.2・3.2.2 の 2・3.4.2・3.4.3 の 7・3.4.4 の 7・3.5・13-desktop-contracts の 3 章・4 章）
# - B01: 作業フォルダ W の確かめを python の側でもう一度行い、pending に基点の欄（base_kind・base_vm・uname・plugin_digest）を書く
# - python の側の基点は起動した venv の場所から求め、bash の基点の種類と照らす（launch_deps・_check_launch）
# - B03: 錨の要約と自分の基点の実体パス・時計の幅・ダイジェスト・OS と綴り・フックの開く段の allow の行を照らし、確かめてから判定の
#   記録の写しを空にし、attended と provisional_issued を判定の前に戻す。canary-seen はその実行の run_id だけ数える。canary.fail の
#   決まった印だけを写す。版が面の表の観測と違えば表示に出す（止めない）
# - B04〜B30: 判定の記録の写しの自分の命令の allow の行（期限 60 秒と時計の幅・窓の確認の後・未使用・上限の大きさ）が無ければ
#   HOOK_NOT_CONFIRMED
# - LD-129 の (3): 0.1.0 の実物の面の表（cowork の enabled が偽）では、B01 の --base work と B03 の仮想マシンのシェルを
#   SURFACE_UNSUPPORTED で止め、その実行の B04〜B30 も止める（SplitDisabled）。ほかのクラスは分かれた形を有効にした試験用の表
#   （split_support.enable_split）で回す（0.2.0 のために残す）
# W の実体は 1 つの一時フォルダ（split_support の SplitTree）。端末の綴りは文字列として比べるだけで OS に渡さない。ネットワークは使わない
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import shutil
import unittest
from datetime import timedelta, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import BBError, fixedtext, jsonio, paths, plugindigest, reasons, safe_io, schema, surface, window  # noqa: E402
from core import deps as deps_mod  # noqa: E402
from core.deps import Deps  # noqa: E402
from entry import dispatch  # noqa: E402
from split_support import FakeClock, SplitTree, enable_split, profiles_with, split_profiles_with  # noqa: E402

RUN = "r20261129T010203Z-1a2b3c4d"
OTHER_RUN = "r20261129T010203Z-99999999"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
CLI = os.path.join(_SCRIPTS, "entry", "cli.py")
VM_SHELL = "mcp__workspace__bash"
ROOT_SHA = "a" * 64
# 端末の綴りの W の基点（macOS の端末の形。文字列として比べるだけ）
HOST_BASE = "/Users/u/W/.claude/.local/plugins/bug-bounty"
OTHER_BASE = "/sessions/s/mnt/other/.claude/.local/plugins/bug-bounty"
TEXTS = fixedtext.FixedTexts({"FT-SC1": "最初の 1 行目", "FT-SC2": "最初の 2 行目", "FT-L": "提出前の確認"})
BOOK = reasons.ReasonBook(
    [{"code": "HOOK_NOT_CONFIRMED", "group": "environment", "order": 13, "stage": "item", "since": "0.1.0", "what": "w", "impact": None, "next": "n", "details": None},
     {"code": "SURFACE_UNSUPPORTED", "group": None, "order": None, "stage": "run", "since": "0.1.0", "what": "sw", "impact": "si", "next": "sn",
      "details": [{"id": "remote", "label": "r"}, {"id": "entrypoint", "label": "e"}, {"id": "split", "label": "s"}]}]
)


class Tokens(object):
    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%0" + str(nbytes * 2) + "x") % (0xC0FFEE + self.count)


class SplitSessionBase(unittest.TestCase):
    def setUp(self):
        self.tree = SplitTree()
        self.addCleanup(self.tree.close)
        self.w = self.tree.host_root
        os.makedirs(os.path.join(self.w, "target"))
        self.base = self.tree.base_host()
        self.clock = FakeClock()
        self.sleeps = []
        self.on_sleep = None
        self.deps = Deps(now=self.clock.now, monotonic=self.clock.monotonic, sleep=self.sleep, token_hex=Tokens(), local_tz=timezone.utc,
                         home_base=self.base, env={})
        self.roots = paths.roots(self.deps)
        self.make_venv()
        self.entry = dispatch.entry_spelling(CLI)
        patches = [
            mock.patch.dict(fixedtext._CACHE, {"table": TEXTS}),
            mock.patch.dict(reasons._CACHE, {"book": BOOK}),
            # 開発の木のプラグインのフォルダは書けるので、W_OK の確かめは偽物にする（実物は bb.sh の試験と Linux の selftest）
            mock.patch.object(paths, "plugin_writable", return_value=False),
            # 仮想マシンの bb.sh の uname（試験は端末で動く）
            mock.patch.object(dispatch, "_uname", return_value="Linux"),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        # LD-129 の (3): 分かれた形の実装の試験は、cowork の enabled を真にした試験用の表で回す（SplitDisabled は実物の表に戻す）
        enable_split(self)

    def make_venv(self):
        venv = paths.venv_dir(self.deps, RUN)
        os.makedirs(os.path.join(venv, "Scripts"))
        with open(os.path.join(venv, "pyvenv.cfg"), "w", encoding="utf-8") as handle:
            handle.write("home = /usr/bin\nversion = 3.12.0\n")
        python = os.path.join(venv, "Scripts", "python.exe")
        with open(python, "wb") as handle:
            handle.write(b"")
        self.interp = dispatch.Interp(python, venv, sys.base_prefix, None, "3.12.0", CLI)

    def fresh(self):
        """subTest ごとに、作業フォルダ・制御面・pending を作り直して B01 からやり直す"""
        for path in (paths.work_dir(self.deps, RUN), paths.control_dir(self.deps), paths.pending_dir(self.deps)):
            if os.path.isdir(path):
                shutil.rmtree(path)
        self.sleeps[:] = []
        self.on_sleep = None
        self.make_venv()
        self.start()

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.clock.advance(seconds)
        if self.on_sleep is not None:
            self.on_sleep(len(self.sleeps))

    def iso(self, delta=0.0):
        return jsonio.iso_utc(self.clock.now() + timedelta(seconds=delta))

    def write_json(self, path, record):
        safe_io.ensure_dir(os.path.dirname(path), self.roots)
        safe_io.write_json(path, record, self.roots)

    def start(self):
        env = dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind="work")
        self.nonce = env["data"]["canary"]["nonce"]
        self.pending = window.read_pending(self.deps, self.nonce)[0]
        self.clock.advance(1)
        return env

    def command_sha(self, rest):
        return jsonio.sha256_hex('bash "%s" %s' % (self.entry, rest))

    def anchor(self, created=None, base_vm=None):
        return {"created_at": created or self.iso(), "base_vm": base_vm or self.pending["base_vm"], "plugin_root_sha256": ROOT_SHA}

    def hook_canary(self, drop=(), **overrides):
        """フックの分かれた形の canary の段が W に書く canary.json（CANARY_SPLIT の形）"""
        record = {
            "schema": "bb.canary/1",
            "run_id": RUN,
            "nonce_sha256": jsonio.sha256_hex(self.nonce),
            "session_id": SID,
            "permission_mode": "default",
            "agent_context": "main",
            "agent_id": None,
            "env_flags": "",
            "tool_use_id": "toolu_1",
            "observed_at": self.iso(),
            "decision": "deny",
            "tool_name": VM_SHELL,
            "hook_entrypoint": None,
            "hook_attended": None,
            "hook_os": "darwin",
            "topology": "split",
            "anchor": self.anchor(),
            "base_host": HOST_BASE,
            "plugin_digest": self.pending["plugin_digest"],
            "client_version": "2.1.317",
        }
        record.update(overrides)
        for key in drop:
            record.pop(key)
        self.write_json(paths.canary_path(self.deps, SID), record)
        return record

    def seen(self, root=ROOT_SHA, run=RUN):
        self.write_json(paths.canary_seen_path(self.deps, SID, root),
                        {"schema": "bb.canary-seen/1", "run_id": run, "plugin_root_sha256": root, "observed_at": self.iso()})

    def line(self, code, rest, delta=-0.5, tool_use_id="toolu_9"):
        return {"schema": "bb.hook/1", "at": self.iso(delta), "tool": VM_SHELL, "decision": "allow", "code": code,
                "command_sha256": self.command_sha(rest), "tool_use_id": tool_use_id}

    def append_copy(self, *lines, raw=b""):
        path = paths.hook_log_path(self.deps, SID)
        safe_io.ensure_dir(os.path.dirname(path), self.roots)
        safe_io.append_bytes(path, b"".join(jsonio.jsonl_line(item) for item in lines) + raw, self.roots)

    def open_line(self, **kwargs):
        return self.line("allow.open", "canary check --run %s --nonce %s" % (RUN, self.nonce), **kwargs)

    def check(self):
        return dispatch.canary_check(self.deps, RUN, self.nonce, entry_flags="", interp=self.interp)

    def prepared(self, **canary):
        """B01 → フックの canary の記録・canary-seen・開く段の allow の行（B03 の前まで）"""
        self.start()
        self.hook_canary(**canary)
        self.seen()
        self.append_copy(self.open_line())

    def assert_not_opened(self, env, detail):
        self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["reasons"]), ("not_confirmed", detail, ["HOOK_NOT_CONFIRMED"]))
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["hook"]["status"], state["hook"]["detail"]), ("not_confirmed", detail))
        self.assertIn(dispatch.SPLIT_CAUSE_MESSAGE, env["display"])
        return state


class SessionStartWork(SplitSessionBase):
    def test_pending_has_the_base_fields(self):
        env = self.start()
        self.assertEqual(env["exit"], 0)
        pending = self.pending
        self.assertEqual(schema.validate(pending, schema.PENDING_WORK), [])
        self.assertEqual((pending["base_kind"], pending["uname"]), ("work", "Linux"))
        self.assertEqual(pending["base_vm"], safe_io.to_slash(paths.home_base(self.deps)))
        self.assertEqual(pending["plugin_digest"], plugindigest.plugin_digest(paths.plugin_root()))
        self.assertEqual(pending["entry"], env["data"]["entry"])

    def test_main_accepts_the_work_form(self):
        out = io.StringIO()
        code = dispatch.main(["session", "start", "--mode", "audit", "--base", "work", "--run", RUN], deps=self.deps, out=out, interp=self.interp)
        self.assertEqual(code, 0, out.getvalue())
        nonce = json.loads(out.getvalue())["data"]["canary"]["nonce"]
        self.assertEqual(window.read_pending(self.deps, nonce)[0]["base_kind"], "work")

    def test_cli_pending_has_no_base_fields(self):
        env = dispatch.session_start(self.deps, "audit", RUN, self.interp)
        self.assertNotIn("base_kind", window.read_pending(self.deps, env["data"]["canary"]["nonce"])[0])

    def test_work_folder_problems_are_13(self):
        with open(os.path.join(self.w, "notes.txt"), "w", encoding="utf-8") as handle:
            handle.write("x\n")
        with self.assertRaises(BBError) as caught:
            dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind="work")
        self.assertEqual((caught.exception.exit_code, caught.exception.message), (13, dispatch.WORK_FOLDER_MESSAGE))
        self.assertEqual(caught.exception.data, {"work_folder": [paths.W_ROOT_ENTRY]})
        self.assertFalse(os.path.exists(paths.venv_json_path(self.deps, RUN)))
        self.assertEqual(safe_io.listdir(paths.pending_dir(self.deps)), [])

    def test_writable_plugin_folder_is_13(self):
        with mock.patch.object(paths, "plugin_writable", return_value=True):
            with self.assertRaises(BBError) as caught:
                dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind="work")
        self.assertEqual((caught.exception.exit_code, caught.exception.message), (13, dispatch.PLUGIN_WRITABLE_MESSAGE))

    def test_mount_mark_is_recorded_not_required(self):
        # L-3: statvfs の読み取り専用の印は B01 の data に残すだけ（読み取り専用でなくても止めない。CLI の data には足さない）
        for mark in (True, False, None):
            with self.subTest(mark=mark):
                self.fresh_work()
                with mock.patch.object(paths, "plugin_mount_read_only", return_value=mark):
                    env = dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind="work")
                self.assertEqual((env["exit"], env["data"]["plugin_mount_read_only"]), (0, mark))
        self.fresh_work()
        self.assertNotIn("plugin_mount_read_only", dispatch.session_start(self.deps, "audit", RUN, self.interp)["data"])

    def fresh_work(self):
        for path in (paths.work_dir(self.deps, RUN), paths.pending_dir(self.deps)):
            if os.path.isdir(path):
                shutil.rmtree(path)
        self.make_venv()

    def test_base_links_are_13(self):
        # L-5: 基点の下の work・pending・control・registry のリンクは、W の基点でもホーム側の基点（CLI）でも止める
        outside = os.path.join(self.tree.parent, "outside")
        os.makedirs(outside)
        for name in ("pending", "control", "registry"):
            for base_kind in ("work", "home"):
                with self.subTest(name=name, base_kind=base_kind):
                    link = os.path.join(self.base, name)
                    if os.name == "nt":
                        import _winapi

                        _winapi.CreateJunction(outside, link)
                    else:
                        os.symlink(outside, link, target_is_directory=True)
                    try:
                        with self.assertRaises(BBError) as caught:
                            dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind=base_kind)
                        self.assertEqual((caught.exception.exit_code, caught.exception.message), (13, dispatch.BASE_LINK_MESSAGE))
                    finally:
                        os.rmdir(link) if os.name == "nt" else os.remove(link)
        self.assertEqual(os.listdir(outside), [])

    def test_error_message_follows_the_first_problem(self):
        rows = [([paths.W_PLUGIN_WRITABLE], dispatch.PLUGIN_WRITABLE_MESSAGE), ([paths.W_BASE_LINK, paths.W_PLUGIN_WRITABLE], dispatch.BASE_LINK_MESSAGE),
                ([paths.W_ROOT_ENTRY, paths.W_PLUGIN_WRITABLE], dispatch.WORK_FOLDER_MESSAGE), ([], dispatch.WORK_FOLDER_MESSAGE)]
        for problems, message in rows:
            with self.subTest(problems=problems):
                error = dispatch.work_folder_error(problems)
                self.assertEqual((error.exit_code, error.message, error.data), (13, message, {"work_folder": problems}))


class LaunchDeps(SplitSessionBase):
    def test_base_from_the_venv_location(self):
        venv = paths.venv_dir(self.deps, RUN)
        deps, kind = dispatch.launch_deps(prefix=venv, home=self.base)
        self.assertEqual((kind, deps.home_base), ("home", deps_mod.default_home_base()))
        other_home = os.path.join(self.tree.parent, "home", *paths.DATA_ROOT_RELATIVE)
        deps, kind = dispatch.launch_deps(prefix=venv, home=other_home)
        self.assertEqual(kind, "work")
        self.assertTrue(safe_io.same_path(deps.home_base, self.base))
        # venv の場所が基点の形でない（試験の python の sys.prefix は selftest で基点の形になるので使わない）
        deps, kind = dispatch.launch_deps(prefix=os.path.join(self.tree.parent, "venv"), home=other_home)
        self.assertEqual((kind, deps.home_base), (None, deps_mod.default_home_base()))

    def test_base_kind_agrees_with_launch(self):
        # 各段が読む paths.base_kind は、launch_deps が作った deps に対して launch_deps と同じ種類を返す
        venv = paths.venv_dir(self.deps, RUN)
        other_home = os.path.join(self.tree.parent, "home", *paths.DATA_ROOT_RELATIVE)
        for home in (self.base, other_home):
            with self.subTest(home=home):
                deps, kind = dispatch.launch_deps(prefix=venv, home=home)
                if kind == "home":
                    # 本番の home は Path.home() の基点（deps.home_base）。試験では同じ基点の deps で比べる
                    deps = Deps(home_base=self.base)
                self.assertEqual(paths.base_kind(deps, prefix=venv, home=home), kind)

    def test_check_launch(self):
        deps = Deps(home_base=self.base)
        dispatch._check_launch("B01", {"M": "audit", "BASE": "work"}, "work", deps)
        dispatch._check_launch("B01", {"M": "audit"}, "home", deps)
        dispatch._check_launch("B01", {"M": "audit"}, None, deps)
        dispatch._check_launch("B05", {}, "work", deps)
        for values, launched, message in (({"M": "audit"}, "work", dispatch.HOME_MISMATCH_MESSAGE),
                                          ({"M": "audit", "BASE": "work"}, "home", dispatch.WORK_BASE_IS_HOME_MESSAGE)):
            with self.subTest(values=values, launched=launched):
                with self.assertRaises(BBError) as caught:
                    dispatch._check_launch("B01", values, launched, deps)
                self.assertEqual((caught.exception.exit_code, caught.exception.message), (13, message))
        # B02 以降でも W の条件をもう一度確かめる（W の直下にふつうのファイルが置かれた）
        with open(os.path.join(self.w, "notes.txt"), "w", encoding="utf-8") as handle:
            handle.write("x\n")
        with self.assertRaises(BBError) as caught:
            dispatch._check_launch("B05", {}, "work", deps)
        self.assertEqual((caught.exception.exit_code, caught.exception.message), (13, dispatch.WORK_BASE_LOST_MESSAGE))


class CanaryCheckSplit(SplitSessionBase):
    def test_opens_the_window(self):
        self.prepared()
        state = window.load_state(self.deps, RUN)
        state["attended"] = {"value": "interactive", "reason": "attended_bound", "tool_use_id": "toolu_x"}
        state["provisional_issued"] = {"question_sha256": "e" * 64, "issued_at": self.iso()}
        window.save_state(self.deps, RUN, state)
        env = self.check()
        self.assertEqual((env["data"]["hook"], env["data"]["session_id"], env["reasons"], env["display"]), ("confirmed", SID, [], []))
        state = window.load_state(self.deps, RUN)
        self.assertEqual(state["surface"], {"name": "cowork", "provisional": False, "base": "work", "topology": "split", "side": "vm",
                                            "entrypoint": None, "reason": "vm_cowork", "client_version": "2.1.317"})
        # M5: 窓を開くときに attended と provisional_issued を判定の前に戻す
        self.assertIsNone(state["attended"])
        self.assertNotIn("provisional_issued", state)
        win, status = window.read_window(self.deps, SID)
        self.assertEqual((status, win["surface"], win["topology"]), (window.STATUS_OK, "cowork", "split"))
        self.assertEqual(win["views"], {"vm": safe_io.to_slash(paths.home_base(self.deps)), "host": HOST_BASE})
        # allow の行を確かめた後に判定の記録の写しを空にする・bb.sh の側の封印・pending を消す
        self.assertFalse(os.path.exists(paths.hook_log_path(self.deps, SID)))
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(window.read_pending(self.deps, self.nonce)[1], window.STATUS_MISSING)

    def test_hidden_host_spelling_is_not_copied(self):
        self.prepared(base_host=HOST_BASE + chr(0x200B))
        self.assertEqual(self.check()["data"]["hook"], "confirmed")
        self.assertEqual(window.read_window(self.deps, SID)[0]["views"]["host"], None)

    def test_anchor_base_mismatch(self):
        self.start()
        self.hook_canary(anchor=self.anchor(base_vm=OTHER_BASE))
        self.seen()
        self.append_copy(self.open_line())
        self.assert_not_opened(self.check(), "anchor_mismatch")

    def test_pending_base_mismatch(self):
        self.start()
        path = paths.pending_path(self.deps, self.nonce)
        pending = safe_io.read_json(path)
        pending["base_vm"] = OTHER_BASE
        safe_io.write_json(path, pending, self.roots)
        self.hook_canary(anchor=self.anchor(base_vm=OTHER_BASE))
        self.seen()
        self.append_copy(self.open_line())
        self.assert_not_opened(self.check(), "anchor_mismatch")

    def test_anchor_clock(self):
        # 錨の作成時刻は「issued_at − 幅」から「今 + 幅」の間（境を含む。INV-S4）
        for origin, offset, ok in (("issued", -5.0, True), ("issued", -5.001, False), ("now", 5.0, True), ("now", 5.001, False)):
            with self.subTest(origin=origin, offset=offset):
                self.fresh()
                base = jsonio.parse_iso_utc(self.pending["issued_at"]) if origin == "issued" else self.clock.now()
                self.hook_canary(anchor=self.anchor(created=jsonio.iso_utc(base + timedelta(seconds=offset))))
                self.seen()
                self.append_copy(self.open_line())
                env = self.check()
                self.assertEqual(env["data"]["hook"], "confirmed" if ok else "not_confirmed", env)
                if not ok:
                    self.assertEqual(env["data"]["detail"], "clock_skew")
                    self.assertIn(dispatch.SPLIT_DETAIL_MESSAGES["clock_skew"], env["display"])

    def test_canary_clock(self):
        self.start()
        self.hook_canary(observed_at=self.iso(5.5))
        self.seen()
        self.append_copy(self.open_line())
        self.assert_not_opened(self.check(), "clock_skew")

    def test_digest_mismatch(self):
        self.prepared(plugin_digest="b" * 64)
        self.assert_not_opened(self.check(), "digest_mismatch")

    def test_os_and_spelling_shape(self):
        rows = [("hook_os", {"hook_os": "linux"}, ()), ("no_base_host", {}, ("base_host",)), ("no_anchor", {}, ("anchor",)),
                ("topology", {"topology": "same"}, ()), ("same_spelling", None, ())]
        for name, overrides, drop in rows:
            with self.subTest(row=name):
                self.fresh()
                if overrides is None:
                    # 基点の 2 つの綴りが同じ（端末の綴りが仮想マシンの綴りと同じ。分かれた形の想定と違う）
                    overrides = {"base_host": self.pending["base_vm"]}
                self.hook_canary(drop=drop, **overrides)
                self.seen()
                self.append_copy(self.open_line())
                self.assert_not_opened(self.check(), "shape_mismatch")

    def test_vm_os_follows_the_profile(self):
        with mock.patch.object(dispatch, "_uname", return_value="Darwin"):
            self.prepared()
        self.assert_not_opened(self.check(), "shape_mismatch")

    def test_open_line_is_required(self):
        self.start()
        self.hook_canary()
        self.seen()
        env = self.check()
        self.assert_not_opened(env, "open_line")
        self.assertIn(dispatch.SPLIT_DETAIL_MESSAGES["open_line"], env["display"])
        # 読み直しの待ち（200 ミリ秒おきに 2 秒）
        self.assertEqual((len(self.sleeps), round(sum(self.sleeps), 6)), (10, 2.0))

    def test_open_line_must_match(self):
        run_rest = "canary check --run %s --nonce %s"
        rows = [
            ("code", lambda: self.append_copy(self.line("allow.form.B03", run_rest % (RUN, self.nonce)))),
            ("command", lambda: self.append_copy(self.line("allow.open", run_rest % (OTHER_RUN, self.nonce)))),
            ("old", lambda: self.append_copy(self.open_line(delta=-(surface.HOOK_LINE_TTL_S + 5) - 0.5))),
            ("future", lambda: self.append_copy(self.open_line(delta=7.5))),
            ("partial", lambda: self.append_copy(raw=jsonio.canonical_bytes(self.open_line()))),
        ]
        for name, make in rows:
            with self.subTest(row=name):
                self.fresh()
                self.hook_canary()
                self.seen()
                make()
                self.assert_not_opened(self.check(), "open_line")
                # 確かめられなかった写しは空にしない（窓を開いていない）
                self.assertTrue(os.path.exists(paths.hook_log_path(self.deps, SID)))

    def test_open_line_appears_late(self):
        self.start()
        self.hook_canary()
        self.seen()
        self.on_sleep = lambda count: self.append_copy(self.open_line(delta=0)) if count == 4 else None
        env = self.check()
        self.assertEqual(env["data"]["hook"], "confirmed", env)
        self.assertEqual(len(self.sleeps), 4)

    def test_copy_size_limit(self):
        self.prepared()
        with mock.patch.object(surface, "HOOK_COPY_MAX_BYTES", 16):
            self.assert_not_opened(self.check(), "open_line")

    def test_canary_record_appears_late(self):
        self.start()
        self.seen()
        self.append_copy(self.open_line())
        self.on_sleep = lambda count: self.hook_canary() if count == 2 else None
        self.assertEqual(self.check()["data"]["hook"], "confirmed")

    def test_canary_seen_counts_this_run(self):
        self.prepared()
        self.seen(root="b" * 64, run=OTHER_RUN)
        self.assertEqual(self.check()["data"]["hook"], "confirmed")
        self.fresh()
        self.hook_canary()
        self.seen()
        self.seen(root="b" * 64)
        self.append_copy(self.open_line())
        env = self.check()
        state = self.assert_not_opened(env, "copies")
        self.assertIn(dispatch.COPIES_MESSAGE, env["display"])
        self.assertEqual(state["surface"]["reason"], "copies")

    def test_fail_marks_are_copied(self):
        self.start()
        self.write_json(paths.canary_fail_path(self.deps, SID), {"schema": "bb.canary-fail/1", "run_id": RUN, "mark": "entry_shape", "at": self.iso()})
        self.write_json(paths.canary_fail_path(self.deps, "other-session"),
                        {"schema": "bb.canary-fail/1", "run_id": OTHER_RUN, "mark": "digest", "at": self.iso()})
        env = self.check()
        state = self.assert_not_opened(env, "no_record")
        self.assertEqual(state["hook"]["mark"], "entry_shape")
        self.assertIn(dispatch.CANARY_FAIL_MESSAGES["entry_shape"], env["display"])
        self.assertNotIn(dispatch.CANARY_FAIL_MESSAGES["digest"], env["display"])

    def test_side_and_tool(self):
        for overrides, detail in (({"tool_name": "Bash"}, "side_base"), ({"tool_name": "mcp__other__bash"}, "tool_unknown")):
            with self.subTest(overrides=overrides):
                self.fresh()
                self.hook_canary(**overrides)
                self.seen()
                self.append_copy(self.open_line())
                env = self.check()
                self.assert_not_opened(env, detail)
                self.assertIn(dispatch.DETAIL_MESSAGES[detail], env["display"])

    def test_vm_shell_without_work_base(self):
        env = dispatch.session_start(self.deps, "audit", RUN, self.interp)
        self.nonce = env["data"]["canary"]["nonce"]
        self.pending = dict(window.read_pending(self.deps, self.nonce)[0], base_vm=safe_io.to_slash(paths.home_base(self.deps)), plugin_digest="d" * 64)
        self.clock.advance(1)
        self.hook_canary()
        env = self.check()
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "side_base"))
        # LD-120 の (3) の補い 2: 基点が home の実行（CLI の B03）の不合格にも、原因の例の 1 行と incident.md への案内を出す
        self.assertIn(dispatch.SPLIT_CAUSE_MESSAGE, env["display"])
        self.assertIn(dispatch.SIDE_BASE_MESSAGE, env["display"])

    def test_unreadable_tables(self):
        self.prepared()
        with mock.patch.object(surface, "load_profiles", side_effect=surface.SurfaceError("x")):
            env = self.check()
        self.assert_not_opened(env, "surface_table")
        self.assertIn(dispatch.SURFACE_TABLE_MESSAGE, env["display"])

    def test_steps_before(self):
        self.prepared()
        window.update_state(self.deps, RUN, steps_started=["B05"])
        env = self.check()
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "steps_before"))
        self.assertTrue(os.path.exists(paths.hook_log_path(self.deps, SID)))

    def test_version_line(self):
        observed = split_profiles_with(("cowork", "topology", "split", "observed"))
        for version, shown in (("2.1.400", True), ("2.1.317", False), (None, False)):
            with self.subTest(version=version):
                self.fresh()
                self.hook_canary(client_version=version)
                self.seen()
                self.append_copy(self.open_line())
                with mock.patch.object(surface, "load_profiles", return_value=observed):
                    env = self.check()
                self.assertEqual(env["data"]["hook"], "confirmed", env)
                self.assertEqual(env["display"], [dispatch.VERSION_MESSAGE % ("2.1.400", "2.1.317")] if shown else [])
        # 観測の版が無い面の表（分かれた形を有効にした実物の写しの cowork）では比べない
        self.fresh()
        self.hook_canary(client_version="2.1.400")
        self.seen()
        self.append_copy(self.open_line())
        self.assertEqual(self.check()["display"], [])


class WindowLines(SplitSessionBase):
    """分かれた形で窓を開いた実行の B04〜B30（12 の 3.4.4 の 7）"""

    def setUp(self):
        SplitSessionBase.setUp(self)
        self.prepared()
        self.assertEqual(self.check()["data"]["hook"], "confirmed")
        self.opened_at = jsonio.parse_iso_utc(window.load_state(self.deps, RUN)["hook"]["at"])
        self.calls = []
        patcher = mock.patch.object(dispatch, "module_main", return_value=self.handler)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.clock.advance(1)
        self.sleeps[:] = []

    def handler(self, argv, deps):
        self.calls.append(list(argv))
        return 0

    def run_b05(self):
        out = io.StringIO()
        code = dispatch.main(["preflight", "run", "--run", RUN], deps=self.deps, out=out, interp=self.interp)
        lines = out.getvalue().splitlines()
        return code, (json.loads(lines[0]) if lines else None)

    def b05_line(self, **kwargs):
        return self.line("allow.form.B05", "preflight run --run " + RUN, **kwargs)

    def assert_stopped(self, code, env):
        self.assertEqual(code, 10)
        self.assertEqual((env["stop"]["code"], env["display"][0], env["data"]), ("HOOK_NOT_CONFIRMED", dispatch.HOOK_LINE_MESSAGE, {"window": "hook_line"}))
        self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "session end --run " + RUN)
        self.assertEqual(self.calls, [])
        state = window.load_state(self.deps, RUN)
        # 止めた記録を残し、窓の状態は confirmed のまま（窓の外の扱いにすると、続く段が照らしを通らずに動くため）
        self.assertEqual((state["hook"]["status"], state["hook"]["detail"]), ("confirmed", "hook_line"))

    def test_line_is_used_once(self):
        line = self.b05_line()
        self.append_copy(line)
        code, env = self.run_b05()
        self.assertEqual((code, env, self.calls), (0, None, [["preflight", "run", "--run", RUN]]))
        state = window.load_state(self.deps, RUN)
        self.assertEqual(state["hook_lines_used"], [{"command_sha256": line["command_sha256"], "at": line["at"], "tool_use_id": "toolu_9"}])
        self.assertIn("B05", state["steps_started"])
        self.calls[:] = []
        self.assert_stopped(*self.run_b05())

    def test_missing_line_waits_then_stops(self):
        self.assert_stopped(*self.run_b05())
        self.assertEqual(len(self.sleeps), 10)

    def test_line_appears_late(self):
        self.on_sleep = lambda count: self.append_copy(self.b05_line(delta=0)) if count == 5 else None
        code, _env = self.run_b05()
        self.assertEqual((code, len(self.calls)), (0, 1))

    def test_time_bounds(self):
        # 今 −（60 秒 + 幅）より後・今 + 幅より前（窓の確認の時刻の境は外して確かめる）
        ttl = surface.HOOK_LINE_TTL_S + 5
        for delta, ok in ((-ttl + 0.5, True), (-ttl - 0.5, False), (4.5, True), (7.5, False)):
            with self.subTest(delta=delta):
                self.calls[:] = []
                state = window.load_state(self.deps, RUN)
                state["hook"]["detail"] = None
                state["hook"]["at"] = jsonio.iso_utc(self.clock.now() - timedelta(seconds=3600))
                window.save_state(self.deps, RUN, state)
                safe_io.remove_file(paths.hook_log_path(self.deps, SID), self.roots)
                self.append_copy(self.b05_line(delta=delta))
                code, env = self.run_b05()
                if ok:
                    self.assertEqual((code, len(self.calls)), (0, 1))
                else:
                    self.assert_stopped(code, env)

    def test_line_before_the_window(self):
        # 窓の確認の時刻 − 幅より前の行は使わない（窓の前に書かれた行）
        before = (self.opened_at - self.clock.now()).total_seconds() - 5.5
        self.append_copy(self.b05_line(delta=before))
        self.assert_stopped(*self.run_b05())

    def test_wrong_code_command_and_size(self):
        self.append_copy(self.line("allow.form.B06", "preflight run --run " + RUN))
        self.append_copy(self.line("allow.form.B05", "preflight run --run " + OTHER_RUN))
        self.assert_stopped(*self.run_b05())
        self.append_copy(self.b05_line())
        with mock.patch.object(surface, "HOOK_COPY_MAX_BYTES", 32):
            self.assert_stopped(*self.run_b05())

    def test_partial_line_is_not_used(self):
        self.append_copy(raw=jsonio.canonical_bytes(self.b05_line()))
        self.assert_stopped(*self.run_b05())

    def test_same_topology_is_not_checked(self):
        state = window.load_state(self.deps, RUN)
        state["surface"]["topology"] = "same"
        window.save_state(self.deps, RUN, state)
        code, _env = self.run_b05()
        self.assertEqual((code, len(self.calls), self.sleeps), (0, 1, []))


class SplitDisabled(SplitSessionBase):
    """LD-129 の (3): 0.1.0 の実物の面の表（cowork の enabled が偽）では、分かれた形を止める。B01 の --base work は作業フォルダの
    確かめより前に、B03 の仮想マシンのシェルは窓を開かずに、どちらも SURFACE_UNSUPPORTED（細目 split）。その実行の B04〜B30 も止める"""

    def setUp(self):
        SplitSessionBase.setUp(self)
        self.real = profiles_with()
        self.assertFalse(self.real.split_enabled())
        self.calls = []

    def use_real_table(self):
        patcher = mock.patch.object(surface, "load_profiles", return_value=self.real)
        patcher.start()
        self.addCleanup(patcher.stop)

    def handler(self, argv, deps):
        self.calls.append(list(argv))
        return 0

    def test_b01_base_work_is_stopped(self):
        self.use_real_table()
        # W の問題があっても、作業フォルダの確かめより前に止める
        with open(os.path.join(self.w, "notes.txt"), "w", encoding="utf-8") as handle:
            handle.write("x\n")
        with self.assertRaises(BBError) as caught:
            dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind="work")
        error = caught.exception
        self.assertEqual((error.exit_code, error.message, error.reasons), (10, dispatch.UNSUPPORTED_MESSAGES["split"], ["SURFACE_UNSUPPORTED"]))
        self.assertEqual((error.stop["code"], error.stop["detail"]), ("SURFACE_UNSUPPORTED", "split"))
        self.assertFalse(os.path.exists(paths.venv_json_path(self.deps, RUN)))
        self.assertEqual(safe_io.listdir(paths.pending_dir(self.deps)), [])
        out = io.StringIO()
        code = dispatch.main(["session", "start", "--mode", "audit", "--base", "work", "--run", RUN], deps=self.deps, out=out, interp=self.interp)
        env = json.loads(out.getvalue())
        self.assertEqual((code, env["stop"]["detail"], env["reasons"]), (10, "split", ["SURFACE_UNSUPPORTED"]))
        self.assertEqual(env["display"][0], dispatch.UNSUPPORTED_MESSAGES["split"])
        # 面の表を読めないときも止める（止める向き）。CLI の B01 は印によらない
        with mock.patch.object(surface, "load_profiles", side_effect=surface.SurfaceError("x")):
            with self.assertRaises(BBError) as caught:
                dispatch.session_start(self.deps, "audit", RUN, self.interp, base_kind="work")
            self.assertEqual(caught.exception.exit_code, 10)
        os.remove(os.path.join(self.w, "notes.txt"))
        self.assertEqual(dispatch.session_start(self.deps, "audit", RUN, self.interp)["exit"], 0)

    def test_b03_vm_shell_is_stopped_and_later_steps_too(self):
        # 分かれた形の B01 は有効にした表で済ませ（0.2.0 の形の pending）、B03 を実物の表で判定する
        self.prepared()
        self.use_real_table()
        env = self.check()
        self.assertEqual((env["exit"], env["stop"]["code"], env["stop"]["detail"], env["reasons"]), (10, "SURFACE_UNSUPPORTED", "split", ["SURFACE_UNSUPPORTED"]))
        self.assertEqual(env["stop"]["impact"], dispatch.UNSUPPORTED_IMPACT)
        self.assertEqual(env["display"][0], dispatch.UNSUPPORTED_MESSAGES["split"])
        self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "session end --run " + RUN)
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "surface_unsupported"))
        # 窓を開かない・封印を置かない・判定の記録の写しを空にしない・pending を消す
        self.assertEqual(window.read_window(self.deps, SID)[1], window.STATUS_MISSING)
        self.assertFalse(window.is_sealed(self.deps, SID))
        self.assertTrue(os.path.exists(paths.hook_log_path(self.deps, SID)))
        self.assertEqual(window.read_pending(self.deps, self.nonce)[1], window.STATUS_MISSING)
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["hook"]["status"], state["hook"]["detail"]), ("not_confirmed", "surface_unsupported"))
        self.assertEqual((state["surface"]["name"], state["surface"]["reason"], state["surface"]["side"]), ("unknown", "disabled", "vm"))
        self.assertEqual(schema.validate(state, schema.STATE), [])
        # その実行の B04〜B30 は段を起動せずに止める（B31 は通す）
        with mock.patch.object(dispatch, "module_main", return_value=self.handler):
            for argv in (["args", "validate", "--run", RUN, "--inbox", "a.json"], ["preflight", "run", "--run", RUN], ["tree", "verify", "--run", RUN]):
                with self.subTest(argv=argv):
                    out = io.StringIO()
                    code = dispatch.main(argv, deps=self.deps, out=out, interp=self.interp)
                    stopped = json.loads(out.getvalue())
                    self.assertEqual((code, stopped["stop"]["code"], stopped["stop"]["detail"], stopped["data"]), (10, "SURFACE_UNSUPPORTED", "split", {"surface": "unsupported"}))
                    self.assertEqual(stopped["display"][0], dispatch.UNSUPPORTED_RUN_MESSAGE)
        self.assertEqual(self.calls, [])
        # 起動しなかった段は steps_started にも足さない
        self.assertEqual(window.load_state(self.deps, RUN).get("steps_started"), [])
        out = io.StringIO()
        self.assertEqual(dispatch.main(["session", "end", "--run", RUN], deps=self.deps, out=out, interp=self.interp), 0)


if __name__ == "__main__":
    unittest.main()
