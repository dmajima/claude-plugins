"""プラグインの LICENSE・plugin.json・第三者の資料の台帳を照合する。読むだけで、何も書かない。

対象は、新構成の正本（sources/<名前>）、生成した配布物（distributions/<対象>/<名前>）、旧構成（plugins/<名前>）。
--info と --license-id を付けると、保存済みのライセンス情報（license-info.json）とも照合する。

終了コード:
  0  合格
  1  引数か、保存済みのライセンス情報の誤り
  2  LICENSE が無い
  3  本文が MIT の標準文と違う（著作権の行を除く）
  4  著作権の行が 1 行でないか、年か著作権者が正しくない
  5  plugin.json の license が MIT でない
  6  標準文の雛形が無い（導入の不備）
  7  plugin.json が無いか、読めない
  8  第三者の資料の台帳（THIRD_PARTY_NOTICES.md）と、ライセンスの本文（licenses/）がそろっていない
  9  保存済みのライセンス情報と違う
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plugin_license import (COPYRIGHT, TEMPLATE, YEAR, Parser, add_store_options, locate, manifests, read_plain, store_entry,
                            third_party_problem)


class Failure(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def check_text(root):
    """LICENSE の本文を標準文と比べ、著作権の行の (年, 著作権者) を返す。"""
    if not TEMPLATE.is_file():
        raise Failure(6, f"標準文の雛形が無い: {TEMPLATE}")
    try:
        raw = read_plain(root / "LICENSE")
        lines = None if raw is None else raw.decode("utf-8-sig").splitlines()
    except (OSError, ValueError) as exc:
        raise Failure(3, f"LICENSE を読めない: {exc}") from None
    if lines is None:
        raise Failure(2, f"LICENSE が無い: {root}")
    body = [line for line in lines if not line.startswith(COPYRIGHT)]
    if body != [line for line in TEMPLATE.read_text(encoding="utf-8").splitlines() if not line.startswith(COPYRIGHT)]:
        raise Failure(3, "LICENSE の本文が、MIT の標準文と違う")
    rows = [line for line in lines if line.startswith(COPYRIGHT)]
    if len(rows) != 1:
        raise Failure(4, f"著作権の行が {len(rows)} 行ある")
    year, _, holder = rows[0][len(COPYRIGHT):].strip().partition(" ")
    if not YEAR.fullmatch(year) or not holder.strip() or "{" in holder:
        raise Failure(4, f"著作権の行の年か著作権者が正しくない: {rows[0]}")
    return year, holder.strip()


def verify(place, entry):
    year, holder = check_text(place.root)
    try:
        found = manifests(place)
    except (OSError, ValueError) as exc:
        raise Failure(7, str(exc)) from None
    for path, (_, data) in found.items():
        if data.get("license") != "MIT":
            raise Failure(5, f"license が MIT でない: {path}")
    # 旧構成の直下には、台帳を置く場所が無い。
    problem = None if place.layout == "legacy" else third_party_problem(place.root)
    if problem:
        raise Failure(8, problem)
    if entry:
        wanted_year, wanted_holder, author = entry
        if (year, holder) != (wanted_year, wanted_holder):
            raise Failure(9, "LICENSE の年か著作権者が、保存済みのライセンス情報と違う")
        names = {(data.get("author") or {}).get("name") for _, data in found.values()}
        if author and names != {author}:
            raise Failure(9, "plugin.json の作者名が、保存済みのライセンス情報と違う")
    return year, holder


def main():
    parser = Parser(description="プラグインの MIT ライセンスを照合する")
    parser.add_argument("target", type=Path, help="sources/<名前>・distributions/<対象>/<名前>・plugins/<名前>")
    add_store_options(parser)
    args = parser.parse_args()
    try:
        entry = store_entry(parser, args)
    except (OSError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    try:
        try:
            place = locate(args.target)
        except ValueError as exc:
            raise Failure(7, str(exc)) from None
        year, holder = verify(place, entry)
    except Failure as failure:
        print(f"[FAIL] {failure}", file=sys.stderr)
        return failure.code
    print(f"[PASS] {place.root}（{year}、{holder}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
