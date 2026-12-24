# B01（session start）・B03（canary check）・B31（session end）の python の段の試験（3.2・3.4・4.1・5.8・5.9・5.12・SC-7）
# LD-129 の (2): B03 はフックの環境の入口の値（canary.json の hook_entrypoint）が面の表の cli と desktop-code の entrypoints に
# あるときだけ面を決める。ここの canary の記録は今の版のフックの形（tool_name・hook_entrypoint つき）で書き、入口の値が無い・
# 一覧に無い記録（古い形を含む）は EntrypointGate で確かめる
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

from core import BBError, envpolicy, fixedtext, jsonio, paths, reasons, registry, safe_io, schema, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from entry import dispatch  # noqa: E402
from test_entry_bbsh import BASH  # noqa: E402  （Git Bash か POSIX の bash の探し方は bb.sh の試験と同じ）

RUN = "r20261123T010203Z-1a2b3c4d"
CLI = os.path.join(_SCRIPTS, "entry", "cli.py")
# 残った封印の数え方の写しの元（B01 の数え方と表示の文を突き合わせる）
SEAL_SH = os.path.join(_SCRIPTS, "hooks", "seal.sh")
# write_canary の欄を除く印（古い形の記録を作る）
DROP = object()
TEXTS = fixedtext.FixedTexts({"FT-SC1": "最初の 1 行目", "FT-SC2": "最初の 2 行目", "FT-L": "提出前の確認"})
BOOK = reasons.ReasonBook(
    [{"code": "HOOK_NOT_CONFIRMED", "group": "environment", "order": 13, "stage": "item", "since": "0.1.0", "what": "w", "impact": None, "next": "n", "details": None},
     {"code": "SURFACE_UNSUPPORTED", "group": None, "order": None, "stage": "run", "since": "0.1.0", "what": "sw", "impact": "si", "next": "sn",
      "details": [{"id": "remote", "label": "r"}, {"id": "entrypoint", "label": "e"}]}]
)


def make_dir_link(target, link):
    """フォルダのリンクを作る（シンボリックリンク。作れない Windows は junction）。作れたら種類、作れなければ None"""
    try:
        os.symlink(target, link, target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError, AttributeError):
        pass
    if os.name == "nt":
        try:
            import _winapi
            _winapi.CreateJunction(target, link)
            return "junction"
        except (OSError, ImportError, AttributeError):
            return None
    return None


def remove_dir_link(link):
    """make_dir_link のリンクだけを外す（先の中身には触れない）"""
    try:
        os.unlink(link)
    except OSError:
        os.rmdir(link)


class Clock(object):
    def __init__(self, epoch=1795400000):
        self.t = float(epoch)

    def now(self):
        return datetime.fromtimestamp(self.t, timezone.utc)


class Tokens(object):
    def __init__(self):
        self.count = 0

    def __call__(self, nbytes):
        self.count += 1
        return ("%0" + str(nbytes * 2) + "x") % (0xABC000 + self.count)


class SessionBase(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-sess-"))
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "anaguma")
        self.clock = Clock()
        self.deps = Deps(now=self.clock.now, token_hex=Tokens(), local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        self.venv = os.path.join(paths.work_dir(self.deps, RUN), ".venv")
        os.makedirs(os.path.join(self.venv, "Scripts"))
        with open(os.path.join(self.venv, "pyvenv.cfg"), "w", encoding="utf-8") as handle:
            handle.write("home = C:/base\nversion = 3.9.0\n")
        self.python = os.path.join(self.venv, "Scripts", "python.exe")
        with open(self.python, "wb") as handle:
            handle.write(b"")
        self.interp = dispatch.Interp(self.python, self.venv, sys.base_prefix, None, "3.9.0", CLI)
        patches = [mock.patch.dict(fixedtext._CACHE, {"table": TEXTS}), mock.patch.dict(reasons._CACHE, {"book": BOOK})]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def start(self, mode="audit"):
        return dispatch.session_start(self.deps, mode, RUN, self.interp)

    def write_canary(self, nonce, sid="s1", **overrides):
        record = {
            "schema": "bb.canary/1",
            "run_id": RUN,
            "nonce_sha256": jsonio.sha256_hex(nonce),
            "session_id": sid,
            "permission_mode": "default",
            "agent_context": "main",
            "agent_id": None,
            "env_flags": "",
            "tool_use_id": "toolu_01",
            "observed_at": jsonio.iso_utc(self.clock.now()),
            "decision": "deny",
            # 今の版のフックが書く欄（LD-129 の (2): 入口の値の無い記録は止まるので、CLI の対話のセッションの値を入れる）
            "tool_name": "Bash",
            "hook_entrypoint": "cli",
            "hook_attended": "1",
        }
        record.update(overrides)
        for key in [key for key, value in overrides.items() if value is DROP]:
            record.pop(key)
        safe_io.ensure_dir(paths.session_dir(self.deps, sid), self.roots)
        safe_io.write_json(paths.canary_path(self.deps, sid), record, self.roots)


class SessionStart(SessionBase):
    def test_audit_first_time(self):
        env = self.start()
        self.assertEqual((env["exit"], env["ok"], env["cmd"], env["run_id"]), (0, True, "session start", RUN))
        data = env["data"]
        entry = data["entry"]
        self.assertTrue(entry.endswith("/entry/bb.sh"))
        for ch in ('"', "\\", "$", "`"):
            self.assertNotIn(ch, entry)
        self.assertTrue(safe_io.same_path(entry, os.path.join(_SCRIPTS, "entry", "bb.sh")))
        venv_json = safe_io.read_json(paths.venv_json_path(self.deps, RUN))
        self.assertEqual(schema.validate(venv_json, schema.VENV), [])
        self.assertEqual(venv_json["python"], safe_io.to_slash(self.python))
        with open(os.path.join(self.venv, "pyvenv.cfg"), "rb") as handle:
            self.assertEqual(venv_json["pyvenv_cfg_sha256"], jsonio.sha256_hex(handle.read()))
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["mode"], state["steps"][0]["cmd"], state["hook"]), ("audit", "session start", None))
        for folder in (paths.inbox_dir, paths.workspace_dir, paths.packets_dir, paths.tmp_dir):
            self.assertTrue(safe_io.is_dir_nofollow(folder(self.deps, RUN)))
        nonce = data["canary"]["nonce"]
        self.assertEqual(window.read_pending(self.deps, nonce)[1], window.STATUS_OK)
        commands = [step["command"] for step in env["next"]]
        self.assertEqual(
            commands,
            ['bash "%s" canary fire --run %s --nonce %s' % (entry, RUN, nonce), 'bash "%s" canary check --run %s --nonce %s' % (entry, RUN, nonce)],
        )
        for command, form_id in zip(commands, ("B02", "B03")):
            rest = command.split('" ', 1)[1]
            self.assertTrue(dispatch.match_form(rest.split(" "), dict(dispatch.REST_FORMS)[form_id]) is not None)
        self.assertEqual(env["display"], ["最初の 1 行目", "最初の 2 行目"])

    def test_no_intro_after_first_target(self):
        target = os.path.join(self.tmp, "target")
        os.makedirs(target)
        key = paths.target_key(target)
        registry.ensure_target(self.deps, key, target, "self", None, paths.home_base(self.deps), "home", paths.target_dir(paths.home_base(self.deps), target, key))
        self.assertEqual(self.start()["display"], [])

    def test_refresh_and_selftest(self):
        env = self.start("refresh")
        self.assertIsNone(env["data"]["canary"])
        self.assertEqual([step["command"].split('" ', 1)[1] for step in env["next"]], ["refresh scan --run " + RUN])
        self.assertEqual(env["display"], [])
        self.assertEqual(safe_io.listdir(paths.pending_dir(self.deps)), [])

    def test_stop_file_blocks_start(self):
        safe_io.ensure_dir(paths.control_dir(self.deps), self.roots)
        safe_io.write_bytes(paths.global_stop_path(self.deps), b"", self.roots)
        with self.assertRaises(BBError) as caught:
            self.start("audit")
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertEqual(self.start("selftest")["exit"], 0)

    def test_home_mismatch_is_13(self):
        self.interp.prefix = os.path.join(self.tmp, "other", ".venv")
        with self.assertRaises(BBError) as caught:
            self.start()
        self.assertEqual(caught.exception.exit_code, 13)
        self.assertFalse(os.path.exists(paths.venv_json_path(self.deps, RUN)))

    def test_missing_work_is_13(self):
        shutil.rmtree(paths.work_dir(self.deps, RUN))
        with self.assertRaises(BBError) as caught:
            self.start()
        self.assertEqual(caught.exception.exit_code, 13)

    def test_sweep_and_leftover(self):
        other = "r20261122T000000Z-00000000"
        os.makedirs(paths.work_dir(self.deps, other))
        stale_nonce = window.issue_pending(self.deps, other, "C:/p/entry/bb.sh")
        self.clock.t += window.PENDING_TTL_S + 1
        env = self.start()
        self.assertEqual(env["data"]["swept"], {"windows": 0, "pendings": 1})
        self.assertEqual(env["data"]["leftover_work"], 1)
        self.assertEqual(window.read_pending(self.deps, stale_nonce)[1], window.STATUS_MISSING)
        self.assertTrue(any("残った作業フォルダが 1 件" in line for line in env["display"]))


