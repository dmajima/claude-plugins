# 面の表と許可名の試験の共通の偽物（13-desktop-contracts の 7 章の profiles_data・allowlist_data・set_fact・profiles_with）
# - profiles_data・allowlist_data: 実物の面の表と許可名の写し（辞書）
# - set_fact・profiles_with: 面の表の欄を差し替えた辞書と表（observed・decided には試験の参照を入れる）
# 試験の外では使わない（ファイルを書かない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import copy
import os

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, surface  # noqa: E402

# 観測の記録の参照の偽物（試験で observed にするときの値）
TEST_OBSERVED = {"ref": "試験の偽物（observed の形）", "client_version": "2.1.317", "date": "2026-11-29"}
TEST_DECIDED = {"ref": "試験の決定"}


def _real(path):
    with open(path, "r", encoding="utf-8") as handle:
        return jsonio.loads(handle.read())


def profiles_data():
    """実物の面の表の写し（辞書）"""
    return copy.deepcopy(_real(surface.profiles_path()))


def allowlist_data():
    """実物の許可名の写し（辞書）"""
    return copy.deepcopy(_real(surface.allowlist_path()))


def set_fact(data, surface_name, field, value, status="observed"):
    """面の表の辞書の 1 つの欄を差し替える（observed・decided には試験の参照を入れる）"""
    fact = {"value": value, "status": status}
    if status == "observed":
        fact["observed"] = dict(TEST_OBSERVED)
    elif status == "decided":
        fact["decided"] = dict(TEST_DECIDED)
    data["surfaces"][surface_name][field] = fact
    return data


def profiles_with(*changes):
    """実物の面の表に (面, 欄, 値) か (面, 欄, 値, 印) の差し替えを当てて読んだ表（surface.Profiles）"""
    data = profiles_data()
    for change in changes:
        set_fact(data, *change)
    return surface.parse_profiles(data)
