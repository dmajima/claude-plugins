"""Run the installed entry point, replacing only its network boundary."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import runpy
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, TextIOWrapper
from types import SimpleNamespace
from unittest.mock import Mock


def forbid_network(event, _):
    if event.startswith("socket."):
        raise AssertionError("Offline test attempted network access")


sys.addaudithook(forbid_network)


class RequestError(Exception):
    pass


class HttpError(RequestError):
    def __init__(self, response):
        super().__init__(f"{response.reason} for url: https://example.invalid/never-echo-url")
        self.response = response


def response(text="", data=None, status=200):
    if data is not None:
        text = json.dumps(data, ensure_ascii=False)
    r = Mock(status_code=status, text=text, content=text.encode("utf-8"),
             reason="never-echo-reason")
    r.iter_content.return_value = [r.content]
    if status >= 400:
        r.raise_for_status.side_effect = HttpError(r)
    return r


params = json.load(sys.stdin)
number = params["id"]
retry = params["retry"]
base_url = "https://dashboard.ailead.app"
js_path = "/_next/static/chunks/pages/share/%5Bkey%5D-1.js"
page = '{"buildId":"never-echo-build"} "' + js_path + '"'
new_hash = "b" * 64


def pages():
    if number == 7:
        return
    if number == 3:
        yield response(status=404)
        return
    yield response(page)
    if not retry:
        return
    assert client.post.call_count == 1
    if number == 10:
        yield response("never-echo-no-matching-hash")
    elif number == 14:
        yield response("never-echo-chunk-error", status=500)
    else:
        rejected = client.post.call_args.kwargs["json"]["extensions"]["operationHash"]
        assert rejected != new_hash
        chunk_hash = rejected if number == 13 else new_hash
        yield response(f'externalShare/dataflow/query hash:"{chunk_hash}"')


posts = [response(data=params["payload"])]
if retry:
    stale = {"errors": [{"message": "never-echo-stale", "extensions": {"code": retry}}]}
    posts.insert(0, response(data=stale, status=400 if retry == "BAD_REQUEST" else 200))
elif number == 6:
    posts = [response(data={"errors": [{"message": "never-echo-password-required"}]})]
elif number == 12:
    posts = [response("never-echo-gateway-error", status=400)]
client = SimpleNamespace(
    Response=Mock, get=Mock(side_effect=pages()), post=Mock(side_effect=posts),
    exceptions=SimpleNamespace(HTTPError=HttpError, RequestException=RequestError),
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
expected_urls = [] if number == 7 else [base_url + "/share/" + params["key"]]
if retry:
    expected_urls.append(base_url + js_path)
assert [call.args[0] for call in client.get.call_args_list] == expected_urls
for post in client.post.call_args_list:
    assert post.args[0] == base_url + "/api/v2/graphql"
    assert post.kwargs["json"]["operationName"] == "externalShare"
    assert post.kwargs["json"]["variables"] == {"key": params["key"]}
    assert post.kwargs["json"]["extensions"]["buildId"] == "never-echo-build"
if number == 2:
    assert client.post.call_args.kwargs["json"]["extensions"]["operationHash"] == new_hash
output.flush()
errors.flush()
stdout = output.buffer.getvalue().decode("utf-8")
stderr = errors.buffer.getvalue().decode("utf-8")
assert "never-ec" not in stdout + stderr
for post in client.post.call_args_list:
    operation_hash = post.kwargs["json"]["extensions"]["operationHash"]
    assert len(operation_hash) == 64
    assert operation_hash[:8] not in stdout + stderr
print(json.dumps({"code": code, "get": client.get.call_count, "post": client.post.call_count,
                  "stdout": stdout, "stderr": stderr}, ensure_ascii=False))
