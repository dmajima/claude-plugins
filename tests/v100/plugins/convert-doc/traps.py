"""開いたプロジェクトに置かれた偽物と、取得先の代わりにする依存の検体を作る。標準ライブラリだけで動く。

使い方: python -I -B traps.py <偽物を置くフォルダ> <検体を置くフォルダ>
偽物は、起こされると <名前>.ran を残す。標準出力に、検体の SHA-256 を出す。../convert-doc.test.mjs が呼ぶ。
"""
import ensurepip
import hashlib
import io
import sys
import zipfile
from pathlib import Path

opened, links = map(Path, sys.argv[1:])
mark = "import pathlib\npathlib.Path(r'{}').touch()\n"
for name in ("pip", "venv", "playwright"):
    (opened / f"{name}.py").write_text(mark.format(opened / f"{name}.py.ran"), encoding="utf-8")
if sys.platform == "win32":
    # pip の入口に使われる起動用のプログラムに、跡を残すだけの処理をつなぐ。
    with zipfile.ZipFile(next((Path(ensurepip.__file__).parent / "_bundled").glob("pip-*.whl"))) as wheel:
        launcher = wheel.read("pip/_vendor/distlib/t64.exe")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("__main__.py", mark.format(opened / "rustc.exe.ran"))
    (opened / "rustc.exe").write_bytes(launcher + f'#!"{sys.executable}" -I -S\n'.encode() + data.getvalue())

sample = links / "sample_part-1.0-py3-none-any.whl"
about = "sample_part-1.0.dist-info"
parts = {
    "sample_part.py": "",
    f"{about}/METADATA": "Metadata-Version: 2.1\nName: sample-part\nVersion: 1.0\n",
    f"{about}/WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
}
with zipfile.ZipFile(sample, "w") as archive:
    for path, text in parts.items():
        archive.writestr(path, text)
    archive.writestr(f"{about}/RECORD", "".join(f"{path},,\n" for path in [*parts, f"{about}/RECORD"]))
print(hashlib.sha256(sample.read_bytes()).hexdigest())
