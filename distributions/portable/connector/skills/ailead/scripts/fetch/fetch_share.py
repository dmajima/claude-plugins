"""ailead 外部共有リンクからデータを取得するスクリプト

connector プラグインの ailead スキル用。
meeting-minutes プラグインの ailead-fetcher を connector 規約に適応。
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import argparse
import json
import math
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Optional

import requests

KNOWN_HASHES = [
    # 2026-12-10 確認（buildId 3fe4196b3c-20261209）。履歴は references/api-spec.md の 7 章
    "953510d7be8901003017064916c598bb71e0a63c6d5efa4709167cff4de59785",
]

GRAPHQL_ENDPOINT = "https://dashboard.ailead.app/api/v2/graphql"
BASE_URL = "https://dashboard.ailead.app"
REQUEST_TIMEOUT = 30
MAX_RESPONSE_BYTES = 1_048_576  # 1MB (safe-api-access 準拠)
SHARE_URL_PATTERN = re.compile(
    r'^https://dashboard\.ailead\.app/share/([A-Za-z0-9._~-]+)/?(?:[?#][^\s\x00-\x1f\x7f]*)?'
)
HASH_RETRY_CODES = frozenset({
    "CLIENT_CODE_OUT_OF_DATE",
    "PERSISTED_QUERY_NOT_FOUND",
    # 失効した operationHash は HTTP 400 + BAD_REQUEST で拒否される（2026-12-10 確認）
    "BAD_REQUEST",
})


def extract_key(url: str) -> str:
    m = SHARE_URL_PATTERN.fullmatch(url)
    if not m or not m.group(1).strip("."):
        raise ValueError(
            "Invalid ailead share URL. "
            "(expected https://dashboard.ailead.app/share/...)"
        )
    return m.group(1)


class ProtocolError(RuntimeError):
    """固定文言と数値だけで構成する公開可能な診断。"""


class RedirectError(ProtocolError):
    """リダイレクト時は本文を読まずに終了する。"""


def _describe_request_error(exc: Exception) -> str:
    # URL、reason、応答本文、例外メッセージには共有キーや会議内容が含まれうる。
    if isinstance(exc, ProtocolError):
        return str(exc)
    if isinstance(exc, requests.exceptions.HTTPError):
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if isinstance(status, int) and 400 <= status < 600:
            return f"{status} {'Client' if status < 500 else 'Server'} Error"
        return "HTTP error."
    if isinstance(exc, requests.exceptions.Timeout):
        return "Request timed out."
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "Failed to establish connection."
    return "Request failed."


def _first_error_code(result: dict) -> str:
    """先頭のエラーの extensions.code を返す。想定外の形のときは空文字を返す。"""
    errors = result.get("errors")
    first = errors[0] if isinstance(errors, list) and errors else None
    ext = first.get("extensions") if isinstance(first, dict) else None
    code = ext.get("code") if isinstance(ext, dict) else None
    return code if isinstance(code, str) else ""


def _reject_redirect(resp: requests.Response, **kwargs) -> None:
    # requests may prepare the next request even with allow_redirects=False.
    # Stop before it can consume an unbounded redirect body.
    if 300 <= resp.status_code < 400:
        resp.close()
        raise RedirectError(f"redirect detected (HTTP {resp.status_code}).")


def _receive(resp: requests.Response, *, graphql: bool = False) -> bytes:
    _reject_redirect(resp)
    try:
        if resp.status_code != 200 and not (graphql and resp.status_code == 400):
            resp.raise_for_status()
            raise ProtocolError(f"Unexpected HTTP status {resp.status_code}.")
        content = bytearray()
        for chunk in resp.iter_content(chunk_size=16 * 1024):
            if len(content) + len(chunk) > MAX_RESPONSE_BYTES:
                raise ProtocolError(
                    f"Response size {len(content) + len(chunk)} exceeds {MAX_RESPONSE_BYTES} byte limit"
                )
            content.extend(chunk)
        return bytes(content)
    finally:
        resp.close()


def _anonymous(request):
    # Public shares do not use implicit .netrc credentials.
    request.headers.pop("Authorization", None)
    return request


def _fetch_text(url: str) -> str:
    resp = requests.get(url, auth=_anonymous, timeout=REQUEST_TIMEOUT, allow_redirects=False, stream=True,
                        hooks={"response": _reject_redirect})
    return _receive(resp).decode("utf-8", errors="replace")


def fetch_share_page(key: str) -> tuple:
    html = _fetch_text(f"{BASE_URL}/share/{key}")
    m = re.search(r'"buildId":"([^"]+)"', html)
    if not m:
        raise ProtocolError("buildId not found in HTML")
    return m.group(1), html


def extract_operation_hash_from_js(html: str) -> Optional[str]:
    js_match = re.search(
        r'/_next/static/chunks/pages/share/%5Bkey%5D-[A-Za-z0-9._-]+\.js', html
    )
    if not js_match:
        return None

    js_url = BASE_URL + js_match.group(0)
    try:
        script = _fetch_text(js_url)
    except RedirectError:
        print("       JS chunk redirect detected, aborting.", file=sys.stderr)
        return None

    hash_match = re.search(
        r'externalShare/dataflow/query.*?hash:"([0-9a-f]{64})"',
        script,
    )
    return hash_match.group(1) if hash_match else None


def query_graphql(key: str, operation_hash: str, build_id: str) -> dict:
    body = {
        "operationName": "externalShare",
        "variables": {"key": key},
        "extensions": {
            "operationHash": operation_hash,
            "buildId": build_id,
        },
    }
    try:
        resp = requests.post(
            GRAPHQL_ENDPOINT,
            json=body,
            auth=_anonymous,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
            stream=True,
            hooks={"response": _reject_redirect},
        )
        raw = _receive(resp, graphql=True)
    except RedirectError as e:
        raise ProtocolError(f"GraphQL {e}") from None
    try:
        result = json.loads(raw)
    except (ValueError, RecursionError):
        result = None
    if resp.status_code == 400:
        # Only a structured GraphQL error can trigger recovery on HTTP 400.
        errors = result.get("errors") if isinstance(result, dict) else None
        if not isinstance(errors, list) or not errors:
            raise ProtocolError("400 Client Error")
    if not isinstance(result, dict):
        raise ProtocolError(f"Unexpected GraphQL response (HTTP {resp.status_code})")
    return result


def try_known_hashes(key: str, build_id: str) -> tuple:
    # 通信エラー等の例外は送出したままにし、main() で ERROR 表示して終了する
    for h in KNOWN_HASHES:
        result = query_graphql(key, h, build_id)
        if "errors" not in result:
            return result, h
        err_code = _first_error_code(result)
        if err_code in HASH_RETRY_CODES:
            print(f"       Known hash returned {err_code}, trying next...", file=sys.stderr)
            continue
        return result, h
    return None, None


def format_time(seconds: float) -> str:
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def build_transcript_text(data: dict) -> str:
    share = data.get("data", {}).get("externalShare", {}) or {}
    transcripts = share.get("transcripts") or []
    duration = share.get("duration", 0)

    if type(duration) not in (int, float) or not math.isfinite(duration) or duration < 0:
        raise ValueError("Invalid duration")
    segments = []
    for t in transcripts:
        text = (t.get("text") or "").strip()
        if not text:
            continue
        if "duration" not in share:
            raise ValueError("Missing duration for transcript")
        start, end = t.get("startTime"), t.get("endTime")
        if (not all(type(x) in (int, float) and math.isfinite(x) for x in (start, end))
                or not 0 <= start <= end <= 1):
            raise ValueError("Invalid segment timing")
        start_sec, end_sec = start * duration, end * duration
        name = t.get("participantName") or "Unknown"
        segments.append((start_sec, end_sec, name, text))

    segments.sort(key=lambda x: x[0])
    return "\n".join(
        f"[{format_time(s)} - {format_time(e)}] {n}: {tx}"
        for s, e, n, tx in segments
    )


def build_summary_md(data: dict) -> str:
    share = data.get("data", {}).get("externalShare", {}) or {}
    summary = share.get("callSummary") or {}
    duration = share.get("duration", 0)
    if not summary:
        return "# 会議要約\n\n要約データなし\n"

    lines = ["# 会議要約\n"]
    lines.append(f"## 概要\n\n{summary.get('description', 'N/A')}\n")

    keywords = summary.get("keywords", [])
    if keywords:
        lines.append(f"## キーワード\n\n{', '.join(keywords)}\n")

    topics = summary.get("topics", [])
    if topics:
        lines.append("## トピック\n")
        for topic in topics:
            dt = topic.get("dateTime")
            if type(dt) in (int, float) and dt >= 0:
                time_str = format_time(dt)
            else:
                time_str = "--:--:--"
            lines.append(f"### [{time_str}] {topic.get('title', 'N/A')}")
            lines.append(f"- カテゴリ: {topic.get('category', 'N/A')}")
            lines.append(f"- 発話者: {topic.get('speakerName', 'N/A')}")
            lines.append(f"- {topic.get('description', '')}\n")

    return "\n".join(lines)


def build_metadata(data: dict) -> dict:
    share = data.get("data", {}).get("externalShare", {}) or {}
    host = share.get("hostUser") or {}
    participants = [
        {
            "name": p.get("participantName", ""),
            "talkRatio": p.get("participantTalkRatio", 0),
            "isHost": p.get("isHost", False),
        }
        for p in (share.get("participants") or [])
    ]
    call_tasks = share.get("callTasks") or []
    task_statuses = {
        ct.get("type", ""): ct.get("status", "")
        for ct in call_tasks
    }
    return {
        "title": share.get("title", ""),
        "startDatetime": share.get("startDatetime", ""),
        "duration": share.get("duration", 0),
        "system": share.get("system", ""),
        "source": "ailead",
        "expirationDatetime": share.get("expirationDatetime", ""),
        "hostUser": " ".join(
            filter(None, [host.get("lastName", ""), host.get("firstName", "")])
        ),
        "hlsUrl": share.get("hlsUrl", ""),
        "participants": participants,
        "transcriptCount": len(share.get("transcripts") or []),
        "topicCount": len(
            (share.get("callSummary") or {}).get("topics") or []
        ),
        "callTaskStatuses": task_statuses,
    }


def check_data_readiness(metadata: dict) -> list:
    warnings = []
    statuses = metadata.get("callTaskStatuses", {})
    transcript_status = statuses.get("TRANSCRIPT")
    if transcript_status is None:
        warnings.append("文字起こしタスク情報がありません（非対応の可能性）")
    elif transcript_status not in ("DONE", "COMPLETED"):
        warnings.append(
            "文字起こしが未完了です"
        )
    summary_status = statuses.get("SUMMARY")
    if summary_status is None:
        warnings.append("AI要約タスク情報がありません（非対応の可能性）")
    elif summary_status not in ("DONE", "COMPLETED"):
        warnings.append(
            "AI要約が未完了です"
        )
    if metadata.get("transcriptCount", 0) == 0:
        warnings.append("文字起こしセグメントが0件です")
    return warnings


OUTPUTS = ("response.json", "transcript.txt", "summary.md", "metadata.json")


def check_output_path(directory: Path, create: bool = False) -> Path:
    # Do not resolve away a link or junction before checking its ancestors.
    if ".." in directory.parts:
        raise OSError("Invalid output path")
    directory = directory.absolute()
    for path in (*reversed(directory.parents), directory):
        try:
            info = path.lstat()
        except FileNotFoundError:
            if not create:
                raise
            path.mkdir(mode=0o700)
            info = path.lstat()
        if (not stat.S_ISDIR(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise OSError("Unsafe output path")
    return directory


def save_outputs(directory: Path, contents: dict) -> None:
    # Publish only fully written files. A concurrent writer must never be replaced.
    check_output_path(directory)
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        staged = Path(staging)
        for name in OUTPUTS:
            with (staged / name).open("x", encoding="utf-8") as stream:
                if os.name == "posix":
                    os.fchmod(stream.fileno(), 0o600)
                stream.write(contents[name])
        published = []
        try:
            for name in OUTPUTS:
                check_output_path(staged)
                os.link(staged / name, directory / name)
                published.append(name)
        except OSError:
            for name in published:
                path = directory / name
                try:
                    if not path.is_symlink() and path.samefile(staged / name):
                        path.unlink()
                except OSError:
                    pass  # Leave changed or inaccessible paths untouched.
            raise


def main():
    parser = argparse.ArgumentParser(
        description="Fetch ailead share data via GraphQL API"
    )
    parser.add_argument("--url", required=True, help="ailead share URL")
    parser.add_argument(
        "--output", required=True, help="Output directory path"
    )
    args = parser.parse_args()

    try:
        key = extract_key(args.url)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(args.output)
    try:
        output_dir = check_output_path(output_dir, create=True)
        if any(os.path.lexists(output_dir / name) for name in OUTPUTS):
            print("ERROR: Output already exists. Check the current task before retrying.", file=sys.stderr)
            sys.exit(1)
    except OSError:
        print("ERROR: Cannot prepare output directory.", file=sys.stderr)
        sys.exit(1)

    print("[1/5] Fetching share page...")
    try:
        build_id, html = fetch_share_page(key)
    except (requests.exceptions.RequestException, OSError, ProtocolError) as e:
        if isinstance(e, requests.exceptions.HTTPError) and e.response is not None and e.response.status_code == 404:
            print("ERROR: Share page returned 404. The share link may have expired.", file=sys.stderr)
        else:
            print(f"ERROR: Failed to fetch share page: {_describe_request_error(e)}", file=sys.stderr)
        sys.exit(1)

    print("[2/5] Querying GraphQL API with known hashes...")
    try:
        result, _ = try_known_hashes(key, build_id)
    except (requests.exceptions.RequestException, OSError, ProtocolError) as e:
        print(f"ERROR: GraphQL query failed: {_describe_request_error(e)}", file=sys.stderr)
        sys.exit(1)

    if result is None:
        print("       Known hashes failed. Extracting from JS chunk...")
        try:
            new_hash = extract_operation_hash_from_js(html)
        except (requests.exceptions.RequestException, OSError, ProtocolError) as e:
            print(f"ERROR: Failed to fetch JS chunk: {_describe_request_error(e)}", file=sys.stderr)
            sys.exit(1)
        if not new_hash:
            print(
                "ERROR: Could not extract operationHash from JS chunk.",
                file=sys.stderr,
            )
            sys.exit(1)
        if new_hash in KNOWN_HASHES:
            # 拒否されたハッシュと同じ値で再送しても同じ結果になるため、再送せずに終了する
            print(
                "ERROR: The operationHash in the JS chunk is the same as "
                "a known hash that was already rejected. The cause is likely not a stale hash.",
                file=sys.stderr,
            )
            sys.exit(1)
        try:
            result = query_graphql(key, new_hash, build_id)
        except (requests.exceptions.RequestException, OSError, ProtocolError) as e:
            print(f"ERROR: GraphQL query failed: {_describe_request_error(e)}", file=sys.stderr)
            sys.exit(1)

    data = result.get("data")
    if "errors" in result:
        code = _first_error_code(result)
        known = HASH_RETRY_CODES | {"NOT_FOUND", "GRAPHQL_VALIDATION_FAILED", "UNAUTHENTICATED", "FORBIDDEN"}
        detail = code if code in known else "no accessible share"
        print(f"ERROR: GraphQL returned errors: {detail}.", file=sys.stderr)
        sys.exit(1)
    if not isinstance(data, dict) or not isinstance(data.get("externalShare"), dict):
        print("ERROR: GraphQL returned no accessible share.", file=sys.stderr)
        sys.exit(1)

    print("[3/5] Building output files...")
    try:
        metadata = build_metadata(result)
        duration = format_time(metadata.get("duration", 0))
        warnings = check_data_readiness(metadata)
        contents = {
            "response.json": json.dumps(result, ensure_ascii=False, indent=2),
            "transcript.txt": build_transcript_text(result),
            "summary.md": build_summary_md(result),
            "metadata.json": json.dumps(metadata, ensure_ascii=False, indent=2),
        }
    except (AttributeError, TypeError, ValueError, OverflowError, RecursionError):
        print("ERROR: Invalid share data.", file=sys.stderr)
        sys.exit(1)
    try:
        save_outputs(output_dir, contents)
    except (OSError, UnicodeError):
        print("ERROR: Cannot save outputs. Inspect the task directory before retrying.", file=sys.stderr)
        sys.exit(1)

    print("[4/5] Checking data readiness...")
    if warnings:
        for w in warnings:
            print(f"       WARNING: {w}")
    else:
        print("       All data ready.")

    print("[5/5] Done.")
    print(f"  Duration:   {duration}")
    print(f"  Transcript: {output_dir / 'transcript.txt'} ({metadata['transcriptCount']} segments)")
    print(f"  Summary:    {output_dir / 'summary.md'} ({metadata['topicCount']} topics)")
    print(f"  Metadata:   {output_dir / 'metadata.json'}")
    print(f"  Raw JSON:   {output_dir / 'response.json'}")
    if metadata.get("hlsUrl"):
        print("  HLS URL:    (available in metadata.json)")


if __name__ == "__main__":
    main()
