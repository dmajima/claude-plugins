# 錨のあるセッション（分かれた形）の python の段の試験（hooks/guard.py の decide_window・decide_answer。12-desktop-cowork-design の
# 2.4・3.3・3.4.4・3.5・5.1・LD-114・LD-117 の (2)・LD-125・N1・INV-S6）
# - 窓の前（端末の窓の写しも封印も無い）: 開く形（B03）に完全一致するときだけ、端末の封印 → 端末の窓の写し → allow.open の行（正本と
#   W の写し）の順に書いて通す。錨の ENTRY を含むほかの命令は deny.pre_open。開く段が終わらないときは止める
# - 窓の中（端末の窓の写しが期限の内）: 側の縛り（端末のシェルは deny.side）・鍵の一覧・ENTRY は錨の綴りと完全一致・--run・B26 を止める・
#   B31 と B32 は写しを消す・許可した bb.sh の命令は写しを延ばす・綴りの側（vm）の POSIX の規則・Write の境目の置き換え
# - 封印のモード（写しが無く封印がある）と、錨を読めないとき
# - W の窓の印・封印・判定の記録の写しは判定に使わない（INV-S6）。判定の記録は端末の正本と W の写しに同じ行
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import shutil
import tempfile
import unittest
from datetime import timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import split_support as ss  # noqa: E402
from core import askbind, jsonio, paths, safe_io, schema, surface, window  # noqa: E402
from core.deps import Deps  # noqa: E402
from hooks import guard  # noqa: E402

RUN = "r20261129T000000Z-1a2b3c4d"
RUN2 = "r20261129T000000Z-99999999"
SID = "5b82308b-4773-4dea-9424-e47e5e450d22"
NONCE = "0123456789abcdef0123456789abcdef"
# ドライブ文字の綴りは試験のデータにそのまま書かずに組み立てる
DRIVE = "C" + ":"
B = chr(92)
ROOT = DRIVE + "/plug"
QUESTIONS = [{"question": "q1", "header": "h", "options": [{"label": "a", "description": "d"}, {"label": "b", "description": "d"}], "multiSelect": False}]