class LeftoverSeals(SessionBase):
    """B01 の表示の、ほかのセッションの残った封印の件数と外し方の案内（seal.sh の起動の知らせと同じ数え方。session_id とパスは出さない）。
    数えないのは、診断区間の印がある・続きのセッションの封印の carried_from が指す（/clear の前）・封印を置いてから 8 時間の内・会話の記録の
    更新が 8 時間の内のセッション（開いたままかもしれない）。リンクの先へは行かず、会話の記録を確かめられない（CLAUDE_CONFIG_DIR が使えない
    綴り・リンク）ときは数えない側に倒す"""

    OLD = dispatch.LEFTOVER_SEAL_RECENT_S + 600
    NEW = 600

    def sid(self, number):
        return "11111111-aaaa-4aaa-8aaa-%012d" % number

    def seal(self, number, age=OLD, carried_from=None, body=None):
        folder = os.path.join(paths.control_dir(self.deps), self.sid(number))
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "seal.json")
        record = {"created_at": "2026-11-21T00:00:00.000Z", "run_id": RUN, "schema": "bb.seal/1", "session_id": self.sid(number)}
        if carried_from is not None:
            record["carried_from"] = self.sid(carried_from)
        with open(path, "wb") as handle:
            handle.write(jsonio.jsonl_line(record) if body is None else body)
        self.age(path, age)
        return path

    def age(self, path, seconds):
        stamp = self.clock.t - seconds
        os.utime(path, (stamp, stamp))

    def log(self, number, age, root=None):
        """会話の記録（<ホーム>/.claude/projects/<フォルダ>/<sid>.jsonl。root を渡すとその下の projects）"""
        base = root or os.path.join(self.tmp, "home", ".claude")
        path = os.path.join(base, "projects", "C--work-project", self.sid(number) + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(b"{}\n")
        self.age(path, age)
        return path

    def line(self, count):
        return dispatch.LEFTOVER_SEALS_MESSAGE % count

    def test_no_seal_no_line(self):
        env = self.start()
        self.assertEqual(env["data"]["leftover_seals"], 0)
        self.assertFalse(any("ほかのセッションの封印" in line for line in env["display"]))

    def test_old_seal_is_counted_without_ids_or_paths(self):
        self.seal(1)
        env = self.start()
        self.assertEqual(env["data"]["leftover_seals"], 1)
        self.assertIn(self.line(1), env["display"])
        line = self.line(1)
        for hidden in (self.sid(1), self.tmp, safe_io.to_slash(self.tmp), "control", "seal.json"):
            self.assertNotIn(hidden, line)
        self.assertIn("references/ops/incident.md の 4 章の先頭", line)
        self.assertIn("Git Bash", line)
        # 封筒の秘匿の検査（report/mask の mask_text）を通しても変わらない（件数のほかに値を入れない固定の文）
        self.assertEqual(dispatch._load_sanitizer()(line), line)

    def test_rows(self):
        # 1: 数える（古い封印）・2: 診断区間の印がある・3: 続きのセッション 4 の封印の carried_from が指す（4 も古いので数える）・
        # 5: 封印を置いてから 8 時間の内・6: 会話の記録の更新が 8 時間の内・7: 会話の記録が古い（数える）・8: 封印の場所がフォルダ
        # （壊れた記録も数える）・9: 中の session_id が違う封印の carried_from は効かない（10 を数える）・11: 自分を指す carried_from は
        # 効かない（数える）・名前が session_id の形でないフォルダ: 封印は数え、会話の記録は見ず、その carried_from も効かない（12 を数える）
        # （seal.sh の seal_leftover_scan・seal_chain_scan・seal_talk_recent と同じ）
        self.seal(11, carried_from=11)
        odd = os.path.join(paths.control_dir(self.deps), "odd name")
        os.makedirs(odd)
        with open(os.path.join(odd, "seal.json"), "wb") as handle:
            handle.write(b'{"carried_from":"%s","session_id":"odd name"}\n' % self.sid(12).encode("ascii"))
        self.age(os.path.join(odd, "seal.json"), self.OLD)
        odd_log = os.path.join(self.tmp, "home", ".claude", "projects", "C--work-project", "odd name.jsonl")
        os.makedirs(os.path.dirname(odd_log), exist_ok=True)
        with open(odd_log, "wb") as handle:
            handle.write(b"{}\n")
        self.age(odd_log, self.NEW)
        self.seal(12)
        self.seal(1)
        self.seal(2)
        self.write_window_marker(2)
        self.seal(3)
        self.seal(4, carried_from=3)
        self.seal(5, age=self.NEW)
        self.seal(6)
        self.log(6, self.NEW)
        self.seal(7)
        self.log(7, self.OLD)
        folder = os.path.join(paths.control_dir(self.deps), self.sid(8), "seal.json")
        os.makedirs(folder)
        self.age(folder, self.OLD)
        self.seal(10)
        self.seal(9, body=b'{"carried_from":"%s","session_id":"someone-else"}\n' % self.sid(10).encode("ascii"))
        # 1・4・7・8・9・10・11・12・名前の形の違うフォルダの 9 件（2・3・5・6 は数えない）
        self.assertEqual(dispatch.leftover_seals(self.deps), 9)
        env = self.start()
        self.assertEqual((env["data"]["leftover_seals"], env["display"][-1]), (9, self.line(9)))

    def write_window_marker(self, number):
        """期限の内の診断区間の印（B01 の片づけ〔window.sweep〕が消さない形。壊れた・期限切れの印は片づけた後に数える）"""
        other = "r20261121T000000Z-0b0b0b0b"
        root = safe_io.to_slash(self.tmp)
        venv = {"python": root + "/venv/Scripts/python.exe", "pyvenv_cfg": root + "/venv/pyvenv.cfg", "pyvenv_cfg_sha256": "a" * 64}
        work = {name: safe_io.to_slash(os.path.join(self.tmp, "w", name)) for name in ("root", "inbox", "workspace")}
        capability = {"deny_effective": True, "permission_mode": "default", "agent_context": "main", "canary_at": None}
        window.create_window(self.deps, self.sid(number), other, "audit", venv, root + "/plugin/references/scripts/entry/bb.sh", work, capability)

    def test_broken_window_marker_is_swept_first(self):
        # B01 は、壊れた・期限切れの診断区間の印を片づけて（window.sweep）から数える（片づけた印は開いたままの手がかりにしない）
        self.seal(1)
        with open(os.path.join(paths.control_dir(self.deps), self.sid(1), "window.json"), "wb") as handle:
            handle.write(b"{}\n")
        self.assertEqual(dispatch.leftover_seals(self.deps), 0)
        env = self.start()
        self.assertEqual(env["data"]["leftover_seals"], 1)
        self.assertIn(self.line(1), env["display"])

    def test_claude_config_dir_logs(self):
        # CLAUDE_CONFIG_DIR がホームの下の絶対パスなら、その projects の会話の記録の更新も見る。値があっても使えない（相対・ネットワークや
        # 装置の場所の綴り・ホームの外）ときは、その場所に触れず、会話の記録を確かめられないので数えない（数えない側。空の値は無いのと同じ）
        self.seal(1)
        config = os.path.join(self.tmp, "home", "config-dir")
        self.log(1, self.NEW, root=config)
        self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        self.assertEqual(dispatch.leftover_seals(self.deps.replace(env={"CLAUDE_CONFIG_DIR": config})), 0)
        self.assertEqual(dispatch.leftover_seals(self.deps.replace(env={"CLAUDE_CONFIG_DIR": ""})), 1)
        self.log(1, self.OLD, root=config)
        self.assertEqual(dispatch.leftover_seals(self.deps.replace(env={"CLAUDE_CONFIG_DIR": config})), 1)
        self.assertEqual(dispatch.leftover_seals(self.deps.replace(env={"CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "home", "no-such-dir")})), 1)
        # ホームの外の場所は、会話の記録が新しくても見ない（確かめられないので数えない）
        outside = os.path.join(self.tmp, "config-outside")
        self.log(1, self.NEW, root=outside)
        self.assertEqual(dispatch.leftover_seals(self.deps.replace(env={"CLAUDE_CONFIG_DIR": outside})), 0)
        real_listdir = os.listdir

        def no_touch(path):
            spelled = os.fspath(path).replace("\\", "/")
            self.assertFalse(spelled.startswith("//"), spelled)
            self.assertNotIn("config-outside", spelled)
            return real_listdir(path)

        for value in ("config-dir", "\\\\nohost.invalid\\share\\cfg", "//nohost.invalid/share/cfg", "\\\\?\\UNC\\nohost.invalid\\share", outside):
            with self.subTest(value=value):
                deps = self.deps.replace(env={"CLAUDE_CONFIG_DIR": value})
                self.assertIsNone(dispatch._projects_dirs(deps))
                with mock.patch("os.listdir", side_effect=no_touch):
                    self.assertEqual(dispatch.leftover_seals(deps), 0)

    def test_config_dir_rules(self):
        # CLAUDE_CONFIG_DIR の値ごとの、会話の記録の projects を置く場所（None は確かめられない値で、その場所に触れずに数えない）。
        # 綴りの形・ホームの下・. と ..・途中のリンク（seal.sh の seal_config_root と同じ形の規則に、ホームの下と途中のリンクを足した規則）
        home = os.path.join(self.tmp, "home")
        slash = safe_io.to_slash(home)
        os.makedirs(os.path.join(home, "cfg", "deep"))
        with open(os.path.join(home, "plain"), "wb") as handle:
            handle.write(b"x")
        rows = [
            ("home_itself", home, slash),
            ("under_home", os.path.join(home, "cfg"), slash + "/cfg"),
            ("deeper", os.path.join(home, "cfg", "deep"), slash + "/cfg/deep"),
            ("missing_below", os.path.join(home, "cfg", "none", "x"), slash + "/cfg/none/x"),
            ("file_below", os.path.join(home, "plain", "x"), slash + "/plain/x"),
            ("doubled_and_trailing", slash + "//cfg//", slash + "/cfg"),
            ("outside", os.path.join(self.tmp, "elsewhere"), None),
            ("sibling_prefix", home + "2", None),
            ("dot", slash + "/./cfg", None),
            ("dotdot", slash + "/../home/cfg", None),
            ("relative", "cfg", None),
            ("network", "//nohost.invalid/share/cfg", None),
        ]
        # 大文字と小文字は ASCII の英字だけを変える（比べるときにそろえるのも ASCII の英字だけ）
        upper = "".join(ch.upper() if "a" <= ch <= "z" else ch for ch in slash)
        if os.name == "nt":
            drive, rest = os.path.splitdrive(home)
            rows += [
                ("backslashes", home + "\\cfg", slash + "/cfg"),
                ("other_case", drive.lower() + upper[len(drive):] + "\\CFG", slash + "/CFG"),
                ("msys_single_slash", "/" + drive[0].lower() + safe_io.to_slash(rest) + "/cfg", None),
                ("drive_relative", drive + "cfg", None),
                ("extended", "\\\\?\\" + home + "\\cfg", None),
            ]
        else:
            # \ は区切りでなく名前の文字（ホームの直後の \ はホームの外の名前）
            rows += [("net", "/net/nohost/home/cfg", None), ("backslash_in_a_name", slash + "/a\\b", slash + "/a\\b"),
                     ("backslash_after_home", slash + "\\cfg", None)]
            if sys.platform != "darwin":
                rows.append(("other_case", upper + "/cfg", None))
        for name, value, want in rows:
            with self.subTest(row=name):
                self.assertEqual(dispatch._config_root(home, value), want)
        # 途中のリンク（ホームの下のリンクのフォルダ。その先の場所には行かない）は確かめられない値
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "cfg"))
        if make_dir_link(elsewhere, os.path.join(home, "linked")) is None:
            self.skipTest("フォルダのリンクを作れない")
        for value in (os.path.join(home, "linked"), os.path.join(home, "linked", "cfg")):
            with self.subTest(row="link", value=value):
                self.assertIsNone(dispatch._config_root(home, value))
        os.makedirs(os.path.join(home, "cfg", "inner"))
        if make_dir_link(elsewhere, os.path.join(home, "cfg", "inner", "link")) is None:
            self.skipTest("フォルダのリンクを作れない")
        self.assertIsNone(dispatch._config_root(home, os.path.join(home, "cfg", "inner", "link", "x")))
        self.assertEqual(dispatch._config_root(home, os.path.join(home, "cfg", "inner")), slash + "/cfg/inner")

    def test_home_spelling_is_not_resolved(self):
        # 会話の記録は、ホーム側の基点の綴り（リンクを解かない）から求めたホームの .claude/projects で探す（~/.claude がリンクでも、
        # seal.sh の SEAL_HOME と同じ場所）
        real = os.path.join(self.tmp, "dotfiles-claude")
        os.makedirs(real)
        home = os.path.join(self.tmp, "home2")
        os.makedirs(home)
        if make_dir_link(real, os.path.join(home, ".claude")) is None:
            self.skipTest("フォルダのリンクを作れない")
        deps = self.deps.replace(home_base=os.path.join(home, ".claude", ".local", "plugins", "anaguma"))
        folder = os.path.join(paths.control_dir(deps), self.sid(1))
        os.makedirs(folder)
        seal = os.path.join(folder, "seal.json")
        with open(seal, "wb") as handle:
            handle.write(jsonio.jsonl_line({"created_at": "2026-11-21T00:00:00.000Z", "run_id": RUN, "schema": "bb.seal/1", "session_id": self.sid(1)}))
        self.age(seal, self.OLD)
        self.assertEqual(dispatch.leftover_seals(deps), 1)
        self.log(1, self.NEW, root=os.path.join(home, ".claude"))
        self.assertEqual(dispatch.leftover_seals(deps), 0)

    def test_links_are_not_followed(self):
        # リンクの先へは行かない。会話の記録の projects か、その下のフォルダか記録がリンク・projects がフォルダでない・記録が通常のファイルで
        # ない（確かめられない）なら、開いたままかもしれないので数えない。control の下のリンクのセッションのフォルダと封印は、中を見ずに数えない
        # 記録の物とリンクの先の時刻は古くする（たどって時刻を比べる形なら数えてしまう）
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(elsewhere)
        self.age(elsewhere, self.OLD)
        self.seal(1)
        project = os.path.dirname(self.log(2, self.OLD))
        projects = os.path.dirname(project)
        self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        with self.subTest(row="projects_is_a_link_or_a_file"):
            moved = projects + "-real"
            os.rename(projects, moved)
            if make_dir_link(moved, projects) is None:
                os.rename(moved, projects)
                self.skipTest("フォルダのリンクを作れない")
            self.assertIsNone(dispatch._log_folders(dispatch._projects_dirs(self.deps)))
            self.assertEqual(dispatch.leftover_seals(self.deps), 0)
            remove_dir_link(projects)
            with open(projects, "wb") as handle:
                handle.write(b"")
            self.assertEqual(dispatch.leftover_seals(self.deps), 0)
            os.remove(projects)
            os.rename(moved, projects)
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        with self.subTest(row="seal_is_a_link"):
            target = os.path.join(self.tmp, "seal-target")
            os.makedirs(target)
            self.age(target, self.OLD)
            os.makedirs(os.path.join(paths.control_dir(self.deps), self.sid(4)))
            if make_dir_link(target, os.path.join(paths.control_dir(self.deps), self.sid(4), "seal.json")) is None:
                self.skipTest("フォルダのリンクを作れない")
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        with self.subTest(row="log_is_a_folder"):
            os.makedirs(os.path.join(project, self.sid(1) + ".jsonl"))
            self.age(os.path.join(project, self.sid(1) + ".jsonl"), self.OLD)
            self.assertEqual(dispatch.leftover_seals(self.deps), 0)
            os.rmdir(os.path.join(project, self.sid(1) + ".jsonl"))
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        with self.subTest(row="log_is_a_link"):
            if make_dir_link(elsewhere, os.path.join(project, self.sid(1) + ".jsonl")) is None:
                self.skipTest("フォルダのリンクを作れない")
            self.assertEqual(dispatch.leftover_seals(self.deps), 0)
            remove_dir_link(os.path.join(project, self.sid(1) + ".jsonl"))
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        with self.subTest(row="project_is_a_link"):
            linked = os.path.join(os.path.dirname(project), "C--linked")
            if make_dir_link(elsewhere, linked) is None:
                self.skipTest("フォルダのリンクを作れない")
            self.assertIsNone(dispatch._log_folders(dispatch._projects_dirs(self.deps)))
            self.assertEqual(dispatch.leftover_seals(self.deps), 0)
            remove_dir_link(linked)
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)
        with self.subTest(row="session_folder_is_a_link"):
            target = os.path.join(self.tmp, "sealed-elsewhere")
            os.makedirs(target)
            with open(os.path.join(target, "seal.json"), "wb") as handle:
                handle.write(b"{}\n")
            self.age(os.path.join(target, "seal.json"), self.OLD)
            if make_dir_link(target, os.path.join(paths.control_dir(self.deps), self.sid(3))) is None:
                self.skipTest("フォルダのリンクを作れない")
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)

    def test_unreadable_projects_are_not_counted(self):
        # 会話の記録の場所（projects）を読めないときは、どのセッションの会話の記録も確かめられないので数えない（B01 は表示を足さずに開始を続ける）。
        # 名前が session_id の形でないフォルダの封印は、会話の記録を見ないので数える（seal.sh の seal_talk_roots・seal_talk_recent と同じ）
        self.log(1, self.OLD)
        self.seal(1)
        odd = os.path.join(paths.control_dir(self.deps), "odd name")
        os.makedirs(odd)
        with open(os.path.join(odd, "seal.json"), "wb") as handle:
            handle.write(b"{}\n")
        self.age(os.path.join(odd, "seal.json"), self.OLD)
        real_listdir = os.listdir

        def denied(path):
            if os.path.basename(os.path.normpath(os.fspath(path))) == "projects":
                raise PermissionError(13, "denied")
            return real_listdir(path)

        self.assertEqual(dispatch.leftover_seals(self.deps), 2)
        with mock.patch("os.listdir", side_effect=denied):
            self.assertIsNone(dispatch._log_folders(dispatch._projects_dirs(self.deps)))
            self.assertEqual(dispatch.leftover_seals(self.deps), 1)
            env = self.start()
        self.assertEqual((env["exit"], env["data"]["leftover_seals"], env["display"][-1]), (0, 1, self.line(1)))

    def test_same_rules_as_seal_sh(self):
        # 数え方の定数・正規表現と、表示の括弧の中の文と案内は、seal.sh の起動の知らせ（seal_leftover_scan・seal_leftover_notice）と同じ
        with open(SEAL_SH, encoding="utf-8") as handle:
            text = handle.read()

        def seal_value(name):
            found = re.search(r"^%s=(?:'([^']*)'|(\S+))$" % name, text, re.M)
            self.assertIsNotNone(found, name)
            return found.group(1) if found.group(1) is not None else found.group(2)

        self.assertEqual(int(seal_value("SEAL_RECENT_S")), dispatch.LEFTOVER_SEAL_RECENT_S)
        self.assertEqual(int(seal_value("SEAL_FILE_MAX")), dispatch._SEAL_READ_MAX)
        self.assertEqual(seal_value("SEAL_RE_SID_NAME"), dispatch._SID_NAME.pattern)
        self.assertEqual(seal_value("SEAL_RE_CARRIED"), dispatch._CARRIED_FROM.pattern)
        self.assertEqual(dispatch.LEFTOVER_SEAL_RECENT_S, 8 * 3600)
        notice = re.search(r'seal_message "ほかのセッションの封印が \$SEAL_LEFT 件残っています(（[^"]*?）)。(診断中か[^"]*?で) \$how"', text)
        self.assertIsNotNone(notice)
        ours = re.match(r"ほかのセッションの封印が %d 件残っています(（.*?）)。(診断中か.*?で)外せます（手順はプラグインの references/ops/incident\.md の "
                        r"4 章の先頭）$", dispatch.LEFTOVER_SEALS_MESSAGE)
        self.assertIsNotNone(ours)
        self.assertEqual(ours.groups(), notice.groups())
        self.assertIn("8 時間", ours.group(1))

    def seal_sh_count(self, config=None):
        """seal.sh の seal_leftover_scan（起動の知らせの数え方。自分の session_id は無い形）で、同じ制御面の記録を数えた件数。config は
        CLAUDE_CONFIG_DIR の値（None は無し）"""
        script = ('source "$1" --source-only || exit 3\nSEAL_BASE=$2\nSEAL_HOME=$3\nSEAL_SID=\nseal_leftover_scan\nseal_ref_drop\n'
                  'printf "%s\\n" "$SEAL_LEFT"\n')
        env = envpolicy.child_env()
        env["TMP"] = env["TEMP"] = tempfile.gettempdir()
        if config is not None:
            env["CLAUDE_CONFIG_DIR"] = config
        done = subprocess.run([BASH, "-c", script, "bash", safe_io.to_slash(SEAL_SH), safe_io.to_slash(paths.home_base(self.deps)),
                               safe_io.to_slash(os.path.join(self.tmp, "home"))],
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual([name for name in os.listdir(paths.home_base(self.deps)) if name.startswith(".seal-ref.")], [])
        return int(done.stdout.strip())

    def both_counts(self, config=None):
        """(seal.sh の件数, B01 の件数)"""
        deps = self.deps if config is None else self.deps.replace(env={"CLAUDE_CONFIG_DIR": config})
        return self.seal_sh_count(config), dispatch.leftover_seals(deps)

    @unittest.skipIf(BASH is None, "bash が見つからない")
    def test_counts_like_seal_sh(self):
        # 同じ制御面の記録を、seal.sh の seal_leftover_scan と B01 で数え、同じ件数になる（test_rows の行。時刻は今の時刻を使う）
        self.clock.t = time.time()
        self.test_rows()
        self.assertEqual(self.both_counts(), (9, 9))

    @unittest.skipIf(BASH is None, "bash が見つからない")
    def test_unsure_rows_like_seal_sh(self):
        # 確かめられない記録（リンク・通常のファイルでない会話の記録・使えない CLAUDE_CONFIG_DIR）も、seal.sh と B01 で同じ数え方（数えない側）
        self.clock.t = time.time()
        self.seal(1)
        self.seal(2)
        project = os.path.dirname(self.log(2, self.OLD))
        odd = os.path.join(paths.control_dir(self.deps), "odd name")
        os.makedirs(odd)
        with open(os.path.join(odd, "seal.json"), "wb") as handle:
            handle.write(b"{}\n")
        self.age(os.path.join(odd, "seal.json"), self.OLD)
        self.assertEqual(self.both_counts(), (3, 3))
        # 使えない CLAUDE_CONFIG_DIR（相対・ネットワークの場所・Windows の区切り 1 つで始まる綴り・Windows でない OS の /net）は、
        # session_id の形の名前の封印をどれも数えない（名前の形の違う封印だけ数える）
        unusable = ["config-dir", "//nohost.invalid/share/cfg"]
        if os.name == "nt":
            drive, rest = os.path.splitdrive(os.path.join(self.tmp, "home", "cfg"))
            unusable.append("/" + drive[0].lower() + safe_io.to_slash(rest))
        else:
            unusable.append("/net/nohost/home/cfg")
        for value in unusable:
            with self.subTest(config=value):
                self.assertEqual(self.both_counts(value), (1, 1))
        # ホームの外・ホームの後ろの . と ..・ホームから下の途中のリンクも、確かめられない値として同じに扱う（その場所の会話の記録が
        # 8 時間の内でも見ない）
        outside = os.path.join(self.tmp, "config-outside")
        self.log(1, self.NEW, root=outside)
        linked = os.path.join(self.tmp, "home", "cfg-linked")
        for name, value in (("outside", outside), ("dot", os.path.join(self.tmp, "home", ".", "cfg")),
                            ("dotdot", os.path.join(self.tmp, "home", "..", "home", "cfg"))):
            with self.subTest(config=name):
                self.assertEqual(self.both_counts(value), (1, 1))
        # 使える CLAUDE_CONFIG_DIR（ホームの下）の会話の記録も、同じく見る（1 の記録が 8 時間の内なので 1 を数えない）
        config = os.path.join(self.tmp, "home", "cfg")
        self.log(1, self.NEW, root=config)
        self.assertEqual(self.both_counts(config), (2, 2))
        self.assertEqual(self.both_counts(os.path.join(self.tmp, "home", "cfg", "")), (2, 2))
        # 同じ場所でも、ホームから下の途中にリンクがあれば確かめられない（リンクの先へ行かない）
        with self.subTest(config="link"):
            if make_dir_link(config, linked) is None:
                self.skipTest("フォルダのリンクを作れない")
            self.assertEqual(self.both_counts(linked), (1, 1))
            remove_dir_link(linked)
        # 行ごとに確かめられない記録を足していく（前の行の記録は残す）。リンクの先の時刻は古い
        self.seal(5)
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "seal.json"))
        self.age(os.path.join(elsewhere, "seal.json"), self.OLD)
        self.age(elsewhere, self.OLD)
        control = paths.control_dir(self.deps)
        rows = (
            ("log_is_a_folder", lambda: os.makedirs(os.path.join(project, self.sid(1) + ".jsonl")) or "folder", 3),
            ("log_is_a_link", lambda: make_dir_link(elsewhere, os.path.join(project, self.sid(5) + ".jsonl")), 2),
            ("session_folder_is_a_link", lambda: make_dir_link(elsewhere, os.path.join(control, self.sid(3))), 2),
            ("seal_is_a_link", lambda: (os.makedirs(os.path.join(control, self.sid(4))),
                                        make_dir_link(elsewhere, os.path.join(control, self.sid(4), "seal.json")))[-1], 2),
            ("project_is_a_link", lambda: make_dir_link(elsewhere, os.path.join(os.path.dirname(project), "C--linked")), 1),
        )
        for name, make, expected in rows:
            with self.subTest(row=name):
                if make() is None:
                    self.skipTest("フォルダのリンクを作れない")
                self.assertEqual(self.both_counts(), (expected, expected))

    def test_config_dir_is_read_only_here(self):
        # CLAUDE_CONFIG_DIR を読むのは、B01 の会話の記録の場所（_projects_dirs）だけ（envpolicy の注記の範囲）。python のほかの場所は名前を
        # 持たない（envpolicy の許可名のほかは、lint の表〔checks/〕と試験だけ）
        found = []
        for folder, dirs, files in os.walk(_SCRIPTS):
            dirs[:] = [name for name in dirs if name not in ("tests", "checks", "__pycache__")]
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    with open(path, encoding="utf-8") as handle:
                        if "CLAUDE_CONFIG_DIR" in handle.read():
                            found.append(safe_io.to_slash(os.path.relpath(path, _SCRIPTS)))
        self.assertEqual(sorted(found), ["core/envpolicy.py", "entry/dispatch.py"])
        with open(os.path.join(_SCRIPTS, "entry", "dispatch.py"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertEqual(text.count('envpolicy.get("CLAUDE_CONFIG_DIR"'), 1)
        body = text[text.index("\ndef _projects_dirs("):]
        body = body[: body.index("\ndef ", 1)]
        self.assertIn('envpolicy.get("CLAUDE_CONFIG_DIR", deps.env)', body)

    def test_selftest_does_not_count(self):
        # 自己試験の実行では数えない。参照資料の点検（refresh）の開始では、診断と同じく数えて出す
        self.seal(1)
        env = self.start("selftest")
        self.assertEqual(env["data"]["leftover_seals"], 0)
        self.assertNotIn(self.line(1), env["display"])
        env = self.start("refresh")
        self.assertEqual((env["data"]["leftover_seals"], env["display"]), (1, [self.line(1)]))

    def test_counting_failure_does_not_stop_the_start(self):
        self.seal(1)
        err = io.StringIO()
        with mock.patch.object(dispatch, "leftover_seals", side_effect=OSError("x")), mock.patch("sys.stderr", err):
            env = self.start()
        self.assertEqual((env["exit"], env["data"]["leftover_seals"]), (0, 0))
        self.assertIn("残った封印を数えられませんでした: OSError", err.getvalue())


class CanaryCheck(SessionBase):
    def setUp(self):
        SessionBase.setUp(self)
        self.env = self.start()
        self.nonce = self.env["data"]["canary"]["nonce"]
        self.clock.t += 1

    def test_no_record_is_not_confirmed(self):
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["exit"], 0)
        self.assertEqual(env["reasons"], ["HOOK_NOT_CONFIRMED"])
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "no_record"))
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["hook"]["status"], state["hook"]["detail"], state["session_id"]), ("not_confirmed", "no_record", None))
        self.assertEqual(window.read_pending(self.deps, self.nonce)[1], window.STATUS_MISSING)
        self.assertEqual(window.list_sessions(self.deps), [])

    def test_executed_canary(self):
        self.write_canary(self.nonce)
        safe_io.write_bytes(paths.canary_ran_path(self.deps, RUN), b"", self.roots)
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["data"]["detail"], "executed")
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))

    def test_confirmed_opens_window(self):
        self.write_canary(self.nonce, sid="sess-1", permission_mode="acceptEdits")
        env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual(env["reasons"], [])
        self.assertEqual((env["data"]["hook"], env["data"]["session_id"], env["data"]["permission_mode"]), ("confirmed", "sess-1", "acceptEdits"))
        win, status = window.read_window(self.deps, "sess-1")
        self.assertEqual(status, window.STATUS_OK)
        venv_json = safe_io.read_json(paths.venv_json_path(self.deps, RUN))
        self.assertEqual((win["python"], win["pyvenv_cfg_sha256"]), (venv_json["python"], venv_json["pyvenv_cfg_sha256"]))
        self.assertEqual(win["entry"], self.env["data"]["entry"])
        self.assertEqual(win["work"]["inbox"], self.env["data"]["inbox"])
        self.assertTrue(win["capability"]["deny_effective"])
        state = window.load_state(self.deps, RUN)
        self.assertEqual((state["session_id"], state["hook"]["status"]), ("sess-1", "confirmed"))
        self.assertEqual(window.read_pending(self.deps, self.nonce)[1], window.STATUS_MISSING)

    def test_unsafe_venv_path_is_not_confirmed(self):
        self.write_canary(self.nonce)
        record = safe_io.read_json(paths.venv_json_path(self.deps, RUN))
        with mock.patch.object(dispatch, "_venv_record", return_value=dict(record, python='C:/a"b/python.exe')):
            env = dispatch.canary_check(self.deps, RUN, self.nonce)
        self.assertEqual((env["data"]["hook"], env["data"]["detail"]), ("not_confirmed", "unsafe_paths"))
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))

    def test_main_prints_one_line(self):
        out = io.StringIO()
        code = dispatch.main(["canary", "check", "--run", RUN, "--nonce", self.nonce], deps=self.deps, out=out)
        lines = out.getvalue().splitlines()
        self.assertEqual((code, len(lines)), (0, 1))
        self.assertEqual(json.loads(lines[0])["reasons"], ["HOOK_NOT_CONFIRMED"])


