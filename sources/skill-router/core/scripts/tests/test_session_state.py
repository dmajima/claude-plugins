"""Unit tests for ``session_state``.

Run from the repository root::

    # PY is the absolute path to the Python executable in workspace/.venv.
    "$PY" -I -B -X utf8 sources/skill-router/core/scripts/tests/test_session_state.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

_LIB = Path(__file__).resolve().parent.parent / "routing"
sys.path.insert(0, str(_LIB))

import session_state  # noqa: E402


class MaskSecretsTests(unittest.TestCase):
    """Cover every regex in :data:`session_state._SECRET_TOKEN` and :data:`session_state._PRIVATE_KEY_BLOCK`.

    Diagnostic skill names and the in-memory mention check use these masks.
    """

    def _masked(self, text: str) -> str:
        return session_state.mask_secrets(text)

    def test_empty_passthrough(self) -> None:
        self.assertEqual(self._masked(""), "")
        self.assertIsNone(self._masked(None))

    def test_openai_sk_token(self) -> None:
        token = "sk-" + "abcdefghijklmnop1234"
        masked = self._masked("use " + token)
        self.assertNotIn(token, masked)
        self.assertEqual("use ***", masked)

    def test_github_pat(self) -> None:
        token = "ghp_" + "AbcdefghijklmnopqrstuvwxyzABCDEF12"
        masked = self._masked(token + " next")
        self.assertNotIn(token, masked)
        self.assertTrue("***" in masked)

    def test_slack_xoxb(self) -> None:
        masked = self._masked("xoxb-" + "1234567890-abcdefghij")
        self.assertNotIn("xoxb-" + "1234567890-abcdefghij", masked)

    def test_aws_access_key(self) -> None:
        masked = self._masked("creds: AKIA" + "IOSFODNN7EXAMPLE here")
        self.assertNotIn("AKIA" + "IOSFODNN7EXAMPLE", masked)

    def test_google_api_key(self) -> None:
        # AIza + 35 chars
        key = "AIza" + ("X" * 35)
        masked = self._masked(f"key={key};")
        self.assertNotIn(key, masked)

    def test_gitlab_pat(self) -> None:
        token = "glpat-" + "AbcdefghijklmnopqrstuvWX"
        masked = self._masked("token " + token + "!")
        # The "!" is not part of the pattern; the token itself must be masked.
        self.assertNotIn(token, masked)

    def test_jwt(self) -> None:
        jwt = "eyJhbGciOi." + "eyJzdWIi.SflKxw"
        masked = self._masked(f"Authorization: {jwt}")
        self.assertNotIn(jwt, masked)

    def test_bearer_header(self) -> None:
        masked = self._masked("Authorization: Bearer " + "abcdefghijklmnop1234")
        self.assertNotIn("abcdefghijklmnop1234", masked)

    def test_basic_header(self) -> None:
        payload = "QWxhZGRpbjpPcGVuU2VzYW1l"
        masked = self._masked("Authorization: Basic " + payload)
        # The base64 payload is masked; "Basic" (the keyword) may still appear.
        self.assertNotIn(payload, masked)

    def test_unrelated_prose_passes_through(self) -> None:
        original = "no secrets here, just prose"
        self.assertEqual(self._masked(original), original)

    def test_mask_removes_both_boundaries(self) -> None:
        self.assertEqual(self._masked("sk-" + "abcdefghijklmnop1234"), "***")
        self.assertEqual(self._masked("Bearer " + "abcdefghijklmnop"), "***")


    def test_decision_masks_indices_without_mutating_ranking(self) -> None:
        name = "github_pat_" + "sampleonly" * 3
        data = {"candidate": name, "alternatives": [name, "demo:normal"]}
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            session_state.append_route_decision(base, "demo", data)
            path = base / "sessions/demo/route_decisions.jsonl"
            row = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual("***", row["candidate"])
            self.assertEqual(["***", "demo:normal"], row["alternatives"])
            self.assertEqual(name, data["candidate"])
            self.assertEqual(name, data["alternatives"][0])


class IterTailTests(unittest.TestCase):
    def test_returns_last_n_lines(self) -> None:
        lines = ["a\n", "b\n", "c\n", "d\n", "e\n"]
        self.assertEqual(session_state._iter_tail(iter(lines), 3), ["c", "d", "e"])

    def test_n_larger_than_input(self) -> None:
        self.assertEqual(
            session_state._iter_tail(iter(["a\n", "b\n"]), 10), ["a", "b"]
        )

    def test_empty_input(self) -> None:
        self.assertEqual(session_state._iter_tail(iter([]), 5), [])

    def test_n_zero_returns_empty(self) -> None:
        # The loop pops back to size 0 because pop(0) runs whenever len > 0.
        self.assertEqual(session_state._iter_tail(iter(["a\n", "b\n"]), 0), [])


class TailRecentPromptsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.session_id = "sess-test"
        self.prompts_dir = self.base / "sessions" / self.session_id
        self.prompts_dir.mkdir(parents=True)
        self.context = self.prompts_dir / "context.jsonl"

    def test_missing_or_invalid_file_returns_empty(self) -> None:
        self.assertEqual(session_state.recent_context(self.base, "missing", 3), [])
        self.context.write_bytes(b"\xff")
        self.assertEqual(session_state.recent_context(self.base, self.session_id), [])

    def test_returns_last_n_valid_mentions_without_other_fields(self) -> None:
        ids = [session_state.mention_id(f"p:s{i}") for i in range(5)]
        rows = [json.dumps({"mentions": [key], "prompt": "discard"}) for key in ids]
        self.context.write_text("\n".join(rows), encoding="utf-8")
        self.assertEqual(session_state.recent_context(self.base, self.session_id, 0), [])
        self.assertEqual(session_state.recent_context(self.base, self.session_id, 3),
                         [{"mentions": [key]} for key in ids[-3:]])

    def test_invalid_lines_are_skipped(self) -> None:
        self.context.write_text('{"mentions":["not a hash"]}\n{\n{"mentions":[]}\n', encoding="utf-8")
        self.assertEqual(session_state.recent_context(self.base, self.session_id), [{"mentions": []}])


class ResolveSessionIdTests(unittest.TestCase):
    def test_dot_segments_and_reserved_names_never_become_session_directories(self) -> None:
        for sid in (".", "..", "session.", "con", "lpt1.log"):
            self.assertEqual(len(session_state.resolve_session_id({"session_id": sid})), 64)

    def test_explicit_session_id_preferred(self) -> None:
        sid = session_state.resolve_session_id(
            {"session_id": "my-sess", "transcript_path": "/x"}
        )
        self.assertEqual(sid, "my-sess")

    def test_transcript_path_hashed_when_session_missing(self) -> None:
        sid1 = session_state.resolve_session_id(
            {"transcript_path": "/path/to/transcript.jsonl"}
        )
        sid2 = session_state.resolve_session_id(
            {"transcript_path": "/path/to/transcript.jsonl"}
        )
        self.assertEqual(sid1, sid2)
        self.assertEqual(len(sid1), 64)  # sha256 hex

    def test_env_session_id_used_when_no_transcript(self) -> None:
        import os
        os.environ["CLAUDE_SESSION_ID"] = "env-sess"
        try:
            sid = session_state.resolve_session_id({})
        finally:
            del os.environ["CLAUDE_SESSION_ID"]
        self.assertEqual(sid, "env-sess")

    def test_synthetic_id_is_64_hex(self) -> None:
        # Strip env so the seeded fallback path runs.
        import os
        prev = os.environ.pop("CLAUDE_SESSION_ID", None)
        try:
            sid = session_state.resolve_session_id({})
        finally:
            if prev is not None:
                os.environ["CLAUDE_SESSION_ID"] = prev
        self.assertEqual(len(sid), 64)


class MentionTests(unittest.TestCase):
    def test_only_index_identifiers_persist(self) -> None:
        secret = "sk-" + "abcdefghijklmnop1234"
        skills = [{"qualified_name": "a:hello", "plugin": "a"},
                  {"qualified_name": "b:task", "plugin": "b"},
                  {"qualified_name": "unused:secret", "plugin": secret}]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            session_state.update_context(base, "sid", "a:hello " + secret, skills, 3)
            session_state.update_context(base, "sid", "b", skills, 3)
            expected = [{"mentions": [session_state.mention_id(name)]}
                        for name in ("a:hello", "b:task")]
            self.assertEqual(session_state.recent_context(base, "sid"), expected)
            body = (base / "sessions/sid/context.jsonl").read_text(encoding="utf-8")
            self.assertNotIn(secret, body)
            self.assertNotIn("hello", body)


class LeafSymlinkGuardTests(unittest.TestCase):
    """`<base>` 配下のリーフに置かれた symlink を追従しないこと。

    `<base>` はリポジトリ配下に解決されうるため、clone が仕込んだリンクを
    辿ると、追記・上書き・切り詰めの対象がリポジトリの指定した任意ファイルに
    なる。ディレクトリ鎖の検査だけでは防げない。
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name) / "base"
        self.base.mkdir(parents=True)
        self.outside = Path(self._tmp.name) / "outside.txt"
        self.outside.write_text("keep me", encoding="utf-8")

    def test_context_jsonl_does_not_follow_symlink(self) -> None:
        sessions = self.base / "sessions" / "sid"
        sessions.mkdir(parents=True)
        link = sessions / "context.jsonl"
        try:
            os.symlink(self.outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted")
        session_state.update_context(self.base, "sid", "hello", [], 3)
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "keep me")
        self.assertTrue(link.is_symlink())

    def test_history_needs_no_exclusion_but_refuses_tracked_storage(self) -> None:
        # The history holds hashes and scores only, so storage that Git does
        # not ignore is a state to report, not a reason to stop. A .gitignore
        # that is already there stays as it is.
        def git(*args):
            subprocess.run(["git", *args], cwd=self.base, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        git("init", "-q")
        marker = self.base / ".gitignore"
        for sid, body in enumerate(("*.tmp\n", "*\n!sessions/\n!sessions/**\n", "# *\n")):
            marker.write_text(body, encoding="utf-8")
            session_state.update_context(self.base, f"sid{sid}", "hello", [], 3)
            self.assertTrue((self.base / f"sessions/sid{sid}/context.jsonl").is_file(), repr(body))
            self.assertEqual(marker.read_text(encoding="utf-8"), body)
        marker.write_text("*\n", encoding="utf-8")
        git("add", "-f", ".gitignore")
        session_state.update_context(self.base, "tracked", "hello", [], 3)
        self.assertFalse((self.base / "sessions/tracked/context.jsonl").exists())

    def test_gitignore_is_rewritten_when_it_does_not_ignore(self) -> None:
        """空の .gitignore を同梱されても履歴が追跡対象にならないこと。"""
        (self.base / ".gitignore").write_text("", encoding="utf-8")
        session_state.session_dir(self.base, "sid")
        body = (self.base / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("*", body)


if __name__ == "__main__":
    unittest.main()