class AnchoredBase(unittest.TestCase):
    def setUp(self):
        self.tree = ss.SplitTree()
        self.addCleanup(self.tree.close)
        self.tree.make_base()
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bb-splitw-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home", ".claude", ".local", "plugins", "bug-bounty")
        self.clock = ss.FakeClock()
        self.deps = Deps(now=self.clock.now, monotonic=self.clock.monotonic, local_tz=timezone.utc, home_base=self.home, env={})
        self.roots = paths.roots(self.deps)
        safe_io.ensure_dir(paths.session_dir(self.deps, SID), self.roots)
        self.allow = guard.load_allowlist()
        self.entry = self.tree.entry()
        self.anchor = self.write_anchor()

    def bound_python(self, run_id=RUN):
        """M-1: hookrun/<run>/.venv の決まった場所（Windows は Scripts/python.exe、POSIX は bin/python）の偽の python と pyvenv.cfg を作り、
        錨の python・pyvenv_cfg の綴りを返す"""
        venv = paths.hookrun_venv_dir(self.deps, run_id)
        folder = os.path.join(venv, "Scripts" if os.name == "nt" else "bin")
        os.makedirs(folder, exist_ok=True)
        python = os.path.join(folder, "python.exe" if os.name == "nt" else "python")
        for path, text in ((python, ""), (os.path.join(venv, "pyvenv.cfg"), "home = x\n")):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        return safe_io.to_slash(python), safe_io.to_slash(os.path.join(venv, "pyvenv.cfg"))

    def write_anchor(self, **overrides):
        python, cfg = self.bound_python()
        anchor = {
            "schema": "bb.split/1",
            "session_id": SID,
            "run_id": RUN,
            "nonce_sha256": jsonio.sha256_hex(NONCE),
            "base": safe_io.to_slash(self.tree.base_host()),
            "base_real": safe_io.to_slash(os.path.realpath(self.tree.base_host())),
            "base_vm": self.tree.base_vm(),
            "file_view": "vm",
            "entry": self.entry,
            "python": python,
            "pyvenv_cfg": cfg,
            "pyvenv_cfg_sha256": "a" * 64,
            "plugin_root_sha256": surface.plugin_root_sha256(ROOT),
            "plugin_digest": "d" * 64,
            "client_version": None,
            "skip_paths": [safe_io.to_slash(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(self.tree.base_host())))))],
            "created_at": jsonio.iso_utc(self.clock.now()),
        }
        anchor.update(overrides)
        self.assertEqual(schema.validate(anchor, schema.ANCHOR), [])
        safe_io.write_json(paths.anchor_path(self.deps, SID), anchor, self.roots)
        return anchor

    def wdeps(self):
        return self.deps.replace(home_base=self.tree.base_host())

    def command(self, rest, entry=None):
        return 'bash "%s" %s' % (entry or self.entry, rest)

    def b03(self, nonce=NONCE, run=RUN):
        return self.command("canary check --run %s --nonce %s" % (run, nonce))

    def raw(self, tool, tool_input, tool_use_id="toolu_01", **extra):
        data = {"session_id": SID, "transcript_path": "t.jsonl", "cwd": self.tree.vm_root, "permission_mode": "default",
                "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "tool_use_id": tool_use_id}
        data.update(extra)
        return json.dumps(data, ensure_ascii=False).encode("utf-8")

    def decide(self, tool, tool_input, budget=None, **extra):
        return guard.decide_window(self.raw(tool, tool_input, **extra), SID, self.deps, ROOT, self.allow, budget)

    def shell(self, command, budget=None, **keys):
        tool_input = {"command": command}
        tool_input.update(keys)
        return self.decide("mcp__workspace__bash", tool_input, budget)

    def lines(self, deps=None):
        path = paths.hook_log_path(deps or self.deps, SID)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def raw_lines(self, deps):
        path = paths.hook_log_path(deps, SID)
        return open(path, encoding="utf-8").read() if os.path.exists(path) else ""

    def copy(self):
        path = paths.split_window_path(self.deps, SID)
        return safe_io.read_json(path) if os.path.exists(path) else None

    def open(self):
        decision = self.shell(self.b03())
        self.assertEqual((decision.exit_code, decision.code), (0, "allow.open"))
        return decision


class PreOpen(AnchoredBase):
    def test_exact_b03_opens(self):
        decision = self.open()
        self.assertEqual(decision.lines, [])
        seal, status = window.read_seal(self.deps, SID)
        self.assertEqual((status, seal["run_id"]), (window.STATUS_OK, RUN))
        copy = self.copy()
        self.assertEqual(schema.validate(copy, schema.SPLIT_WINDOW), [])
        now = self.clock.epoch()
        self.assertEqual((copy["run_id"], copy["created_epoch"], copy["expires_epoch"]), (RUN, now, now + window.WINDOW_IDLE_S))
        self.assertEqual(copy["anchor"], guard.anchor_summary(self.anchor))
        primary = self.lines()
        self.assertEqual([(line["code"], line["command_sha256"]) for line in primary], [("allow.open", jsonio.sha256_hex(self.b03()))])
        # W の写しに同じ行（bb.sh の B03 が自分の命令の SHA-256 で探す）。B03 が探す形（window.find_hook_line）でも見つかる
        self.assertEqual(self.raw_lines(self.wdeps()), self.raw_lines(self.deps))
        found = window.find_hook_line(window.read_hook_copy(self.wdeps(), SID, surface.HOOK_COPY_MAX_BYTES), "allow.open",
                                      jsonio.sha256_hex(self.b03()), self.clock.now() - ss.datetime.timedelta(seconds=5),
                                      self.clock.now() + ss.datetime.timedelta(seconds=5))
        self.assertIsNotNone(found)

    def test_other_shapes_are_stopped(self):
        rows = (
            ("double-space", self.command("canary check  --run %s --nonce %s" % (RUN, NONCE))),
            ("trailing", self.b03() + " "),
            ("other-nonce", self.b03(nonce="f" * 32)),
            ("other-run", self.b03(run=RUN2)),
            ("b05", self.command("preflight run --run %s" % RUN)),
            ("b02-again", self.command("canary fire --run %s --nonce %s" % (RUN, NONCE))),
            ("chained", self.b03() + " && rm -rf x"),
            ("in-quotes", "echo '%s'" % self.b03()),
        )
        for name, command in rows:
            with self.subTest(row=name):
                decision = self.shell(command)
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.pre_open"))
                self.assertIsNone(self.copy())
                self.assertFalse(window.is_sealed(self.deps, SID))
                self.assertEqual(self.lines()[-1]["code"], "deny.pre_open")

    def test_extra_keys_are_stopped(self):
        for keys in ({"description": "d"}, {"timeout": 1000}, {"x": self.entry}):
            with self.subTest(keys=sorted(keys)):
                decision = self.shell(self.b03(), **keys)
                self.assertEqual(decision.code, "deny.pre_open")
                self.assertIsNone(self.copy())

    def test_entry_elsewhere_in_input(self):
        # 錨の ENTRY が命令の外の欄にあるときも、開く形でなければ止める（入力のどこかに含む）
        self.assertEqual(self.decide("mcp__workspace__bash", {"command": "ls", "description": self.entry}).code, "deny.pre_open")

    def test_without_entry_passes(self):
        # 錨の ENTRY を含まない命令とほかの道具は、今の窓の前どおり通す（記録しない。別の綴りの bb.sh の B03 は bb.sh の側で止まる）
        rows = (
            ("mcp__workspace__bash", {"command": "ls -la"}),
            ("mcp__workspace__bash", {"command": self.b03().replace("/sessions/s/mnt", "/sessions//s/mnt")}),
            ("Bash", {"command": self.b03()}),
            ("Read", {"file_path": "/x"}),
            ("Edit", {"file_path": "/x"}),
        )
        for tool, tool_input in rows:
            with self.subTest(tool=tool, tool_input=tool_input):
                decision = self.decide(tool, tool_input)
                self.assertEqual((decision.exit_code, decision.code), (0, "pass.no_window"))
        self.assertEqual(self.lines(), [])
        self.assertIsNone(self.copy())

    def test_open_failures_stop(self):
        # 開く段が終わらない（窓の写しを O_EXCL で書けない・正本に許可の記録を書けない・予算を超えた）ときは止める
        real = safe_io.create_exclusive

        def no_copy(path, data, roots, mode=safe_io.FILE_MODE):
            if os.path.basename(path) == paths.SPLIT_WINDOW_NAME:
                return False
            return real(path, data, roots, mode)

        with mock.patch.object(safe_io, "create_exclusive", side_effect=no_copy):
            decision = self.shell(self.b03())
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.open"))
        self.assertIsNone(self.copy())
        # 封印は残る（以後は封印のモード）
        self.assertTrue(window.is_sealed(self.deps, SID))
        self.assertEqual(self.shell(self.b03()).code, "deny.sealed")

    def test_primary_log_failure_removes_copy(self):
        real = safe_io.append_jsonl

        def refuse(path, obj, roots):
            if paths.session_dir(self.deps, SID) in path:
                raise safe_io.SafeIOError("io", "書けない")
            return real(path, obj, roots)

        with mock.patch.object(safe_io, "append_jsonl", side_effect=refuse):
            decision = self.shell(self.b03())
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.open"))
        self.assertIsNone(self.copy())

    def test_over_budget(self):
        decision = self.shell(self.b03(), budget=guard.Budget(3, ss.FakeClock().monotonic))
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.deadline"))
        self.assertIsNone(self.copy())
        self.assertFalse(window.is_sealed(self.deps, SID))

    def test_w_moved_keeps_primary_only(self):
        # 錨の base の今の実体パスが base_real と違う（W を動かした）ときは W に書かない（bb.sh の側の照らしで止まる）
        self.anchor = self.write_anchor(base_real=safe_io.to_slash(os.path.join(self.tmp, "elsewhere")))
        self.open()
        self.assertEqual(self.raw_lines(self.wdeps()), "")
        self.assertEqual(len(self.lines()), 1)


class InWindow(AnchoredBase):
    def setUp(self):
        AnchoredBase.setUp(self)
        self.open()

    def test_bb_forms(self):
        rows = (
            ("b05", self.command("preflight run --run %s" % RUN), {}, "allow.form.B05"),
            ("b05-description", self.command("preflight run --run %s" % RUN), {"description": "d"}, "deny.input_keys"),
            ("b05-cli-entry", self.command("preflight run --run %s" % RUN, entry=ROOT + "/references/scripts/entry/bb.sh"), {}, "deny.bash_form"),
            ("b05-other-run", self.command("preflight run --run %s" % RUN2), {}, "deny.other_run"),
            ("b26", self.command("probe run --run %s --plan-hash %s --nonce %s" % (RUN, "ab" * 32, NONCE)), {}, "deny.bash_form"),
            ("b02", self.command("canary fire --run %s --nonce %s" % (RUN, NONCE)), {}, "deny.canary"),
            ("b03", self.b03(), {}, "deny.bash_form"),
            ("plain", "ls", {}, "deny.bash_form"),
        )
        for name, command, keys, code in rows:
            with self.subTest(row=name):
                decision = self.shell(command, **keys)
                self.assertEqual(decision.code, code)
                self.assertEqual(decision.exit_code, 0 if code.startswith("allow.") else 2)
        self.assertIn("timeout", guard.REASONS["deny.probe_args"])

    def test_extends_copy(self):
        created = self.copy()["created_epoch"]
        self.clock.advance(1800)
        self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "allow.form.B05")
        copy = self.copy()
        self.assertEqual((copy["created_epoch"], copy["updated_epoch"], copy["expires_epoch"]), (created, self.clock.epoch(), self.clock.epoch() + window.WINDOW_IDLE_S))
        # 作成から 28,800 秒を超えて延ばさない（期限の内に延ばし続けても、作成 + 28,800 秒で止まる）
        while self.clock.epoch() + 3000 < created + window.WINDOW_MAX_S:
            self.clock.advance(3000)
            self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "allow.form.B05")
        self.assertEqual(self.copy()["expires_epoch"], created + window.WINDOW_MAX_S)
        self.clock.advance(created + window.WINDOW_MAX_S - self.clock.epoch() + 1)
        self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "deny.sealed")

    def test_close_and_end_remove_copy(self):
        for rest, code in (("window close --run %s" % RUN, "allow.close"), ("session end --run %s" % RUN, "allow.form.B31")):
            with self.subTest(rest=rest):
                if self.copy() is None:
                    # 試験のための作り直し（封印と閉じた印を消して開き直す。本来のセッションでは起きない）
                    safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
                    shutil.rmtree(guard.split_closed_path(self.deps, SID), ignore_errors=True)
                    self.open()
                self.assertFalse(guard.split_closed(self.deps, SID))
                decision = self.shell(self.command(rest))
                self.assertEqual((decision.exit_code, decision.code), (0, code))
                self.assertIsNone(self.copy())
                # L-6: 写しを消す前に閉じた印を置いた
                self.assertTrue(guard.split_closed(self.deps, SID))
                # 以後は端末の封印で封印のモード（B05 は止まる）
                self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "deny.sealed")

    def test_closed_mark(self):
        # L-6: 閉じた印が在れば、写しが在っても窓は閉じている（読む側）。延長は在る写しの置き換えだけで、印があれば書かず、消えた写しを
        # 作り直さない。封印が無くても、印があれば窓を開き直さない（deny.open）
        copy, status = guard.read_split_window(self.deps, SID, self.anchor)
        self.assertEqual(status, window.STATUS_OK)
        self.assertTrue(guard.extend_split_window(self.deps, SID, copy))
        safe_io.ensure_dir(guard.split_closed_path(self.deps, SID), self.roots)
        self.assertEqual(guard.read_split_window(self.deps, SID, self.anchor), (None, window.STATUS_MISSING))
        self.assertFalse(guard.extend_split_window(self.deps, SID, copy))
        shutil.rmtree(guard.split_closed_path(self.deps, SID))
        self.assertTrue(guard.remove_split_window(self.deps, SID, mark=False))
        self.assertFalse(guard.extend_split_window(self.deps, SID, copy))
        self.assertIsNone(self.copy())
        # 延長の書き込みと並んで閉じた（書いた後に印が現れた）: 書いた写しを消す
        self.open_copy_again(copy)
        real_write = safe_io.write_json

        def write_then_close(path, obj, roots, **kwargs):
            real_write(path, obj, roots, **kwargs)
            safe_io.ensure_dir(guard.split_closed_path(self.deps, SID), self.roots)

        with mock.patch.object(guard.safe_io, "write_json", side_effect=write_then_close):
            self.assertFalse(guard.extend_split_window(self.deps, SID, copy))
        self.assertIsNone(self.copy())
        safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
        decision = self.shell(self.b03())
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.open"))
        self.assertIsNone(self.copy())

    def open_copy_again(self, copy):
        safe_io.write_json(paths.split_window_path(self.deps, SID), copy, self.roots)

    def test_copy_removal_failure_stops(self):
        with mock.patch.object(guard, "remove_split_window", return_value=False):
            decision = self.shell(self.command("window close --run %s" % RUN))
        self.assertEqual((decision.exit_code, decision.code), (2, "deny.window_copy"))

    def test_side(self):
        # LD-114 の (3): 錨のあるセッションでは端末のシェルを止める（bb.sh が端末で動くと基点が食い違う）
        for tool in ("Bash", "PowerShell"):
            with self.subTest(tool=tool):
                decision = self.decide(tool, {"command": self.command("preflight run --run %s" % RUN)})
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.side"))

    def test_other_tools(self):
        rows = (
            ("Edit", {"file_path": "x"}, "deny.edit_family"),
            ("WebFetch", {"url": "x"}, "deny.not_allowed"),
            ("mcp__other__bash", {"command": "x"}, "deny.not_allowed"),
            ("Agent", {"subagent_type": "bug-bounty:static-reviewer", "run_in_background": False}, "allow.agent"),
            ("AskUserQuestion", {"questions": QUESTIONS}, "allow.ask"),
            ("AskUserQuestion", {"questions": QUESTIONS, "answers": {}}, "deny.ask_answers"),
            ("Skill", {"skill": "bug-bounty:audit-static"}, "allow.skill"),
            ("ToolSearch", {"query": "x"}, "allow.fast"),
        )
        for tool, tool_input, code in rows:
            with self.subTest(tool=tool, code=code):
                self.assertEqual(self.decide(tool, tool_input).code, code)

    def test_agent_background(self):
        # LD-131 の (1)（LD-130 の (1)(5) を改めた形）: 錨のある段（_decide_other）も、欄と subagent_type が許可の形のまま、
        # run_in_background が欄が無い・真偽値の false・文字列の "false" の Agent を通し、ほかの形を deny.agent_background で止める
        # （理由文は 2 行。判定の記録は端末の正本に残る）。鍵の一覧の外・subagent_type の違いは、run_in_background の形によらず
        # deny.agent（こちらを先に判定する）
        good = {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer", "run_in_background": False}
        missing = object()

        def with_value(value):
            tool_input = dict(good)
            if value is missing:
                del tool_input["run_in_background"]
            else:
                tool_input["run_in_background"] = value
            return tool_input

        for value in (False, "false", missing):
            with self.subTest(allowed="(欄が無い)" if value is missing else repr(value)):
                decision = self.decide("Agent", with_value(value))
                self.assertEqual((decision.exit_code, decision.code, decision.lines), (0, "allow.agent", []))
                self.assertEqual(self.lines()[-1]["code"], "allow.agent")
        for value in ("False", "FALSE", " false", "true", "", 0, 1, None, True):
            with self.subTest(run_in_background=repr(value)):
                decision = self.decide("Agent", with_value(value))
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent_background"))
                self.assertEqual(len(decision.lines), 2)
                self.assertEqual(decision.lines[0], guard.DENY_HEAD + guard.REASONS["deny.agent_background"] + guard.DENY_TAIL)
                self.assertIn("/control/" + SID + "/STOP", decision.lines[1])
                self.assertEqual(self.lines()[-1]["code"], "deny.agent_background")
        for name, tool_input in (
            ("extra-key", dict(good, run_in_background="false", isolation="worktree")),
            ("extra-key-no-background", {"description": "d", "prompt": "p", "subagent_type": "bug-bounty:static-reviewer", "isolation": "worktree"}),
            ("bad-subagent", dict(good, run_in_background="false", subagent_type="general-purpose")),
            ("bad-subagent-no-background", {"description": "d", "prompt": "p", "subagent_type": "general-purpose"}),
            ("no-subagent", {"description": "d", "prompt": "p", "run_in_background": True}),
        ):
            with self.subTest(order=name):
                decision = self.decide("Agent", tool_input)
                self.assertEqual((decision.exit_code, decision.code), (2, "deny.agent"))

    def test_view_rules(self):
        # 12 の 3.3.3: 綴りの側が vm なら、端末が Windows でも POSIX の規則（/sessions/… は止めない・/net・~・区切り 2 つは止める）
        vm = self.tree.vm_root
        rows = (
            ("Read", {"file_path": vm + "/target/a.py"}, "allow.fast"),
            ("Read", {"file_path": "//host/share/a"}, "deny.network_path"),
            ("Read", {"file_path": "/net/host/a"}, "deny.network_path"),
            ("Read", {"file_path": "/NET/host/a"}, "deny.network_path"),
            ("Read", {"file_path": "~/.ssh/id_rsa"}, "deny.network_path"),
            ("Grep", {"pattern": "x", "path": vm + "/target"}, "allow.fast"),
            ("Glob", {"pattern": "*/a", "path": "/"}, "deny.network_path"),
            ("Glob", {"pattern": "**/*.py", "path": vm + "/target"}, "allow.fast"),
        )
        for tool, tool_input, code in rows:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(self.decide(tool, tool_input).code, code)

    def test_agent_reads_are_stopped(self):
        # H-2（LD-131 の補い）: 錨のある段の端末の窓の写しには対象の実体パスが無い（INV-S6）ので、サブエージェント（入力の最上位に
        # agent_id）の Read・Grep・Glob は、W の中でも止める（deny.agent_read_scope。文字列の検査が先）。agent_id の無い呼び出しは今のまま
        vm = self.tree.vm_root
        agent = {"agent_id": "a329dd7b878100ed6", "agent_type": "bug-bounty:static-reviewer"}
        rows = (
            ("Read", {"file_path": vm + "/target/a.py"}, "deny.agent_read_scope"),
            ("Grep", {"pattern": "x", "path": vm + "/target"}, "deny.agent_read_scope"),
            ("Glob", {"pattern": "**/*.py", "path": vm + "/target"}, "deny.agent_read_scope"),
            ("Read", {"file_path": "/net/host/a"}, "deny.network_path"),
        )
        for tool, tool_input, code in rows:
            with self.subTest(tool=tool, tool_input=tool_input):
                decision = self.decide(tool, tool_input, **agent)
                self.assertEqual((decision.exit_code, decision.code), (2, code))
                self.assertEqual(len(decision.lines), 2)
                self.assertIn(guard.REASONS[code], decision.lines[0])
                if code == "deny.agent_read_scope":
                    self.assertEqual(self.decide(tool, tool_input).code, "allow.fast")
        self.assertEqual(self.decide("ToolSearch", {"query": "x"}, **agent).code, "allow.fast")
        self.assertEqual(self.lines()[-1]["code"], "allow.fast")

    def test_relative_values_use_vm_cwd(self):
        # 相対の値は、入力の cwd が W の仮想マシンの綴りの下のときだけ結んで解く（端末の綴りの cwd は使わない）
        self.assertEqual(self.decide("Read", {"file_path": "../target/a.py"}).code, "allow.fast")
        self.assertEqual(self.decide("Read", {"file_path": "../target/a.py"}, cwd=DRIVE + B + "Users" + B + "x" + B + "W").code, "deny.network_path")
        self.assertEqual(self.decide("Read", {"file_path": "../../../../net/h"}).code, "deny.network_path")

    def test_write_areas(self):
        vm_base = self.tree.base_vm()
        os.makedirs(os.path.join(self.tree.base_host(), "work", RUN, "inbox"))
        os.makedirs(os.path.join(self.tree.base_host(), "work", RUN, "workspace", "sub"))
        rows = (
            ("inbox", vm_base + "/work/%s/inbox/args.txt" % RUN, "allow.write"),
            ("workspace", vm_base + "/work/%s/workspace/sub/x.json" % RUN, "allow.write"),
            ("inbox-name", vm_base + "/work/%s/inbox/Bad Name.txt" % RUN, "deny.write_area"),
            ("other-run", vm_base + "/work/%s/inbox/args.txt" % RUN2, "deny.write_area"),
            ("sibling", vm_base + "-x/work/%s/inbox/args.txt" % RUN, "deny.write_area"),
            ("dotdot", vm_base + "/work/%s/inbox/../../../control/%s/split.json" % (RUN, SID), "deny.write_area"),
            ("double-slash", vm_base + "/work/%s//inbox/args.txt" % RUN, "deny.write_area"),
            ("host-spelling", safe_io.to_slash(self.tree.base_host()) + "/work/%s/inbox/args.txt" % RUN, "deny.write_area"),
            ("outside", "/sessions/s/mnt/other/x.txt", "deny.write_area"),
            ("target", self.tree.vm("target", "a.py"), "deny.write_area"),
        )
        for name, file_path, code in rows:
            with self.subTest(row=name):
                self.assertEqual(self.decide("Write", {"file_path": file_path, "content": ""}).code, code)

    def test_split_to_host(self):
        vm_base = self.tree.base_vm()
        host = safe_io.to_slash(self.tree.base_host())
        self.assertEqual(guard.split_to_host(vm_base, self.anchor), host)
        self.assertEqual(guard.split_to_host(vm_base + "/a/b", self.anchor), host + "/a/b")
        for bad in (vm_base + "-x/a", vm_base + "/a/../b", vm_base + "/a//b", vm_base + "/a\\b", vm_base[:-1], "", None):
            with self.subTest(bad=bad):
                self.assertIsNone(guard.split_to_host(bad, self.anchor))
        host_view = dict(self.anchor, file_view="host")
        self.assertEqual(guard.split_to_host(DRIVE + "/x/y", host_view), DRIVE + "/x/y")

    def test_w_records_do_not_matter(self):
        # INV-S6: W の窓の印・封印・判定の記録の写しが無い・壊れた・別の実行のものでも、判定は端末の窓の写しで決まる
        wd = self.wdeps()
        wroots = paths.roots(wd)
        safe_io.ensure_dir(paths.session_dir(wd, SID), wroots)
        for content in (b"{", b'{"schema":"bb.window/1","run_id":"%s"}\n' % RUN2.encode("ascii")):
            with self.subTest(content=content):
                safe_io.write_bytes(paths.window_path(wd, SID), content, wroots)
                safe_io.write_bytes(paths.seal_path(wd, SID), content, wroots)
                self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "allow.form.B05")
        safe_io.remove_file(paths.window_path(wd, SID), wroots)
        self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "allow.form.B05")

    def test_lines_go_to_both(self):
        self.shell(self.command("preflight run --run %s" % RUN))
        self.decide("Edit", {"file_path": "x"})
        self.assertEqual(self.raw_lines(self.wdeps()), self.raw_lines(self.deps))
        self.assertEqual([line["code"] for line in self.lines()], ["allow.open", "allow.form.B05", "deny.edit_family"])

    def test_expired_or_tampered_copy_is_sealed(self):
        for change in ("expired", "run", "future", "broken"):
            with self.subTest(change=change):
                copy = guard.split_window_record(SID, self.anchor, self.clock.epoch(), self.clock.epoch())
                if change == "expired":
                    copy["expires_epoch"] = self.clock.epoch() - 1
                elif change == "run":
                    copy["run_id"] = RUN2
                elif change == "future":
                    copy["created_epoch"] = self.clock.epoch() + 100
                if change == "broken":
                    safe_io.write_bytes(paths.split_window_path(self.deps, SID), b"{", self.roots)
                else:
                    safe_io.write_json(paths.split_window_path(self.deps, SID), copy, self.roots)
                self.assertEqual(self.shell(self.command("preflight run --run %s" % RUN)).code, "deny.sealed")

    def test_side_check_catches(self):
        # 側の縛りを外した本体では、端末のシェルが窓の中の判定に進む（この試験が誤りを捕まえることの確かめ）
        with mock.patch.object(guard.Allowlist, "shells", lambda self_, side: frozenset()):
            decision = self.decide("Bash", {"command": self.command("preflight run --run %s" % RUN)})
        self.assertNotEqual(decision.code, "deny.side")