class EntrypointGate(SessionBase):
    """LD-129 の (2): B03 は、フックの環境の入口の値が面の表の cli と desktop-code の entrypoints（実物では cli・sdk-cli・
    claude-desktop）にあるときだけ診断区間を始める。無い・一覧に無い値は、診断区間の無いまま診断を進めず、SURFACE_UNSUPPORTED（細目 entrypoint・
    終了コード 10・session end へ）で止め、その実行の B04〜B30 も止める（今までは cli として診断区間を始めていた）"""

    def setUp(self):
        SessionBase.setUp(self)
        self.calls = []
        with open(os.path.join(self.venv, "pyvenv.cfg"), "rb") as handle:
            self.cfg = handle.read()

    def fresh(self):
        """subTest ごとに、作業フォルダ・制御面・pending を作り直して B01 からやり直す（venv の偽物は setUp と同じ中身）"""
        for path in (paths.work_dir(self.deps, RUN), paths.control_dir(self.deps), paths.pending_dir(self.deps)):
            if os.path.isdir(path):
                shutil.rmtree(path)
        os.makedirs(os.path.join(self.venv, "Scripts"))
        with open(os.path.join(self.venv, "pyvenv.cfg"), "wb") as handle:
            handle.write(self.cfg)
        with open(self.python, "wb") as handle:
            handle.write(b"")
        nonce = self.start()["data"]["canary"]["nonce"]
        self.clock.t += 1
        return nonce

    def handler(self, argv, deps):
        self.calls.append(list(argv))
        return 0

    def test_listed_values_open_the_window(self):
        for value, name, provisional in (("cli", "cli", False), ("sdk-cli", "cli", False), ("claude-desktop", "desktop-code", True)):
            with self.subTest(value=value):
                nonce = self.fresh()
                self.write_canary(nonce, hook_entrypoint=value)
                env = dispatch.canary_check(self.deps, RUN, nonce)
                self.assertEqual((env["exit"], env["data"]["hook"], env["reasons"]), (0, "confirmed", []))
                surface_record = window.load_state(self.deps, RUN)["surface"]
                self.assertEqual((surface_record["name"], surface_record["provisional"], surface_record["entrypoint"]), (name, provisional, value))
                window.close_for_run(self.deps, RUN)

    def test_other_values_stop_the_run(self):
        rows = (
            ("missing", {"hook_entrypoint": None}, dispatch.UNSUPPORTED_ENTRY_NONE),
            ("legacy_record", {"tool_name": DROP, "hook_entrypoint": DROP, "hook_attended": DROP}, dispatch.UNSUPPORTED_ENTRY_NONE),
            ("unknown", {"hook_entrypoint": "claude-vscode"}, dispatch.UNSUPPORTED_ENTRY_SHOWN % "claude-vscode"),
            ("case", {"hook_entrypoint": "CLI"}, dispatch.UNSUPPORTED_ENTRY_SHOWN % "CLI"),
            ("powershell", {"tool_name": "PowerShell", "hook_entrypoint": "sdk-ts"}, dispatch.UNSUPPORTED_ENTRY_SHOWN % "sdk-ts"),
        )
        for row_id, overrides, shown in rows:
            with self.subTest(row=row_id):
                nonce = self.fresh()
                self.write_canary(nonce, sid="sess-1", **overrides)
                env = dispatch.canary_check(self.deps, RUN, nonce)
                self.assertEqual((env["exit"], env["stop"]["code"], env["stop"]["detail"], env["reasons"]), (10, "SURFACE_UNSUPPORTED", "entrypoint", ["SURFACE_UNSUPPORTED"]))
                self.assertEqual(env["stop"]["impact"], dispatch.UNSUPPORTED_IMPACT)
                self.assertEqual(env["display"][0], dispatch.UNSUPPORTED_MESSAGES["entrypoint"] % shown)
                self.assertEqual(env["display"][1:], reasons.display_lines(env["stop"]))
                self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "session end --run " + RUN)
                self.assertEqual((env["data"]["hook"], env["data"]["detail"], env["data"]["session_id"]), ("not_confirmed", "surface_unsupported", None))
                # 診断区間・封印を作らない。pending は消す
                self.assertEqual(window.read_window(self.deps, "sess-1")[1], window.STATUS_MISSING)
                self.assertFalse(window.is_sealed(self.deps, "sess-1"))
                self.assertEqual(window.read_pending(self.deps, nonce)[1], window.STATUS_MISSING)
                state = window.load_state(self.deps, RUN)
                self.assertEqual((state["hook"]["status"], state["hook"]["detail"], state["session_id"]), ("not_confirmed", "surface_unsupported", None))
                self.assertEqual((state["surface"]["name"], state["surface"]["reason"]), ("unknown", "entrypoint"))
                self.assertEqual(schema.validate(state, schema.STATE), [])

    def test_later_steps_are_stopped(self):
        nonce = self.fresh()
        self.write_canary(nonce, hook_entrypoint="claude-vscode")
        self.assertEqual(dispatch.canary_check(self.deps, RUN, nonce)["exit"], 10)
        with mock.patch.object(dispatch, "module_main", return_value=self.handler):
            for argv in (["args", "validate", "--run", RUN, "--inbox", "a.json"], ["preflight", "run", "--run", RUN], ["scope", "show", "--run", RUN],
                         ["probe", "run", "--run", RUN, "--plan-hash", "a" * 64, "--nonce", "b" * 32], ["tree", "verify", "--run", RUN]):
                with self.subTest(argv=argv):
                    out = io.StringIO()
                    code = dispatch.main(argv, deps=self.deps, out=out)
                    env = json.loads(out.getvalue())
                    self.assertEqual((code, env["stop"]["code"], env["stop"]["detail"], env["data"]), (10, "SURFACE_UNSUPPORTED", "entrypoint", {"surface": "unsupported"}))
                    self.assertEqual(env["display"][0], dispatch.UNSUPPORTED_RUN_MESSAGE)
                    self.assertEqual(env["next"][0]["command"].split('" ', 1)[1], "session end --run " + RUN)
            self.assertEqual(self.calls, [])
            # B31 は止めない（この実行は session end で終える）
            out = io.StringIO()
            self.assertEqual(dispatch.main(["session", "end", "--run", RUN], deps=self.deps, out=out), 0)
        self.assertEqual(window.load_state(self.deps, RUN)["steps"][-1]["cmd"], "session end")

    def test_steps_before_canary_still_run(self):
        # LD-94 の (3)（案 B）: B03 の前の B04〜B30 は今のまま動く（state の surface が無い）。B03 が止めた後だけ止める
        self.fresh()
        with mock.patch.object(dispatch, "module_main", return_value=self.handler):
            out = io.StringIO()
            self.assertEqual(dispatch.main(["preflight", "run", "--run", RUN], deps=self.deps, out=out), 0)
        self.assertEqual(self.calls, [["preflight", "run", "--run", RUN]])


