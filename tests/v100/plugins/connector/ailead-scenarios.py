"""connector:ailead の fetch_share.py を、外部通信なし（requests をモック）でシナリオごとに検証する。

- --script に渡した fetch_share.py が各シナリオの期待どおりに動くかを判定し、すべて期待どおりなら終了コード 0 を返す
- --baseline に修正前の fetch_share.py を渡すと、同じシナリオの結果を「修正前」として表に並べる。
  修正前の判定結果は終了コードに影響しない。ただし期待に same_as_baseline を持つシナリオ（変更していない経路）では、
  終了状態・通信回数・出力ファイルが修正前と一致することも判定する。表示は各ケースの期待値と秘匿条件を検査する
- ソケットの接続と名前解決（DNS 照会）を禁止した状態で実行するため、モックの漏れがあっても外部通信は起きない
  （起きようとすると失敗になる）
- 検証対象を読み込んでも、その置き場所に __pycache__ を作らない

使い方:
    python ailead-scenarios.py --script <fetch_share.py> [--baseline <修正前の fetch_share.py>] [--workdir <作業用フォルダ>]

--workdir の直下に毎回専用フォルダを作って保持する。省略時は一時フォルダを使い、終了時に削除する。
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
# 検証対象の fetch_share.py を読み込むときに、スキル内へ __pycache__ を作らない
sys.dont_write_bytecode = True

import argparse
import contextlib
import importlib.util
import io
import json
import socket
import tempfile
from pathlib import Path
from unittest import mock

import requests
from requests.utils import get_encoding_from_headers

BASE = "https://dashboard.ailead.app"
GRAPHQL = f"{BASE}/api/v2/graphql"
KEY = "TESTKEY0123456789"
SHARE_URL = f"{BASE}/share/{KEY}"
BUILD_ID = "test-build-20261210"
KNOWN_LIST = ["a" * 64, "c" * 64, "d" * 64]  # KNOWN_HASHES に差し替える値（先頭から使う）
NEW = "b" * 64                               # JS チャンクから再抽出されるハッシュ
JS_PATH = "/_next/static/chunks/pages/share/%5Bkey%5D-0123abcd.js"
MAX_BYTES = 1_048_576
OUTPUT_FILES = ("response.json", "transcript.txt", "summary.md", "metadata.json")
REASONS = {200: "OK", 302: "Found", 400: "Bad Request", 404: "Not Found",
           429: "Too Many Requests", 500: "Internal Server Error", 503: "Service Unavailable"}
GROUPS = {"A": "成功系・従来の経路", "B": "既知ハッシュでの呼び出しの失敗", "C": "再抽出しない GraphQL エラー",
          "D": "再抽出の経路", "E": "変更していない経路の回帰"}


# ---- 応答データ -------------------------------------------------------------

def html_page(with_js: bool = True) -> str:
    script = f'<script src="{JS_PATH}"></script>' if with_js else ""
    return ('<html><script id="__NEXT_DATA__" type="application/json">'
            f'{{"buildId":"{BUILD_ID}"}}</script>{script}</html>')


def js_chunk(op_hash: str) -> str:
    return ('a.exports={key:"externalShare/dataflow/query",'
            f'query:{{__meta__:{{hash:"{op_hash}"}},kind:"Document"}}}}')


def sample(padding: str = "") -> dict:
    share = {
        "title": "テスト会議", "startDatetime": 0, "duration": 100, "system": "TEAMS",
        "expirationDatetime": 0, "hostUser": {"lastName": "山田", "firstName": "太郎"}, "hlsUrl": "",
        "participants": [{"participantName": "山田 太郎", "participantTalkRatio": 1.0, "isHost": True}],
        "transcripts": [{"participantName": "山田 太郎", "text": "こんにちは", "startTime": 0.0, "endTime": 0.1}],
        "callTasks": [{"type": "TRANSCRIPT", "status": "DONE"}, {"type": "SUMMARY", "status": "DONE"}],
        "callSummary": None,
    }
    if padding:
        share["padding"] = padding
    return {"data": {"externalShare": share}}


def sample_of_size(size: int) -> bytes:
    base = len(json.dumps(sample("x"), ensure_ascii=False).encode("utf-8"))
    body = json.dumps(sample("x" * (size - base + 1)), ensure_ascii=False).encode("utf-8")
    assert len(body) == size
    return body


def gql_error(code, message: str = "error") -> dict:
    return {"errors": [{"message": message, "extensions": None if code is None else {"code": code}}]}


# 応答の指定: ("body", status, bytes, content_type) / ("redirect", status) / ("raise", 例外を作る関数)
def J(status, body, content_type="application/json; charset=utf-8"):
    return ("body", status, json.dumps(body, ensure_ascii=False).encode("utf-8"), content_type)


def T(status, text, content_type="text/html"):
    return ("body", status, text.encode("utf-8"), content_type)


def B(status, raw: bytes, content_type):
    return ("body", status, raw, content_type)


def R(status=302):
    return ("redirect", status)


def X(factory):
    return ("raise", factory)


def TR(status, text, reason, content_type="text/html"):
    """reason 句（HTTP の状態行の説明。サーバが決める文字列）を指定した応答。"""
    return ("body", status, text.encode("utf-8"), content_type, reason)


BAD_REQ = J(400, gql_error("BAD_REQUEST", "GraphQL operations must contain a non-empty `query` "
                                          "or a `persistedQuery` extension."))
OK = J(200, sample())
PAGE_OK = T(200, html_page(True), "text/html; charset=utf-8")
PAGE_NOJS = T(200, html_page(False), "text/html; charset=utf-8")
JS_OK = T(200, js_chunk(NEW), "application/javascript; charset=utf-8")
LONG_BODY = "<html>" + "障害\r\n\x00\x07\t" * 50 + "y" * 1000 + "</html>"


# ---- シナリオ ---------------------------------------------------------------

SCENARIOS = []


def scenario(sid, group, title, **cfg):
    SCENARIOS.append((sid, group, title, cfg))


scenario("S01", "A", "既知ハッシュが HTTP 400 + BAD_REQUEST（今回の事象）→ 再抽出して成功",
         known=BAD_REQ, new=OK, expect="success", calls=(2, 2),
         err_has=["returned BAD_REQUEST, trying next..."], out_has=["Known hashes failed", "[5/5] Done."])
scenario("S02", "A", "既知ハッシュが HTTP 200 + CLIENT_CODE_OUT_OF_DATE（従来の想定）→ 再抽出して成功",
         known=J(200, gql_error("CLIENT_CODE_OUT_OF_DATE")), new=OK, expect="success", calls=(2, 2),
         err_has=["returned CLIENT_CODE_OUT_OF_DATE"], same_as_baseline=True)
scenario("S03", "A", "既知ハッシュが HTTP 200 + PERSISTED_QUERY_NOT_FOUND → 再抽出して成功",
         known=J(200, gql_error("PERSISTED_QUERY_NOT_FOUND")), new=OK, expect="success", calls=(2, 2),
         same_as_baseline=True)
scenario("S04", "A", "既知ハッシュで成功（正常系）", known=OK, expect="success", calls=(1, 1),
         out_not=["Known hashes failed"], same_as_baseline=True)
scenario("S05", "A", "既知ハッシュ 2 件の 1 件目が HTTP 400 で失効・2 件目で成功", known=[BAD_REQ, OK],
         expect="success", calls=(1, 2), out_not=["Known hashes failed"])
scenario("S06", "A", "既知ハッシュが 0 件 → 直ちに再抽出して成功", known=[], new=OK, expect="success",
         calls=(2, 1), same_as_baseline=True)
scenario("S07", "A", "応答がちょうど 1,048,576 バイト（上限ちょうど）→ 成功",
         known=B(200, sample_of_size(MAX_BYTES), "application/json; charset=utf-8"), expect="success",
         calls=(1, 1), same_as_baseline=True)

scenario("S08", "B", "HTTP 400 で本文が JSON でない", known=T(400, "<html>Bad Request</html>"),
         expect=("exit", 1), calls=(1, 1), out_not=["Known hashes failed"],
         err_has=["ERROR: GraphQL query failed: 400 Client Error"])
scenario("S09", "B", "タイムアウト",
         known=X(lambda: requests.exceptions.Timeout("Read timed out. (read timeout=30)")),
         expect=("exit", 1), calls=(1, 1), err_has=["ERROR: GraphQL query failed: Request timed out"])
scenario("S10", "B", "接続エラー",
         known=X(lambda: requests.exceptions.ConnectionError("Failed to establish a new connection")),
         expect=("exit", 1), calls=(1, 1), err_has=["ERROR: GraphQL query failed: Failed to establish"])
scenario("S11", "B", "HTTP 200 で本文が JSON でない（メンテナンス画面など）",
         known=T(200, "<html>maintenance</html>"), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL query failed: Unexpected GraphQL response (HTTP 200)"])
scenario("S12", "B", "HTTP 200 で本文が JSON の null", known=J(200, None), expect=("exit", 1), calls=(1, 1),
         err_has=["Unexpected GraphQL response (HTTP 200)"])
scenario("S13", "B", "HTTP 302（リダイレクト）", known=R(302), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL query failed: GraphQL redirect detected (HTTP 302)"])
scenario("S14", "B", "応答が 1,048,577 バイト（上限超過）",
         known=B(200, b"x" * (MAX_BYTES + 1), "application/json"), expect=("exit", 1), calls=(1, 1),
         err_has=["Response size 1048577 exceeds"])
scenario("S15", "B", "HTTP 400 + BAD_REQUEST だが上限超過（サイズ確認が 400 の判定より先に働く）",
         known=J(400, gql_error("BAD_REQUEST", "x" * (MAX_BYTES + 10))), expect=("exit", 1), calls=(1, 1),
         err_has=["exceeds"], out_not=["Known hashes failed"])
scenario("S16", "B", "HTTP 500 + GraphQL 形式の本文", known=J(500, gql_error("INTERNAL_SERVER_ERROR")),
         expect=("exit", 1), calls=(1, 1), err_has=["ERROR: GraphQL query failed: 500 Server Error"],
         err_not=["GraphQL returned errors"])
scenario("S17", "B", "HTTP 503 + BAD_REQUEST の本文（400 以外は再抽出しない）",
         known=J(503, gql_error("BAD_REQUEST")), expect=("exit", 1), calls=(1, 1),
         err_has=["503 Server Error"], out_not=["Known hashes failed"])
scenario("S18", "B", "HTTP 429 + BAD_REQUEST の本文（再試行しない。範囲外事項）",
         known=J(429, gql_error("BAD_REQUEST")), expect=("exit", 1), calls=(1, 1),
         err_has=["429 Client Error"], out_not=["Known hashes failed"])
scenario("S19", "B", "HTTP 400 で長い本文（日本語・改行・制御文字・charset なし）→ 原文を含まない 1 行の診断",
         known=T(400, LONG_BODY), expect=("exit", 1), calls=(1, 1), err_has=["ERROR: GraphQL query failed: 400 Client Error"])

scenario("S20", "C", "HTTP 200 + ハッシュ以外のエラー（NOT_FOUND）", known=J(200, gql_error("NOT_FOUND", "share not found")),
         expect=("exit", 1), calls=(1, 1), err_has=["ERROR: GraphQL returned errors", "NOT_FOUND"],
         same_as_baseline=True)
scenario("S21", "C", "HTTP 400 + 再抽出の対象外のコード（GRAPHQL_VALIDATION_FAILED）",
         known=J(400, gql_error("GRAPHQL_VALIDATION_FAILED")), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL returned errors", "GRAPHQL_VALIDATION_FAILED"], out_not=["Known hashes failed"])
scenario("S22", "C", "HTTP 400 + errors が空配列（GraphQL のエラー応答とみなさない）",
         known=J(400, {"errors": []}), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL query failed: 400 Client Error"])
scenario("S23", "C", "HTTP 200 + extensions が null", known=J(200, gql_error(None)), expect=("exit", 1),
         calls=(1, 1), err_has=["ERROR: GraphQL returned errors"], out_not=["Known hashes failed"])
scenario("S24", "C", "HTTP 200 + code が配列（想定外の形）",
         known=J(200, {"errors": [{"message": "x", "extensions": {"code": ["BAD_REQUEST"]}}]}),
         expect=("exit", 1), calls=(1, 1), err_has=["ERROR: GraphQL returned errors"])
scenario("S25", "C", "HTTP 200 + errors が配列でない（想定外の形）",
         known=J(200, {"errors": {"code": "BAD_REQUEST"}}), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL returned errors"])

scenario("S26", "D", "再抽出: JS チャンクにハッシュが無い（case-10）", known=BAD_REQ,
         js=T(200, "console.log('no hash');", "application/javascript"), expect=("exit", 1), calls=(2, 1),
         err_has=["ERROR: Could not extract operationHash from JS chunk."])
scenario("S27", "D", "再抽出: HTML に JS チャンクの URL が無い（case-10）", known=BAD_REQ, page=PAGE_NOJS,
         expect=("exit", 1), calls=(1, 1), err_has=["ERROR: Could not extract operationHash from JS chunk."])
scenario("S28", "D", "再抽出: JS チャンクが 302（case-10）", known=BAD_REQ, js=R(302), expect=("exit", 1),
         calls=(2, 1), err_has=["JS chunk redirect detected, aborting.",
                                "ERROR: Could not extract operationHash from JS chunk."])
scenario("S29", "D", "再抽出: JS チャンクの取得が HTTP 500", known=BAD_REQ, js=T(500, "<html>x</html>"),
         expect=("exit", 1), calls=(2, 1),
         err_has=["ERROR: Failed to fetch JS chunk: 500 Server Error"])
scenario("S30", "D", "再抽出: JS チャンクの取得がタイムアウト", known=BAD_REQ,
         js=X(lambda: requests.exceptions.Timeout("Read timed out.")), expect=("exit", 1), calls=(2, 1),
         err_has=["ERROR: Failed to fetch JS chunk: Request timed out."])
scenario("S31", "D", "再抽出: JS チャンクが上限超過", known=BAD_REQ,
         js=B(200, b"x" * (MAX_BYTES + 1), "application/javascript"), expect=("exit", 1), calls=(2, 1),
         err_has=["ERROR: Failed to fetch JS chunk: Response size 1048577 exceeds"])
scenario("S32", "D", "再抽出: JS チャンクのハッシュが拒否された既知ハッシュと同じ → 再送しない", known=BAD_REQ,
         js=T(200, js_chunk(KNOWN_LIST[0]), "application/javascript"), expect=("exit", 1), calls=(2, 1),
         err_has=["is the same as a known hash that was already rejected"])
scenario("S33", "D", "再抽出後の呼び出しも HTTP 400 + BAD_REQUEST", known=BAD_REQ, new=BAD_REQ,
         expect=("exit", 1), calls=(2, 2), err_has=["ERROR: GraphQL returned errors", "BAD_REQUEST"])
scenario("S34", "D", "再抽出後の呼び出しがタイムアウト", known=BAD_REQ,
         new=X(lambda: requests.exceptions.Timeout("Read timed out.")), expect=("exit", 1), calls=(2, 2),
         err_has=["ERROR: GraphQL query failed: Request timed out."])
scenario("S35", "D", "再抽出後の呼び出しが HTTP 500（本文 HTML）", known=BAD_REQ, new=T(500, "<html>x</html>"),
         expect=("exit", 1), calls=(2, 2),
         err_has=["ERROR: GraphQL query failed: 500 Server Error"])
scenario("S36", "D", "再抽出後の呼び出しが 302", known=BAD_REQ, new=R(302), expect=("exit", 1), calls=(2, 2),
         err_has=["ERROR: GraphQL query failed: GraphQL redirect detected (HTTP 302)"])

scenario("S37", "E", "共有ページが 404（期限切れのリンク。case-03）", known=OK, page=T(404, "Not Found"),
         expect=("exit", 1), calls=(1, 0), err_has=["ERROR: Share page returned 404"], same_as_baseline=True)
scenario("S38", "E", "ailead 以外の URL（case-07）", known=OK, url="https://example.com/share/abc",
         expect=("exit", 1), calls=(0, 0), err_has=["ERROR: Invalid ailead share URL"], same_as_baseline=True)

# 応答の形の判定（HTTP 400 の GraphQL エラー応答の見分け・JSON の検証・エラーコードの取り出し）の
# 条件を 1 つずつ外しても検出できるように、想定外の形の応答を追加する
scenario("S39", "B", "HTTP 400 + JSON だが GraphQL のエラー応答でない（errors の無いオブジェクト）",
         known=J(400, {"message": "Bad Request"}), expect=("exit", 1), calls=(1, 1), out_not=["Known hashes failed"],
         err_has=["ERROR: GraphQL query failed: 400 Client Error"])
scenario("S40", "B", "HTTP 400 + JSON の null", known=J(400, None), expect=("exit", 1), calls=(1, 1),
         out_not=["Known hashes failed"], err_has=["ERROR: GraphQL query failed: 400 Client Error"])
scenario("S41", "B", "HTTP 400 + JSON の配列", known=J(400, [{"message": "Bad Request"}]), expect=("exit", 1),
         calls=(1, 1), out_not=["Known hashes failed"],
         err_has=["ERROR: GraphQL query failed: 400 Client Error"])
scenario("S42", "B", "HTTP 400 + errors が配列でない（GraphQL のエラー応答とみなさない）",
         known=J(400, {"errors": "BAD_REQUEST"}), expect=("exit", 1), calls=(1, 1), out_not=["Known hashes failed"],
         err_has=["ERROR: GraphQL query failed: 400 Client Error"], err_not=["GraphQL returned errors"])
scenario("S43", "B", "HTTP 200 で本文が JSON の配列", known=J(200, []), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL query failed: Unexpected GraphQL response (HTTP 200)"])
scenario("S44", "C", "HTTP 200 + ハッシュ以外のエラーで、エラー一覧が長い（行区切りの文字を含む）→ 原文を含まない 1 行の診断",
         known=J(200, gql_error("NOT_FOUND", "x" * 400 + " " + "y" * 50)), expect=("exit", 1), calls=(1, 1),
         out_not=["Known hashes failed"], err_has=["ERROR: GraphQL returned errors: NOT_FOUND."])
scenario("S45", "C", "HTTP 200 + data と空の errors（errors があれば失敗として扱う現状の挙動）",
         known=J(200, {**sample(), "errors": []}), expect=("exit", 1), calls=(1, 1), out_not=["Known hashes failed"],
         err_has=["ERROR: GraphQL returned errors: no accessible share."])
scenario("S46", "C", "HTTP 200 + errors の要素が文字列（想定外の形）", known=J(200, {"errors": ["BAD_REQUEST"]}),
         expect=("exit", 1), calls=(1, 1), out_not=["Known hashes failed"],
         err_has=['ERROR: GraphQL returned errors: no accessible share.'])
scenario("S47", "B", "HTTP 400 で reason 句に制御文字（ESC・BEL）を含み長い → 例外の説明も 1 行・上限以内",
         known=TR(400, "<html>Bad Request</html>", "Bad Request \x1b[31m\x07" + "z" * 1000), expect=("exit", 1),
         calls=(1, 1), out_not=["Known hashes failed"],
         err_has=["ERROR: GraphQL query failed: 400 Client Error"])


scenario("S48", "A", "HTTP 200 + BAD_REQUEST でも再抽出は一度だけ",
         known=J(200, gql_error("BAD_REQUEST")), new=OK, expect="success", calls=(2, 2),
         err_has=["returned BAD_REQUEST"], out_has=["Known hashes failed"])
scenario("S49", "C", "未定義のコードや本文を画面に表示しない",
         known=J(400, gql_error("never-echo-code", "never-echo-body")), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL returned errors: no accessible share."])
scenario("S50", "E", "例外に含まれる共有 URL を表示しない",
         known=OK, page=X(lambda: requests.exceptions.ConnectionError(SHARE_URL)), expect=("exit", 1),
         calls=(1, 0), err_has=["ERROR: Failed to fetch share page: Failed to establish connection."])
scenario("S51", "C", "閲覧可能な会議がないときはファイルを作らない",
         known=J(200, {"data": {"externalShare": None}}), expect=("exit", 1), calls=(1, 1),
         err_has=["ERROR: GraphQL returned no accessible share."])


# ---- 実行 -------------------------------------------------------------------

class NetworkBlocked(Exception):
    pass


def _block_network(*args, **kwargs):
    raise NetworkBlocked("外部通信は禁止されている（モックの漏れ）")


def make_response(spec, url: str) -> requests.Response:
    if spec[0] == "raise":
        raise spec[1]()
    resp = requests.models.Response()
    resp.url = url
    resp.status_code = spec[1]
    resp.reason = spec[4] if spec[0] == "body" and len(spec) > 4 else REASONS.get(spec[1], "")
    if spec[0] == "redirect":
        resp.headers["Location"] = "https://example.invalid/"
        resp._content = b""
    else:
        resp._content = spec[2]
        resp.headers["Content-Type"] = spec[3]
    resp.raw = io.BytesIO(resp._content)
    resp.encoding = get_encoding_from_headers(resp.headers)  # requests と同じ規則で文字コードを決める
    return resp


def load_module(path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_scenario(module_path: str, label: str, sid: str, cfg: dict, workdir: Path) -> dict:
    known_specs = cfg["known"] if isinstance(cfg["known"], list) else [cfg["known"]]
    hashes = KNOWN_LIST[:len(known_specs)]
    known_map = dict(zip(hashes, known_specs))
    calls = {"get": 0, "post": 0}
    violations = []

    def check_kwargs(method: str, kwargs: dict) -> None:
        # Exercise requests' real authentication preparation without touching a
        # user file or sending traffic. The dummy fallback must never be used.
        req = requests.Request(method, SHARE_URL, auth=kwargs.get("auth"))
        with mock.patch.object(requests.sessions, "get_netrc_auth", return_value=("fixture", "dummy")) as auth, \
                requests.Session() as session:
            prepared = session.prepare_request(req)
            if auth.called or "Authorization" in prepared.headers:
                violations.append(f"{method} に自動認証が混入した")
        if kwargs.get("stream") is not True:
            violations.append(f"{method} の受信上限が無効")
        if kwargs.get("timeout") != 30:
            violations.append(f"{method} の timeout が 30 でない（{kwargs.get('timeout')}）")
        if kwargs.get("allow_redirects") is not False:
            violations.append(f"{method} でリダイレクトの自動追従が無効になっていない")

    def fake_get(url, **kwargs):
        calls["get"] += 1
        check_kwargs("GET", kwargs)
        if url == SHARE_URL:
            return make_response(cfg.get("page", PAGE_OK), url)
        if url == BASE + JS_PATH:
            return make_response(cfg.get("js", JS_OK), url)
        raise AssertionError(f"想定外の GET: {url}")

    def fake_post(url, **kwargs):
        calls["post"] += 1
        check_kwargs("POST", kwargs)
        payload = kwargs.get("json") or {}
        if url != GRAPHQL:
            violations.append(f"POST 先が想定外: {url}")
        if payload.get("variables", {}).get("key") != KEY:
            violations.append("POST の variables.key が共有キーでない")
        if payload.get("extensions", {}).get("buildId") != BUILD_ID:
            violations.append("POST の extensions.buildId が HTML の buildId でない")
        op_hash = payload.get("extensions", {}).get("operationHash", "")
        if op_hash in known_map:
            return make_response(known_map[op_hash], url)
        if op_hash == NEW and cfg.get("new") is not None:
            return make_response(cfg["new"], url)
        raise AssertionError(f"想定外の POST（hash={op_hash[:8]}）")

    outdir = workdir / label / sid
    out, err = io.StringIO(), io.StringIO()
    outcome = {"status": None, "exit": None}
    argv = ["fetch_share.py", "--url", cfg.get("url", SHARE_URL), "--output", str(outdir)]
    with mock.patch.object(socket.socket, "connect", _block_network), \
            mock.patch.object(socket, "create_connection", _block_network), \
            mock.patch.object(socket, "getaddrinfo", _block_network), \
            mock.patch.object(requests, "get", fake_get), mock.patch.object(requests, "post", fake_post), \
            mock.patch.object(sys, "argv", argv):
        mod = load_module(module_path, f"fetch_share_{label}_{sid}")
        mod.KNOWN_HASHES = list(hashes)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                mod.main()
            outcome["status"] = "success"
        except SystemExit as e:
            outcome["status"] = "exit"
            outcome["exit"] = e.code
        except Exception:  # main() の外へ漏れた例外（トレースバックで止まる経路）
            outcome["status"] = "uncaught"

    files = {name: (outdir / name).read_bytes() for name in OUTPUT_FILES if (outdir / name).exists()}
    outcome.update(stdout=out.getvalue().replace(str(outdir), "<OUT>"), stderr=err.getvalue(),
                   calls=(calls["get"], calls["post"]), violations=violations, files=files)
    return outcome


def judge(o: dict, cfg: dict, base: dict = None) -> list:
    problems = []
    display = o["stdout"] + o["stderr"]
    forbidden = (KEY, BUILD_ID, NEW[:16], *(h[:16] for h in KNOWN_LIST), "never-echo", "response:",
                 "<html>", "障害", "Bad Request", "share not found", "テスト会議", "こんにちは",
                 "example.com/share/abc", "x" * 16, "z" * 16, "y" * 16, "read timeout=30")
    if any(token in display for token in forbidden):
        problems.append("画面表示に外部由来の値が含まれる")
    diagnostics = o["stderr"].splitlines()
    if any(not line.isprintable() or len(line) > 300 for line in diagnostics):
        problems.append("診断に制御文字が含まれるか 300 文字を超過した")
    if cfg["expect"] != "success" and sum(line.startswith("ERROR: ") for line in diagnostics) != 1:
        problems.append("失敗の診断が 1 行でない")
    if o["status"] == "uncaught":
        problems.append("未捕捉の例外")
    if cfg["expect"] == "success":
        if o["status"] != "success":
            problems.append("成功しなかった")
        missing = [n for n in OUTPUT_FILES if n not in o["files"]]
        if o["status"] == "success" and missing:
            problems.append(f"出力ファイルが無い {missing}")
        elif "transcript.txt" in o["files"] and "こんにちは" not in o["files"]["transcript.txt"].decode("utf-8"):
            problems.append("transcript.txt の内容が想定と違う")
        if "ERROR" in o["stderr"]:
            problems.append("成功なのに stderr に ERROR がある")
    else:
        code = cfg["expect"][1]
        if o["status"] != "exit" or o["exit"] != code:
            problems.append(f"exit {code} で終わらなかった（{o['status']} {o['exit']}）")
        if o["files"]:
            problems.append(f"失敗なのに出力ファイルがある {sorted(o['files'])}")
    for s in cfg.get("err_has", []):
        if s not in o["stderr"]:
            problems.append(f"stderr に {s!r} が無い")
    for s in cfg.get("err_not", []):
        if s in o["stderr"]:
            problems.append(f"stderr に {s!r} がある")
    for s in cfg.get("out_has", []):
        if s not in o["stdout"]:
            problems.append(f"stdout に {s!r} が無い")
    for s in cfg.get("out_not", []):
        if s in o["stdout"]:
            problems.append(f"stdout に {s!r} がある")
    if o["calls"] != cfg["calls"]:
        problems.append(f"GET/POST の回数 {o['calls']}（期待 {cfg['calls']}）")
    problems.extend(o["violations"])
    if cfg.get("check"):
        msg = cfg["check"](o)
        if msg:
            problems.append(msg)
    if cfg.get("same_as_baseline") and base is not None:
        if any(o[k] != base[k] for k in ("status", "exit", "calls", "files")):
            problems.append("修正前と終了状態・通信回数・出力ファイルが一致しない")
    return problems


def describe(o: dict) -> str:
    if o["status"] == "success":
        return "成功"
    if o["status"] == "exit":
        return "exit 1" if o["exit"] == 1 else "想定外の終了コード"
    return "未捕捉の例外"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", required=True, help="検証する fetch_share.py")
    parser.add_argument("--baseline", help="比較用の修正前の fetch_share.py（任意）")
    parser.add_argument("--workdir", help="作業用フォルダ（省略時は一時フォルダ）")
    args = parser.parse_args()

    tmp = None
    if args.workdir:
        root = Path(args.workdir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        workdir = Path(tempfile.mkdtemp(prefix="ailead-", dir=root))
        print(f"検証用フォルダ {workdir}")
    else:
        tmp = tempfile.TemporaryDirectory()
        workdir = Path(tmp.name)

    header = ["No.", "分類", "シナリオ"] + (["修正前"] if args.baseline else []) + ["検証対象", "判定"]
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    ng, baseline_ng = [], []
    for sid, group, title, cfg in SCENARIOS:
        base = run_scenario(args.baseline, "baseline", sid, cfg, workdir) if args.baseline else None
        target = run_scenario(args.script, "target", sid, cfg, workdir)
        problems = judge(target, cfg, base)
        if problems:
            ng.append(sid)
        if base is not None and judge(base, {**cfg, "same_as_baseline": False}):
            baseline_ng.append(sid)
        cells = [sid, GROUPS[group], title] + ([describe(base)] if base else []) + \
                [describe(target), "OK" if not problems else "NG: " + " / ".join(problems)]
        print("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")

    print()
    print(f"総合判定: {len(SCENARIOS) - len(ng)} / {len(SCENARIOS)} 件が期待どおり")
    print("NG: " + (", ".join(ng) if ng else "なし"))
    if args.baseline:
        print("修正前で期待どおりでないシナリオ: " + (", ".join(baseline_ng) if baseline_ng else "なし"))
    if tmp is not None:
        tmp.cleanup()
    sys.exit(0 if not ng else 1)


if __name__ == "__main__":
    main()
