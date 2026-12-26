"""プラグインに MIT の LICENSE を置き、plugin.json の license を MIT にする。

既定は、変更の予定と要約値（digest）を出すだけ。承認を得た digest を --apply に渡したときだけ書く。

対象:
  新構成  sources/<名前>（または sources/<名前>/core）。LICENSE と plugin.json
  旧構成  plugins/<名前>。LICENSE と、置いてある方の .claude-plugin/plugin.json・.codex-plugin/plugin.json
  distributions/ の下は生成物なので断る。

終了コード: 0 は成功、1 は失敗（何も書いていないか、書いた分を戻した）。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plugin_license import TEMPLATE, Parser, add_store_options, check_values, locate, manifests, read_plain, store_entry


def writable(place):
    root = place.root
    if place.layout == "output":
        raise ValueError(f"生成した配布物は直さない。正本 sources/{root.name}/core を直してから、build する")
    if root.parent.name == "plugins" and (root.parents[1] / "sources" / root.name / "targets.json").is_file():
        raise ValueError(f"取り込み済みの旧構成は凍結している。正本 sources/{root.name}/core を直す")


def encode(text, original, layout):
    """新構成は UTF-8（BOM なし）と LF にそろえる。旧構成は、元の BOM と改行を保つ。"""
    raw = b"" if original is None or layout == "source" else original
    if b"\r\n" in raw:
        text = text.replace("\n", "\r\n")
    return text.encode("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8")


def plan(place, year, holder, author):
    body = TEMPLATE.read_text(encoding="utf-8").replace("{year}", year).replace("{copyright_holder}", holder)
    license_path = place.root / "LICENSE"
    old = read_plain(license_path)
    changes = {license_path: (old, encode(body, old, place.layout))}
    for path, (raw, meta) in manifests(place).items():
        after = {**meta, "license": "MIT"}
        named = meta.get("author") or {}
        if author and not named.get("name"):
            after["author"] = {**named, "name": author}
        text = json.dumps(after, ensure_ascii=False, indent=2) + "\n"
        changes[path] = raw, raw if after == meta else encode(text, raw, place.layout)
    snapshot = [[str(path), old and hashlib.sha256(old).hexdigest(), hashlib.sha256(new).hexdigest()]
                for path, (old, new) in changes.items()]
    digest = hashlib.sha256(json.dumps(snapshot).encode("utf-8")).hexdigest()
    return digest, {path: pair for path, pair in changes.items() if pair[0] != pair[1]}


@contextmanager
def staged(path, data):
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        draft = Path(out.name)
        try:
            out.write(data)
            os.chmod(draft, mode)
        except BaseException:
            out.close()
            draft.unlink(missing_ok=True)
            raise
    try:
        yield draft
    finally:
        draft.unlink(missing_ok=True)


def write(place, values, approved, changes):
    lock = place.root / ".license.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError(f"別の適用が動いているか、前の適用が途中で終わっている。動いていないことを確かめて、空のフォルダを消す: {lock}") from None
    try:
        with ExitStack() as stack:
            ready = {path: stack.enter_context(staged(path, new)) for path, (_, new) in changes.items()}
            if plan(place, *values)[0] != approved:
                raise ValueError("プレビューの後に、対象が変わった")
            written = []
            try:
                for path, draft in ready.items():
                    if read_plain(path) != changes[path][0]:
                        raise ValueError(f"適用の途中で、対象が変わった: {path}")
                    os.replace(draft, path)
                    written.append(path)
            except BaseException:
                for path in reversed(written):
                    old, new = changes[path]
                    if read_plain(path) != new:
                        continue
                    if old is None:
                        path.unlink()
                    else:
                        with staged(path, old) as draft:
                            os.replace(draft, path)
                raise
    finally:
        lock.rmdir()


def main():
    parser = Parser(description="プラグインに MIT ライセンスを付ける")
    parser.add_argument("target", type=Path, help="sources/<名前> か plugins/<名前>")
    parser.add_argument("--year", help="著作年。2026 か 2024-2026 の形")
    parser.add_argument("--holder", help="著作権者")
    parser.add_argument("--author", help="作者名。plugin.json に無いときだけ入れる")
    add_store_options(parser)
    parser.add_argument("--apply", metavar="DIGEST", help="承認を得たプレビューの digest")
    args = parser.parse_args()
    try:
        entry = store_entry(parser, args)
        if entry and (args.year or args.holder):
            parser.error("--info を使うときは、--year と --holder を指定しない")
        if not entry and not (args.year and args.holder):
            parser.error("--year と --holder の両方か、--info と --license-id が要る")
        year, holder, author = entry or (args.year, args.holder, None)
        values = year, holder, args.author or author
        check_values(*values)
        place = locate(args.target)
        writable(place)
        digest, changes = plan(place, *values)
        if args.apply is not None:
            if args.apply != digest:
                raise ValueError("digest が、今の対象から作ったプレビューと違う。プレビューからやり直す")
            write(place, values, digest, changes)
        print(json.dumps({"preview": args.apply is None, "digest": digest, "layout": place.layout,
                          "license": {"year": year, "holder": holder},
                          "changes": [path.relative_to(place.root).as_posix() for path in changes]}, ensure_ascii=False))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
