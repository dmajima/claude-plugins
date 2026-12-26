"""付与（apply_license.py）と検証（verify_license.py）が使う共通の部品。単独では動かさない。"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# <Skill>/scripts/license/ から見た雛形。Skill の中の並びは、正本でも配布物でも同じ。
TEMPLATE = Path(__file__).resolve().parents[2] / "references" / "template" / "LICENSE"
NOTICES = "THIRD_PARTY_NOTICES.md"
TARGETS = ("portable", "codex", "copilot", "claude-code")
YEAR = re.compile(r"\d{4}(?:-\d{4})?")
COPYRIGHT = "Copyright (c)"


class Parser(argparse.ArgumentParser):
    """引数の誤りを終了コード 1 にする。既定の 2 は、検証で LICENSE が無いときの値と重なる。"""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: {message}\n")


@dataclass(frozen=True)
class Place:
    root: Path
    layout: str  # source（新構成の正本）・legacy（旧構成）・output（生成した配布物）


def locate(given):
    """対象のディレクトリから、LICENSE と manifest のある場所と、構成の種類を決める。"""
    root = Path(os.path.abspath(given))
    if root != root.resolve():
        raise ValueError(f"リンクか、別の綴りを通っている: {given}")
    if (root / "targets.json").is_file():
        root = root / "core"
    if not root.is_dir():
        raise ValueError(f"ディレクトリが無い: {root}")
    standard = (root / "plugin.json").is_file()
    legacy = any((root / f".{host}-plugin" / "plugin.json").is_file() for host in ("claude", "codex"))
    if standard and legacy:
        raise ValueError(f"標準の plugin.json と、旧構成の manifest が両方ある: {root}")
    if not standard and not legacy:
        raise ValueError(f"plugin.json が無い: {root}")
    if root.parent.name in TARGETS and root.parent.parent.name == "distributions":
        return Place(root, "output")
    return Place(root, "source" if standard else "legacy")


def read_plain(path):
    """通常のファイルの内容。無ければ None。リンクを通るものは断る。"""
    if path.is_symlink() or path != path.resolve():
        raise ValueError(f"リンクを通っている: {path}")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"通常のファイルでない: {path}")
    return path.read_bytes()


def manifests(place):
    """manifest のパスから、元の内容と読み取った値への対応。旧構成では 1 つか 2 つある。"""
    candidates = [place.root / "plugin.json", place.root / ".claude-plugin" / "plugin.json",
                  place.root / ".codex-plugin" / "plugin.json"]
    found = {}
    for path in candidates:
        raw = read_plain(path)
        if raw is None:
            continue
        data = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(data, dict) or not data.get("name"):
            raise ValueError(f"manifest に name が無い: {path}")
        found[path] = raw, data
    if len({data["name"] for _, data in found.values()}) != 1:
        raise ValueError(f"manifest の name が一致しない: {place.root}")
    return found


def check_values(year, holder, author=None):
    if not YEAR.fullmatch(year):
        raise ValueError(f"年は 4 桁か、2024-2026 の形で書く: {year}")
    for label, value in (("著作権者", holder), ("作者名", author)):
        if value is not None and (not value.strip() or re.search(r"[{}\r\n]", value)):
            raise ValueError(f"{label}が空か、波括弧か改行を含む")


def load_entry(store, wanted):
    """保存済みのライセンス情報から、id の一致する 1 件を (年, 著作権者, 作者名) で返す。"""
    data = json.loads(Path(store).read_text(encoding="utf-8-sig"))
    # 書式版は formatVersion。それが無い前の書式では version。
    edition = data.get("formatVersion", data.get("version")) if isinstance(data, dict) else None
    entries = data.get("licenses") if edition == 1 else None
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise ValueError(f"書式が違う（formatVersion は 1、licenses は登録の配列）: {store}")
    found = [entry for entry in entries if entry.get("id") == wanted]
    if len(found) != 1:
        known = "、".join(str(entry.get("id")) for entry in entries) or "なし"
        raise ValueError(f"id が {wanted} の登録が {len(found)} 件ある。登録されている id: {known}")
    entry = found[0]
    if entry.get("type") != "MIT":
        raise ValueError(f"type が MIT でない: {wanted}")
    year, holder, author = str(entry.get("copyright_year", "")), entry.get("copyright_holder"), entry.get("author")
    if not isinstance(holder, str) or not isinstance(author, (str, type(None))):
        raise ValueError(f"著作権者か作者名が文字列でない: {wanted}")
    check_values(year, holder, author)
    return year, holder, author


def add_store_options(parser):
    parser.add_argument("--info", type=Path, metavar="JSON", help="保存済みのライセンス情報（license-info.json）")
    parser.add_argument("--license-id", metavar="ID", help="--info のうち、使う登録の id")


def store_entry(parser, args):
    """--info と --license-id で指定された登録。指定が無ければ None。"""
    if (args.info is None) != (args.license_id is None):
        parser.error("--info と --license-id は、両方を指定する")
    return None if args.info is None else load_entry(args.info, args.license_id)


def third_party_problem(root):
    """出典の台帳とライセンスの本文が食い違っていれば、その内容。そろっているか、どちらも無ければ None。"""
    notices = read_plain(root / NOTICES)
    folder = root / "licenses"
    texts = {path.relative_to(root).as_posix() for path in folder.rglob("*") if path.is_file()} if folder.is_dir() else set()
    if notices is None and not texts:
        return None
    if notices is None:
        return f"licenses/ があるのに、{NOTICES} が無い"
    if not texts:
        return f"{NOTICES} があるのに、licenses/ にライセンスの本文が無い"
    # URL の中の licenses/ は数えない。
    named = {"licenses/" + name.rstrip(".,") for name in
             re.findall(r"(?<![\w/.:-])(?:\./)?licenses/([^\s()\[\]`|、。]+)", notices.decode("utf-8-sig"))}
    if named - texts:
        return f"{NOTICES} にある本文が無い: {'、'.join(sorted(named - texts))}"
    if texts - named:
        return f"{NOTICES} に出典が無い: {'、'.join(sorted(texts - named))}"
    return None
