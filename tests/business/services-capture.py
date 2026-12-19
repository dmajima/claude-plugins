"""Use an isolated Chromium to perform the two actual captures, including a failed save."""
import os
from pathlib import Path
import runpy
import sys
from unittest.mock import patch
from playwright.sync_api import BrowserType

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
entry = sys.argv[1]
module = runpy.run_path(entry)
root = Path.cwd()
mocks = root / "mocks"
mocks.mkdir()
(root / ".agent").mkdir()
(root / ".agent/design-bridge.json").write_text('{"type":"design-system"}', encoding="utf-8")
(mocks / "S001_login.html").write_text('<!doctype html><main style="height:22000px">ログイン</main>', encoding="utf-8")
(mocks / "S002_home.html").write_text("<main>ホーム</main>", encoding="utf-8")
outside = root / "mocks-other"
outside.mkdir()
original = outside / "keep.png"
original.write_bytes(b"preserve")
dest = root / "images"
dest.mkdir()
(dest / "S002_home.png").hardlink_to(original)
assert module["allowed_file"]((mocks / "S001_login.html").as_uri(), mocks)
assert not module["allowed_file"](original.as_uri(), mocks)
assert not module["allowed_file"](mocks.as_uri() + "/%2e%2e/mocks-other/keep.png", mocks)
assert not module["allowed_file"]("https://example.invalid/", mocks)
launch = BrowserType.launch


def local(self, **kwargs):
    return launch(self, executable_path=os.environ["DOCUMENTS_CHROMIUM"], **kwargs)


sys.argv = [entry, "--project-root", str(root), "--mocks-dir", "mocks", "--out-dir", "images", "--width", "320"]
with patch.object(BrowserType, "launch", local):
    assert module["main"]() == 1
png = (dest / "S001_login.png").read_bytes()
assert png.startswith(b"\x89PNG\r\n\x1a\n") and int.from_bytes(png[20:24], "big") == 20000
assert original.read_bytes() == (dest / "S002_home.png").read_bytes() == b"preserve"
assert sorted(p.name for p in dest.iterdir()) == ["S001_login.png", "S002_home.png"]
