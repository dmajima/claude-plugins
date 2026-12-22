"""Exercise both installed PPTX importers against real file symlinks in a private temp directory."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import hashlib
import json
import platform
import subprocess
import tempfile
from pathlib import Path

import lxml
import pptx


def check(root, run, host, folder):
    cache = run / "local" / (host + "-run") / "home" / ("." + host) / "plugins/cache"
    plugin, = (cache / ("dmajima-" + host + "-plugins") / "convert-doc").iterdir()
    script = "references/scripts/convert-from-pptx/convert_from_pptx.py"
    hashes = {}
    for name in (script, "references/scripts/shared/doc_paths.py"):
        data = (plugin / name).read_bytes().replace(b"\r\n", b"\n")
        assert data == (root / "plugins/convert-doc" / name).read_bytes().replace(b"\r\n", b"\n")
        hashes[name] = hashlib.sha256(data).hexdigest()
    deck = pptx.Presentation()
    deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = "図書室テスト"
    deck.save(folder / "sample.pptx")

    def invoke(out, *args):
        return subprocess.run([sys.executable, str(plugin / script), "sample.pptx", out, *args],
                              cwd=folder, capture_output=True, encoding="utf-8")

    result = invoke("control.md")
    assert result.returncode == 0, result.stderr
    assert "図書室テスト" in (folder / "control.md").read_text(encoding="utf-8")
    original = folder / "original.md"
    original.write_text("keep", encoding="utf-8")
    link = folder / "symlink.md"
    link.symlink_to(original)
    checks = []
    for flags in ([], ["--force"]):
        result = invoke(link.name, *flags)
        assert result.returncode == 1 and "Refusing to write through symlink" in result.stderr, result.stderr
        assert link.is_symlink() and link.resolve() == original and original.read_bytes() == b"keep"
        checks.append({"flags": flags, "exit": result.returncode, "linkAndTargetPreserved": True})
    return {"host": host, "version": plugin.name, "control": True, "hashes": hashes, "rejected": checks}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    run = root / ".agent/.local/work" / sys.argv[1]
    assert run.name.startswith("biz-") and run.resolve().parent == root / ".agent/.local/work"
    reports = []
    for host in ("claude", "codex"):
        with tempfile.TemporaryDirectory() as dest:
            reports.append(check(root, run, host, Path(dest)))
    print(json.dumps(dict(os=platform.platform(), python=platform.python_version(),
                          pptx=pptx.__version__, lxml=lxml.__version__, reports=reports), indent=2))