class Sealed(AnchoredBase):
    def setUp(self):
        AnchoredBase.setUp(self)
        self.open()
        self.assertEqual(self.shell(self.command("window close --run %s" % RUN)).code, "allow.close")

    def test_rows(self):
        rows = (
            ("mcp__workspace__bash", {"command": self.command("session end --run %s" % RUN)}, "allow.sealed_end"),
            ("mcp__workspace__bash", {"command": self.command("session end --run %s" % RUN), "description": "d"}, "deny.sealed"),
            ("mcp__workspace__bash", {"command": self.command("session end --run %s" % RUN2)}, "deny.sealed"),
            ("mcp__workspace__bash", {"command": self.command("session end --run %s" % RUN, entry=ROOT + "/references/scripts/entry/bb.sh")}, "deny.sealed"),
            ("Bash", {"command": self.command("session end --run %s" % RUN)}, "deny.sealed"),
            ("mcp__workspace__bash", {"command": self.b03()}, "deny.sealed"),
            ("Read", {"file_path": self.tree.vm("a")}, "allow.sealed_fast"),
            ("Read", {"file_path": "/net/h/a"}, "deny.sealed"),
            ("AskUserQuestion", {"questions": QUESTIONS}, "allow.sealed_ask"),
            ("Write", {"file_path": self.tree.base_vm() + "/work/%s/inbox/a.txt" % RUN, "content": ""}, "deny.sealed"),
        )
        for tool, tool_input, code in rows:
            with self.subTest(tool=tool, code=code, tool_input=tool_input):
                self.assertEqual(self.decide(tool, tool_input).code, code)

    def test_agent_calls_are_stopped(self):
        # L-1（LD-131 の補い）: 錨のある段の封印のモードでも、サブエージェントの呼び出しは道具によらず封印の 2 行で止める（錨を読めない
        # ときも同じ）
        agent = {"agent_id": "a329dd7b878100ed6", "agent_type": "bug-bounty:static-reviewer"}
        rows = (
            ("Read", {"file_path": self.tree.vm("a")}),
            ("ToolSearch", {"query": "x"}),
            ("AskUserQuestion", {"questions": QUESTIONS}),
            ("mcp__workspace__bash", {"command": self.command("session end --run %s" % RUN)}),
        )
        for tool, tool_input in rows:
            with self.subTest(tool=tool):
                decision = self.decide(tool, tool_input, **agent)
                self.assertEqual((decision.exit_code, decision.code, decision.lines), (2, "deny.sealed", list(guard.SEAL_LINES)))
        safe_io.write_bytes(paths.anchor_path(self.deps, SID), b"{", self.roots)
        self.assertEqual(self.decide("Read", {"file_path": "x"}, **agent).code, "deny.sealed")
        self.assertEqual(self.decide("Read", {"file_path": "x"}).code, "allow.sealed_fast")

    def test_broken_anchor(self):
        # 錨を読めないときは封印のモード（B31 も通さない）
        safe_io.write_bytes(paths.anchor_path(self.deps, SID), b"{", self.roots)
        self.assertEqual(self.shell(self.command("session end --run %s" % RUN)).code, "deny.sealed")
        self.assertEqual(self.decide("Read", {"file_path": "x"}).code, "allow.sealed_fast")
        # 封印が無くても、錨を読めなければ封印のモードの規則で判定する（開く段に進まない）
        safe_io.remove_file(paths.seal_path(self.deps, SID), self.roots)
        self.assertEqual(self.shell(self.b03()).code, "deny.sealed")

    def test_anchor_python_must_be_bound(self):
        # M-1（LD-128 の (2)）: 錨の python・pyvenv_cfg が、ホーム側の基点の hookrun/<錨の run>/.venv の決まった場所でなければ、錨を
        # 読めないものとして扱う（封印のモード。B31 も通さず、開く段に進まない）
        python, cfg = self.bound_python()
        windows = os.name == "nt"
        other_venv = paths.hookrun_venv_dir(self.deps, RUN2)
        os.makedirs(os.path.join(other_venv, "Scripts" if windows else "bin"))
        w_python = safe_io.to_slash(os.path.join(self.tree.base_host(), "python.exe"))
        rows = (
            ("in-w", {"python": w_python}),
            ("other-run", {"python": safe_io.to_slash(os.path.join(other_venv, "Scripts" if windows else "bin", "python.exe" if windows else "python"))}),
            ("other-name", {"python": python[: -len(os.path.basename(python))] + "pythonw.exe"}),
            ("cfg-elsewhere", {"pyvenv_cfg": safe_io.to_slash(os.path.join(self.tree.base_host(), "pyvenv.cfg"))}),
            ("dotdot", {"python": python.replace("/.venv/", "/.venv/../.venv/x/../")}),
        )
        for name, override in rows:
            with self.subTest(row=name):
                self.write_anchor(**override)
                self.assertEqual(guard.read_anchor(self.deps, SID)[1], window.STATUS_INVALID)
                self.assertEqual(self.shell(self.command("session end --run %s" % RUN)).code, "deny.sealed")
        # 決まった場所なら読める（Windows は大文字小文字の違いを同じとみなす）
        self.write_anchor(python=python.upper() if windows else python, pyvenv_cfg=cfg)
        self.assertEqual(guard.read_anchor(self.deps, SID)[1], window.STATUS_OK)
        # 決まった場所のフォルダ・python が無い・python がフォルダなら読めない
        shutil.rmtree(os.path.dirname(python))
        self.assertEqual(guard.read_anchor(self.deps, SID)[1], window.STATUS_INVALID)
        os.makedirs(python)
        if windows:
            self.assertEqual(guard.read_anchor(self.deps, SID)[1], window.STATUS_INVALID)

    def test_anchor_venv_junction_is_refused(self):
        # M-1: .venv・Scripts がリンク（Windows は権限なしで作れるジャンクション）なら、決まった場所の綴りでも読めない
        if os.name != "nt":
            self.skipTest("ジャンクションは Windows だけ（リンクは POSIX の試験で確かめる）")
        import _winapi
        python, _cfg = self.bound_python()
        venv = paths.hookrun_venv_dir(self.deps, RUN)
        real = os.path.join(self.tmp, "elsewhere-venv")
        shutil.move(venv, real)
        _winapi.CreateJunction(real, venv)
        self.addCleanup(lambda: os.path.isdir(venv) and os.rmdir(venv))
        self.write_anchor(python=python)
        self.assertEqual(guard.read_anchor(self.deps, SID)[1], window.STATUS_INVALID)


