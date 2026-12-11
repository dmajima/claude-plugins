"""ailead 外部共有リンクからデータを取得するスクリプト

connector プラグインの ailead スキル用。
meeting-minutes プラグインの ailead-fetcher を connector 規約に適応。
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import argparse
import json
import re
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
    r'^https://dashboard\.ailead\.app/share/([^/?#]+)'
)
HASH_RETRY_CODES = frozenset({
    "CLIENT_CODE_OUT_OF_DATE",
    "PERSISTED_QUERY_NOT_FOUND",
    # 失効した operationHash は HTTP 400 + BAD_REQUEST で拒否される（2026-12-10 確認）
    "BAD_REQUEST",
})
# safe-api-access.md 5 章: 想定外の HTTP エラーはレスポンス先頭 300 文字を添えて報告する
ERROR_PREVIEW_CHARS = 300
# 例外の説明（HTTP の reason 句など外部由来の文字列を含みうる）の上限。
# 応答の抜粋（ERROR_PREVIEW_CHARS 文字）を含む RuntimeError の説明も切らない長さにする
ERROR_DESCRIPTION_CHARS = 600


def extract_key(url: str) -> str:
    m = SHARE_URL_PATTERN.search(url)
    if not m:
        raise ValueError(
            f"Invalid ailead share URL: {url} "
            "(expected https://dashboard.ailead.app/share/...)"
        )
    return m.group(1)


def _check_response_size(resp: requests.Response) -> None:
    if len(resp.content) > MAX_RESPONSE_BYTES:
        raise RuntimeError(
            f"Response size {len(resp.content)} exceeds "
            f"{MAX_RESPONSE_BYTES} byte limit"
        )


def _preview(text: str, limit: int = ERROR_PREVIEW_CHARS) -> str:
    """外部由来のテキストを、制御文字・改行を空白に潰した 1 行にし、先頭 limit 文字に切り詰める。"""
    # 空白の連続は 1 つに縮むため、縮んだ後も limit 文字を確保できるよう limit の 4 倍まで見る
    head = text[: limit * 4]
    printable = "".join(ch if ch.isprintable() else " " for ch in head)
    return " ".join(printable.split())[:limit]


def _describe_request_error(e: Exception) -> str:
    """例外の説明を 1 行に整え、HTTP 応答があれば本文の先頭（_preview）を添える。

    HTTPError の説明にはサーバが返した reason 句（外部由来の文字列）が含まれるため、本文と同じく整える。
    """
    description = _preview(str(e), ERROR_DESCRIPTION_CHARS)
    resp = getattr(e, "response", None)
    if resp is None:
        return description
    return f"{description} / response: {_preview(resp.text)}"


def _graphql_error_body(resp: requests.Response) -> Optional[dict]:
    """GraphQL のエラー応答（{"errors": [...]}）なら dict を返し、それ以外は None を返す。"""
    try:
        body = resp.json()
    except ValueError:
        return None
    if isinstance(body, dict) and isinstance(body.get("errors"), list) and body["errors"]:
        return body
    return None


def _parse_graphql_json(resp: requests.Response) -> dict:
    """応答本文を dict として返す。JSON でない、または dict でない場合は本文の先頭を添えて RuntimeError を送出する。"""
    try:
        body = resp.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise RuntimeError(
            f"Unexpected GraphQL response (HTTP {resp.status_code}): {_preview(resp.text)}"
        )
    return body


def _first_error_code(result: dict) -> str:
    """先頭のエラーの extensions.code を返す。想定外の形のときは空文字を返す。"""
    errors = result.get("errors")
    first = errors[0] if isinstance(errors, list) and errors else None
    ext = first.get("extensions") if isinstance(first, dict) else None
    code = ext.get("code") if isinstance(ext, dict) else None
    return code if isinstance(code, str) else ""


def fetch_share_page(key: str) -> tuple:
    resp = requests.get(
        f"{BASE_URL}/share/{key}",
        timeout=REQUEST_TIMEOUT,
        allow_redirects=False,
    )
    if resp.status_code in (301, 302, 303, 307, 308):
        raise RuntimeError(
            f"Redirect detected (HTTP {resp.status_code}). "
            f"Location: {resp.headers.get('Location', 'N/A')}. "
            "Redirect follow is disabled per safe-api-access policy."
        )
    resp.raise_for_status()
    _check_response_size(resp)
    html = resp.text
    m = re.search(r'"buildId":"([^"]+)"', html)
    if not m:
        raise RuntimeError("buildId not found in HTML")
    return m.group(1), html


def extract_operation_hash_from_js(html: str) -> Optional[str]:
    js_match = re.search(
        r'/_next/static/chunks/pages/share/%5Bkey%5D-[^"]+\.js', html
    )
    if not js_match:
        return None

    js_url = BASE_URL + js_match.group(0)
    js_resp = requests.get(js_url, timeout=REQUEST_TIMEOUT, allow_redirects=False)
    if js_resp.status_code in (301, 302, 303, 307, 308):
        print(f"       JS chunk redirect detected, aborting.", file=sys.stderr)
        return None
    js_resp.raise_for_status()
    _check_response_size(js_resp)

    hash_match = re.search(
        r'externalShare/dataflow/query.*?hash:"([0-9a-f]{64})"',
        js_resp.text,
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
    resp = requests.post(
        GRAPHQL_ENDPOINT,
        json=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=REQUEST_TIMEOUT,
        allow_redirects=False,
    )
    if resp.status_code in (301, 302, 303, 307, 308):
        raise RuntimeError(
            f"GraphQL redirect detected (HTTP {resp.status_code}). "
            "Redirect follow is disabled per safe-api-access policy."
        )
    _check_response_size(resp)
    if resp.status_code == 400:
        # 失効した operationHash はサーバが認識できず、HTTP 400 + BAD_REQUEST
        # （"GraphQL operations must contain a non-empty `query` ..."）で拒否される。
        # GraphQL のエラー応答として呼び出し元へ返し、ハッシュ再抽出の要否を判定させる
        error_body = _graphql_error_body(resp)
        if error_body is not None:
            return error_body
    resp.raise_for_status()
    return _parse_graphql_json(resp)


def try_known_hashes(key: str, build_id: str) -> tuple:
    # 通信エラー等の例外は送出したままにし、main() で ERROR 表示して終了する
    for h in KNOWN_HASHES:
        result = query_graphql(key, h, build_id)
        if "errors" not in result:
            return result, h
        err_code = _first_error_code(result)
        if err_code in HASH_RETRY_CODES:
            print(f"       Hash {h[:16]}... returned {err_code}, trying next...", file=sys.stderr)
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

    segments = []
    for t in transcripts:
        text = (t.get("text") or "").strip()
        if not text:
            continue
        start_sec = (t.get("startTime") or 0) * duration
        end_sec = (t.get("endTime") or 0) * duration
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
            dt = topic.get("dateTime", 0)
            if isinstance(dt, (int, float)) and dt > 0:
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
            f"文字起こしが未完了です（ステータス: {transcript_status}）"
        )
    summary_status = statuses.get("SUMMARY")
    if summary_status is None:
        warnings.append("AI要約タスク情報がありません（非対応の可能性）")
    elif summary_status not in ("DONE", "COMPLETED"):
        warnings.append(
            f"AI要約が未完了です（ステータス: {summary_status}）"
        )
    if metadata.get("transcriptCount", 0) == 0:
        warnings.append("文字起こしセグメントが0件です")
    return warnings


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
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] Fetching buildId for key: {key[:8]}...")
    try:
        build_id, html = fetch_share_page(key)
    except requests.exceptions.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            print(
                "ERROR: Share page returned 404. "
                "The share link may have expired.",
                file=sys.stderr,
            )
        else:
            print(f"ERROR: Failed to fetch share page: {e}", file=sys.stderr)
        sys.exit(1)
    except (requests.exceptions.RequestException, RuntimeError) as e:
        print(f"ERROR: Failed to fetch share page: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"       buildId: {build_id}")

    print("[2/5] Querying GraphQL API with known hashes...")
    try:
        result, used_hash = try_known_hashes(key, build_id)
    except (requests.exceptions.RequestException, RuntimeError) as e:
        print(f"ERROR: GraphQL query failed: {_describe_request_error(e)}", file=sys.stderr)
        sys.exit(1)

    if result is None:
        print("       Known hashes failed. Extracting from JS chunk...")
        try:
            new_hash = extract_operation_hash_from_js(html)
        except (requests.exceptions.RequestException, RuntimeError) as e:
            print(f"ERROR: Failed to fetch JS chunk: {_describe_request_error(e)}", file=sys.stderr)
            sys.exit(1)
        if not new_hash:
            print(
                "ERROR: Could not extract operationHash from JS chunk.",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"       New hash: {new_hash}")
        if new_hash in KNOWN_HASHES:
            # 拒否されたハッシュと同じ値で再送しても同じ結果になるため、再送せずに終了する
            print(
                f"ERROR: The operationHash in the JS chunk ({new_hash[:16]}...) is the same as "
                "a known hash that was already rejected. The cause is likely not a stale hash.",
                file=sys.stderr,
            )
            sys.exit(1)
        try:
            result = query_graphql(key, new_hash, build_id)
        except (requests.exceptions.RequestException, RuntimeError) as e:
            print(f"ERROR: GraphQL query failed: {_describe_request_error(e)}", file=sys.stderr)
            sys.exit(1)
        used_hash = new_hash

    if "errors" in result:
        errors_json = json.dumps(result["errors"], ensure_ascii=False)
        print(f"ERROR: GraphQL returned errors: {_preview(errors_json)}", file=sys.stderr)
        sys.exit(1)

    print(f"       Success (hash: {used_hash[:16]}...)")

    print("[3/5] Building output files...")
    with open(output_dir / "response.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    transcript_text = build_transcript_text(result)
    with open(output_dir / "transcript.txt", "w", encoding="utf-8") as f:
        f.write(transcript_text)

    summary_md = build_summary_md(result)
    with open(output_dir / "summary.md", "w", encoding="utf-8") as f:
        f.write(summary_md)

    metadata = build_metadata(result)
    with open(output_dir / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    print("[4/5] Checking data readiness...")
    warnings = check_data_readiness(metadata)
    if warnings:
        for w in warnings:
            print(f"       WARNING: {w}")
    else:
        print("       All data ready.")

    print("[5/5] Done.")
    print(f"  Title:      {metadata.get('title', 'N/A')}")
    print(f"  Duration:   {format_time(metadata.get('duration', 0))}")
    print(f"  System:     {metadata.get('system', 'N/A')}")
    print(f"  Transcript: {output_dir / 'transcript.txt'} ({metadata['transcriptCount']} segments)")
    print(f"  Summary:    {output_dir / 'summary.md'} ({metadata['topicCount']} topics)")
    print(f"  Metadata:   {output_dir / 'metadata.json'}")
    print(f"  Raw JSON:   {output_dir / 'response.json'}")
    if metadata.get("hlsUrl"):
        print("  HLS URL:    (available in metadata.json)")


if __name__ == "__main__":
    main()
