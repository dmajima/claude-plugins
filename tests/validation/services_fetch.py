"""Offline regressions for ailead. The target never imports a network client."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class RequestError(Exception):
    pass


class RequestTimeout(RequestError):
    pass


class ConnectionFailure(RequestError):
    pass


class HttpError(RequestError):
    def __init__(self, response):
        super().__init__("never-echo-request")
        self.response = response


CLIENT = SimpleNamespace(
    Response=Mock,
    exceptions=SimpleNamespace(RequestException=RequestError, HTTPError=HttpError,
                               Timeout=RequestTimeout, ConnectionError=ConnectionFailure),
)
PATH = Path(__file__).resolve().parents[2] / "plugins/connector/skills/ailead/references/scripts/fetch/fetch_share.py"
SPEC = importlib.util.spec_from_file_location("offline_ailead", PATH)
FETCH = importlib.util.module_from_spec(SPEC)
with patch.dict(sys.modules, {"requests": CLIENT}):
    SPEC.loader.exec_module(FETCH)

KEY = "never-echo-share"
URL = "https://dashboard.ailead.app/share/" + KEY
PAGE = '{"buildId":"never-echo-build"} "/_next/static/chunks/pages/share/%5Bkey%5D-X.js"'
OUTDATED = {"errors": [{"extensions": {"code": "CLIENT_CODE_OUT_OF_DATE"}}]}
BAD_REQUEST = {"errors": [{"message": "never-echo-body", "extensions": {"code": "BAD_REQUEST"}}]}


def response(payload=None, text="", status=200):
    if payload is not None:
        text = json.dumps(payload, ensure_ascii=False)
    item = Mock(content=text.encode("utf-8"), text=text, status_code=status,
                reason="never-echo-reason")
    item.iter_content.side_effect = lambda chunk_size: (item.content[i:i + chunk_size] for i in range(0, len(item.content), chunk_size))
    if status >= 400:
        item.raise_for_status.side_effect = HttpError(item)
    return item


class FetchTests(unittest.TestCase):
    def run_fetch(self, responses, pages=None, url=URL, success=False, existing=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        if existing:
            (self.directory / existing).write_text("preserve", encoding='utf-8')
        CLIENT.get = Mock(side_effect=pages if pages is not None else [response(text=PAGE)])
        CLIENT.post = Mock(side_effect=responses)
        output = io.StringIO()
        args = ["fetch_share.py", "--url", url, "--output", str(self.directory)]
        with patch.object(sys, "argv", args), redirect_stdout(output), redirect_stderr(output):
            if success:
                FETCH.main()
            else:
                with self.assertRaises(SystemExit) as err:
                    FETCH.main()
                self.assertEqual(err.exception.code, 1)
                self.assertEqual([p.name for p in self.directory.iterdir()], [existing] if existing else [])
                if existing:
                    self.assertEqual(self.read(existing), "preserve")
        log = output.getvalue()
        self.assertNotIn("never-ec", log)
        self.assertNotIn("Traceback", log)
        if url == URL:
            self.assertNotIn("https://", log)
        for request in CLIENT.get.call_args_list + CLIENT.post.call_args_list:
            self.assertFalse(request.kwargs["allow_redirects"])
            self.assertTrue(request.kwargs["stream"])
            self.assertIs(request.kwargs["hooks"]["response"], FETCH._reject_redirect)
        return log

    def read(self, name):
        return (self.directory / name).read_text(encoding='utf-8')

    def test_success_and_null_summary(self):
        for summary in [None, {"description": "概要", "topics": [{"title": "議題"}]}]:
            share = {
                "title": "never-echo-title", "duration": 60, "callSummary": summary,
                "transcripts": [
                    {"text": "後", "startTime": 0.5, "endTime": 1},
                    {"text": "前", "startTime": 0, "endTime": 0.5},
                ],
            }
            payload = {"data": {"externalShare": share}}
            self.run_fetch([response(payload)], success=True)
            self.assertEqual(json.loads(self.read("response.json")), payload)
            self.assertIn("前\n[00:00:30 - 00:01:00] Unknown: 後", self.read("transcript.txt"))
            self.assertIn("議題" if summary else "要約データなし", self.read("summary.md"))
            self.assertEqual(json.loads(self.read("metadata.json"))["topicCount"], int(bool(summary)))

    def test_retry_and_empty_transcript(self):
        chunk = 'externalShare/dataflow/query hash:"' + "a" * 64 + '"'
        log = self.run_fetch(
            [response(OUTDATED), response({"data": {"externalShare": {"transcripts": []}}})],
            [response(text=PAGE), response(text=chunk)], success=True,
        )
        self.assertEqual(CLIENT.post.call_count, 2)
        self.assertEqual(CLIENT.post.call_args.kwargs["json"]["extensions"]["operationHash"], "a" * 64)
        self.assertIn("セグメントが0件", log)

    def test_all_rejected_hashes_are_excluded_from_resend(self):
        known = ["a" * 64, "c" * 64]
        with patch.object(FETCH, "KNOWN_HASHES", known):
            for value in known:
                with self.subTest(first=value == known[0]):
                    chunk = f'externalShare/dataflow/query hash:"{value}"'
                    log = self.run_fetch(
                        [response(BAD_REQUEST, status=400), response(BAD_REQUEST)],
                        [response(text=PAGE), response(text=chunk)],
                    )
                    self.assertEqual(CLIENT.get.call_count, 2)
                    self.assertEqual(
                        [post.kwargs["json"]["extensions"]["operationHash"]
                         for post in CLIENT.post.call_args_list], known,
                    )
                    self.assertIn("already rejected", log)
                    for rejected in known:
                        self.assertNotIn(rejected[:8], log)

    def test_request_failures_stop_before_retry(self):
        invalid = response(text="never-echo-gateway", status=400)
        oversized = response(BAD_REQUEST, status=400)
        oversized.content = b"x" * (1_048_576 + 1)
        for failure, expected in [
            (invalid, "400 Client Error"),
            (oversized, "exceeds"),
            (response({"errors": []}, status=400), "400 Client Error"),
            (response(BAD_REQUEST, status=429), "429 Client Error"),
            (response(BAD_REQUEST, status=503), "503 Server Error"),
            (RequestTimeout("never-echo-timeout"), "Request timed out"),
            (ConnectionFailure("never-echo-connection"), "Failed to establish connection"),
        ]:
            with self.subTest(diagnostic=expected):
                log = self.run_fetch([failure])
                self.assertIn("ERROR: GraphQL query failed", log)
                self.assertIn(expected, log)
                self.assertNotIn("Known hashes failed", log)
                self.assertEqual((CLIENT.get.call_count, CLIENT.post.call_count), (1, 1))
        oversized.close.assert_called_once()

    def test_non_retry_graphql_error_keeps_unknown_code_private(self):
        payload = {"errors": [{"extensions": {"code": "never-echo-code"}}]}
        log = self.run_fetch([response(payload, status=400)])
        self.assertIn("ERROR: GraphQL returned errors", log)
        self.assertNotIn("Known hashes failed", log)
        self.assertEqual((CLIENT.get.call_count, CLIENT.post.call_count), (1, 1))

    def test_retry_failures_stop_without_output(self):
        chunk = 'externalShare/dataflow/query hash:"' + "b" * 64 + '"'
        for stage in ["chunk", "query"]:
            with self.subTest(stage=stage):
                failure = RequestTimeout("never-echo-timeout")
                posts = [response(BAD_REQUEST, status=400)]
                if stage == "query":
                    posts.append(failure)
                pages = [response(text=PAGE), response(text=chunk) if stage == "query" else failure]
                log = self.run_fetch(posts, pages)
                self.assertIn("Known hashes failed", log)
                self.assertIn("Failed to fetch JS chunk" if stage == "chunk" else "GraphQL query failed", log)
                self.assertEqual((CLIENT.get.call_count, CLIENT.post.call_count), (2, len(posts)))

    def test_reject_malformed_paths_before_network(self):
        for key in ("", " ", "..", ".", "foo/bar", "a%2Fb", "foo\\bar", "a\n", "a\tb", "%2e%2e"):
            with self.subTest(key=key):
                self.run_fetch([], url="https://dashboard.ailead.app/share/" + key)
                CLIENT.get.assert_not_called()
                CLIENT.post.assert_not_called()
        self.assertEqual(FETCH.extract_key(URL + "?from=demo#ref"), KEY)

    def test_unexpected_http_status_never_retries_or_publishes(self):
        for status in (201, 202, 206, 300, 304, 308):
            for body in [BAD_REQUEST, {"data": {"externalShare": {"duration": 20}}}]:
                with self.subTest(status=status, retry=body == BAD_REQUEST):
                    reply = response(body, status=status)
                    self.run_fetch([reply])
                    reply.close.assert_called_once()
                    reply.iter_content.assert_not_called()
                    self.assertEqual((CLIENT.get.call_count, CLIENT.post.call_count), (1, 1))

    def test_bounded_read_and_close_on_all_routes(self):
        def chunks(chunk_size):
            for _ in range(FETCH.MAX_RESPONSE_BYTES // chunk_size):
                yield b"x" * chunk_size
            yield b"!"
            self.fail("read past first oversized chunk")
        for stage in ("page", "query", "script"):
            with self.subTest(stage=stage):
                oversized = response()
                oversized.iter_content.side_effect = chunks
                pages = [oversized] if stage == "page" else [response(text=PAGE), oversized]
                replies = [oversized] if stage == "query" else [response(BAD_REQUEST, status=400)]
                self.assertIn("exceeds", self.run_fetch(replies, pages=pages))
                oversized.close.assert_called_once()
        aborted = response()
        aborted.iter_content.side_effect = RequestError("never-echo-read-error")
        self.run_fetch([aborted])
        aborted.close.assert_called_once()

    def test_deep_json_fails_without_traceback(self):
        for status in (200, 400):
            self.run_fetch([response(text="[" * 2000 + "]" * 2000, status=status)])
            CLIENT.post.assert_called_once()

    def test_private_outputs_and_topic_at_zero(self):
        url = "https://example.invalid/never-echo-hls"
        info = {"duration": 60, "hlsUrl": url, "callSummary": {"topics": [
            {"title": "開始", "dateTime": 0}, {"title": "不明"}]}}
        reply = response({"data": {"externalShare": info}})
        self.run_fetch([reply], success=True)
        self.assertIn("[00:00:00] 開始", self.read("summary.md"))
        self.assertIn("[--:--:--] 不明", self.read("summary.md"))
        self.assertEqual(json.loads(self.read("metadata.json"))["hlsUrl"], url)
        reply.close.assert_called_once()
        if os.name == "posix":
            for path in self.directory.iterdir():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_bad_link_and_expiry(self):
        self.run_fetch([], [], "https://example.invalid/" + KEY)
        CLIENT.get.assert_not_called()
        self.assertIn("404", self.run_fetch([], [response(status=404)]))
        CLIENT.post.assert_not_called()

    def test_hash_lookup_fails_without_files(self):
        for pages in [[response(text='{"buildId":"never-echo-build"}')],
                      [response(text=PAGE), response(status=302)],
                      [response(text=PAGE), response(text="never-echo-content")]]:
            self.assertIn("Could not extract operationHash", self.run_fetch([response(OUTDATED)], pages))

    def test_invalid_times_are_rejected_before_multiplication(self):
        for duration, start, end in [(3, "1", 1), (30, False, 1), (3, -1, 1), (20, 0.9, 0.5),
                                      (3, 0, 1.1), (3, None, 1), (3, 0, float("nan")),
                                      (float("inf"), 0, 1), (-1, 0, 1), ("30", 0, 1)]:
            segment = {"text": "never-echo-text", "startTime": start, "endTime": end}
            share = {"duration": duration, "transcripts": [segment]}
            self.assertIn("Invalid share data", self.run_fetch([response({"data": {"externalShare": share}})]))

    def test_missing_duration_with_speech_is_not_zero_seconds(self):
        segment = {"text": "never-echo-text", "startTime": 0.5, "endTime": 1}
        share = {"transcripts": [segment]}
        self.assertIn("Invalid share data", self.run_fetch([response({"data": {"externalShare": share}})]))

    def test_invalid_records_leave_no_partial_output(self):
        for share in [{"transcripts": [None]}, {"participants": [None]},
                      {"callSummary": {"topics": [None]}}, {"duration": "never-echo"}]:
            with self.subTest(field=next(iter(share))):
                self.run_fetch([response({"data": {"externalShare": share}})])

    def test_existing_files_are_preserved(self):
        for name in ["response.json", "transcript.txt", "summary.md", "metadata.json"]:
            with self.subTest(name=name):
                self.run_fetch([response({"data": {"externalShare": {"transcripts": []}}})], existing=name)
                CLIENT.get.assert_not_called()
                CLIENT.post.assert_not_called()

    def test_ancestor_reparse_point_prevents_creation(self):
        with tempfile.TemporaryDirectory() as base:
            parent = Path(base)
            target = parent / "workspace"
            original = Path.lstat

            def reparse(path):
                info = original(path)
                if path == parent:
                    return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
                return info

            with patch.object(Path, "lstat", reparse), self.assertRaises(OSError):
                FETCH.check_output_path(target, create=True)
            self.assertFalse(target.exists())

    def test_output_link_prevents_creation(self):
        with tempfile.TemporaryDirectory() as base:
            outside = Path(base) / "untouched"
            outside.mkdir()
            alias = Path(base) / "alias"
            try:
                alias.symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("Directory symlinks unavailable")
            for path in [alias, alias / "workspace"]:
                with self.assertRaises(OSError):
                    FETCH.check_output_path(path, create=True)
            self.assertEqual(list(outside.iterdir()), [])

    def test_publication_failure_rolls_back_new_files(self):
        link = FETCH.os.link

        def stop_on_second_output(src, dst):
            if dst.name == "transcript.txt":
                raise OSError("never-echo-disk")
            link(src, dst)

        with patch.object(FETCH.os, "link", side_effect=stop_on_second_output) as publish:
            self.run_fetch([response({"data": {"externalShare": {"transcripts": []}}})])
            self.assertEqual(publish.call_count, 2)

    def test_local_transport_error_never_discloses_paths(self):
        for failure in (OSError("never-echo-cert-path"), RequestError("never-echo-io")):
            self.run_fetch([], [failure])
            self.run_fetch([failure])
            self.run_fetch([response(OUTDATED)], [response(text=PAGE), failure])
            js = 'externalShare/dataflow/query hash:"' + "b" * 64 + '"'
            self.run_fetch([response(OUTDATED), failure], [response(text=PAGE), response(text=js)])
            self.assertEqual(CLIENT.post.call_count, 2)

    def test_private_failure_details_stay_local(self):
        failure = RequestError("never-echo-error")
        self.run_fetch([], [failure])
        self.run_fetch([], [response(status=403)])
        self.run_fetch([failure])
        self.run_fetch([response(OUTDATED)], [response(text=PAGE), failure])
        for payload in [{"errors": [{"message": "never-echo-password-required"}]},
                        {"data": {"externalShare": None}}, {"errors": ["never-echo-error"]}, None]:
            self.run_fetch([response(payload)])
            self.assertEqual(CLIENT.post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