class Answers(AnchoredBase):
    def post(self, tool_input):
        raw = self.raw("AskUserQuestion", tool_input, hook_event_name="PostToolUse")
        return guard.decide_answer(raw, SID, self.deps)

    def test_records_into_w(self):
        self.open()
        self.assertEqual(self.decide("AskUserQuestion", {"questions": QUESTIONS}).code, "allow.ask")
        decision = self.post({"questions": QUESTIONS, "answers": {"q1": "a"}})
        self.assertEqual((decision.exit_code, decision.code), (0, "post.recorded"))
        self.assertIsNotNone(askbind.read_record(self.wdeps(), SID, "toolu_01"))
        self.assertIsNone(askbind.read_record(self.deps, SID, "toolu_01"))
        self.assertEqual(self.lines()[-1]["code"], "post.recorded")
        self.assertEqual(self.raw_lines(self.wdeps()), self.raw_lines(self.deps))

    def test_needs_open_copy_and_primary_line(self):
        # 端末の窓の写しが無ければ記録しない。allow.ask は端末の正本で確かめる（W の写しにだけある行は使わない。INV-S6）
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": {"q1": "a"}}).code, "post.no_window")
        self.open()
        line = guard.hook_record(self.deps, "AskUserQuestion", guard.Decision(0, "allow.ask"), None, "toolu_01")
        wd = self.wdeps()
        safe_io.append_jsonl(paths.hook_log_path(wd, SID), line, paths.roots(wd))
        self.assertEqual(self.post({"questions": QUESTIONS, "answers": {"q1": "a"}}).code, "post.no_pre")
        self.assertIsNone(askbind.read_record(wd, SID, "toolu_01"))


if __name__ == "__main__":
    unittest.main()
