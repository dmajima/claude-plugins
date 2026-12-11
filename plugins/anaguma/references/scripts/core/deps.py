# 注入口 Deps と既定の実体（08-impl-contracts の 7.2）
# 時計・乱数・ホーム側の基点・環境変数などは関数の引数で渡す。CLI の引数と環境変数からは渡せない
# 名前解決・送信・HTTP の取得・git・claude --version の既定の実体は、それぞれを使うモジュールの中で作る
# （本モジュールは socket・ssl・urllib・subprocess を import しない。INV-39 の走査を保つ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from core import envpolicy, names

# ホーム側の基点のホームからの相対（4.1。名前は core/names.py）
HOME_BASE_RELATIVE = names.DATA_ROOT_RELATIVE

_FIELDS = (
    "now",
    "local_tz",
    "monotonic",
    "sleep",
    "token_hex",
    "home_base",
    "env",
    "resolver",
    "transport",
    "http_fetch",
    "git",
    "client_version",
)


def _utc_now():
    return datetime.now(timezone.utc)


def _local_tz():
    return datetime.now().astimezone().tzinfo


def default_home_base():
    """Path.home()（Windows は USERPROFILE、POSIX は HOME）の下のホーム側の基点"""
    return os.path.join(str(Path.home()), *HOME_BASE_RELATIVE)


class Deps(object):
    """注入口。欄は 7.2 の表のとおり。None の欄は使う側のモジュールが既定を組み立てる"""

    __slots__ = _FIELDS

    def __init__(self, **kwargs):
        unknown = sorted(set(kwargs) - set(_FIELDS))
        if unknown:
            raise TypeError("Deps に無い欄: " + ", ".join(unknown))
        for name in _FIELDS:
            setattr(self, name, kwargs.get(name))

    def replace(self, **kwargs):
        """欄を差し替えた写しを返す（試験用）"""
        values = dict((name, getattr(self, name)) for name in _FIELDS)
        values.update(kwargs)
        return Deps(**values)

    def now_epoch(self):
        return int(self.now().timestamp())


def default_deps(**overrides):
    """本番の既定。overrides で一部の欄を差し替えられる（試験用）"""
    values = {
        "now": _utc_now,
        "local_tz": _local_tz(),
        "monotonic": time.monotonic,
        "sleep": time.sleep,
        "token_hex": secrets.token_hex,
        "home_base": default_home_base(),
        "env": envpolicy.allowed_env(),
        "resolver": None,
        "transport": None,
        "http_fetch": None,
        "git": None,
        "client_version": None,
    }
    values.update(overrides)
    return Deps(**values)


def ensure(deps):
    """deps が None なら既定を組み立てる（各サブコマンドの main(argv, deps=None) の約束）"""
    return default_deps() if deps is None else deps