class SessionEnd(SessionBase):
    def test_closes_and_shows_storage(self):
        env = self.start()
        nonce = env["data"]["canary"]["nonce"]
        self.clock.t += 1
        self.write_canary(nonce)
        dispatch.canary_check(self.deps, RUN, nonce)
        target = os.path.join(self.tmp, "customer-target")
        os.makedirs(target)
        key = paths.target_key(target)
        target_dir = paths.target_dir(paths.home_base(self.deps), target, key, customer_name="顧客")
        registry.ensure_target(self.deps, key, target, "customer", paths.customer_key("顧客"), paths.home_base(self.deps), "home", target_dir)
        window.update_state(self.deps, RUN, target_key=key, data_root=safe_io.to_slash(paths.home_base(self.deps)), data_root_kind="home")
        end = dispatch.session_end(self.deps, RUN)
        self.assertEqual((end["exit"], end["data"]["closed"]), (0, 1))
        # 診断区間を始めて封印を置いた実行は、最後に「新しいセッションで」の 1 行（LD-87）
        self.assertEqual(end["display"], ["診断の記録の保存先: " + safe_io.to_slash(target_dir), "提出前の確認", dispatch.SEALED_SESSION_MESSAGE])
        self.assertFalse(os.path.exists(paths.window_path(self.deps, "s1")))
        self.assertEqual(window.load_state(self.deps, RUN)["steps"][-1]["cmd"], "session end")

    def test_without_target(self):
        # 診断区間を始めなかった実行（canary の記録が無い）は封印が無いので、新しいセッションの行も出さない
        self.start()
        end = dispatch.session_end(self.deps, RUN)
        self.assertEqual((end["exit"], end["data"]["closed"], end["display"]), (0, 0, []))

    def test_sealed_line_only_while_sealed(self):
        # 診断区間を始めた実行でも、封印が手で外されていれば出さない（いまの状態を示す）。対象が無くても封印があれば出す
        env = self.start()
        nonce = env["data"]["canary"]["nonce"]
        self.clock.t += 1
        self.write_canary(nonce)
        self.assertEqual(dispatch.canary_check(self.deps, RUN, nonce)["data"]["hook"], "confirmed")
        self.assertTrue(window.is_sealed(self.deps, "s1"))
        state = window.load_state(self.deps, RUN)
        self.assertTrue(dispatch.sealed_by_run(self.deps, state))
        os.remove(paths.seal_path(self.deps, "s1"))
        self.assertFalse(dispatch.sealed_by_run(self.deps, state))
        window.create_seal(self.deps, "s1", RUN)
        end = dispatch.session_end(self.deps, RUN)
        self.assertEqual(end["display"], [dispatch.SEALED_SESSION_MESSAGE])
        # B31 の後も封印は残る（外すのは SessionEnd のフックと利用者の手動の操作）
        self.assertTrue(window.is_sealed(self.deps, "s1"))

    def test_sealed_by_run_rules(self):
        for state in (None, {}, {"hook": None}, {"hook": {"status": "not_confirmed"}, "session_id": "s1"}, {"hook": {"status": "confirmed"}, "session_id": None},
                      {"hook": {"status": "confirmed"}, "session_id": "a/b"}, {"hook": "confirmed", "session_id": "s1"}):
            with self.subTest(state=state):
                self.assertFalse(dispatch.sealed_by_run(self.deps, state))


if __name__ == "__main__":
    unittest.main()
