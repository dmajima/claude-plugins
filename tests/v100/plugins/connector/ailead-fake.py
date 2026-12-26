"""fetch_share.py を、通信の入口だけを偽の応答に差し替えて動かす。

標準入力に {"key": 共有キー, "payload": 応答の本文} を渡し、fetch_share.py とその引数を続けて指定する。
結果（終了コード・要求の回数・表示）を JSON で返す。共有ページを 1 回、GraphQL を 1 回だけ呼ぶ筋書きで使う。
"""
import json
import runpy
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, TextIOWrapper
from types import SimpleNamespace
from unittest.mock import Mock

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def forbid_network(event, _):
    if event.startswith("socket."):
        raise AssertionError("Offline test attempted network access")


sys.addaudithook(forbid_network)


class RequestError(Exception):
    pass


def response(text="", data=None):
    if data is not None:
        text = json.dumps(data, ensure_ascii=False)
    r = Mock(status_code=200, text=text, content=text.encode("utf-8"), reason="never-echo-reason")
    r.iter_content.return_value = [r.content]
    return r


params = json.load(sys.stdin)
base_url = "https://dashboard.ailead.app"
page = '{"buildId":"never-echo-build"} "/_next/static/chunks/pages/share/%5Bkey%5D-1.js"'
client = SimpleNamespace(
    Response=Mock, get=Mock(side_effect=[response(page)]), post=Mock(side_effect=[response(data=params["payload"])]),
    exceptions=SimpleNamespace(HTTPError=RequestError, RequestException=RequestError),
)
sys.modules["requests"] = client
sys.argv = sys.argv[1:]
code = 0
output = TextIOWrapper(BytesIO(), encoding="utf-8", write_through=True)
errors = TextIOWrapper(BytesIO(), encoding="utf-8", write_through=True)
with redirect_stdout(output), redirect_stderr(errors):
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except SystemExit as error:
        code = error.code
for request in client.get.call_args_list + client.post.call_args_list:
    assert request.kwargs["allow_redirects"] is False
    assert request.kwargs["stream"] is True
assert [call.args[0] for call in client.get.call_args_list] == [base_url + "/share/" + params["key"]]
for post in client.post.call_args_list:
    assert post.args[0] == base_url + "/api/v2/graphql"
    assert post.kwargs["json"]["operationName"] == "externalShare"
    assert post.kwargs["json"]["variables"] == {"key": params["key"]}
    assert post.kwargs["json"]["extensions"]["buildId"] == "never-echo-build"
stdout = output.buffer.getvalue().decode("utf-8")
stderr = errors.buffer.getvalue().decode("utf-8")
print(json.dumps({"code": code, "get": client.get.call_count, "post": client.post.call_count,
                  "stdout": stdout, "stderr": stderr}, ensure_ascii=False))
