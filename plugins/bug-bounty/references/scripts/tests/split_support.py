# 分かれた形（Cowork）の試験の共通の偽物（12-desktop-cowork-design の 5.1・13-desktop-contracts の 7 章）
# - FakeClock: 秒の偽の時計（now は UTC の datetime・monotonic・epoch・advance）
# - SplitTree: 1 つの一時フォルダ W を、端末の綴り（実体パス）と仮想マシンの綴り（/sessions/s/mnt/W の形）の 2 通りで読む
# - OneWayFolder: 端末の側と仮想マシンの側の 2 つの実フォルダ。片方に書いた物を、偽の時計で決めた遅れの後に、もう片方へ写す
#   （None の遅れは写さない。片方向だけ見えるフォルダ）
# - make_dir_link・remove_dir_link・is_dir_link: フォルダのリンク（Windows は junction、ほかの OS はシンボリックリンク）の作成と外し
# - profiles_data・profiles_with・allowlist_data・set_fact: 実物の面の表と許可名を写し、欄を差し替えた辞書と表
# - split_profiles_with・enable_split・split_plugin_copy: 分かれた形を有効にした（cowork の enabled を真にした）試験用の表と、その表を
#   読み込みに返す差し替え・プラグインの写し（LD-129 の (3)。0.1.0 の実物は偽で止める。分かれた形の実装の試験は 0.2.0 のために
#   この表で回す）
# 試験の外では使わない（書き込みは一時フォルダの中だけ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import atexit
import copy
import datetime
import os
import posixpath
import shutil
import stat
import tempfile
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
if _SCRIPTS not in sys.path:
    sys.path[:0] = [_SCRIPTS]

from core import jsonio, paths, surface  # noqa: E402

VM_MOUNT = "/sessions/s/mnt"
BASE_PARTS = (".claude", ".local", "plugins", "bug-bounty")
BASE_DIRS = ("control", "pending", "work")
START = datetime.datetime(2026, 11, 29, 0, 0, 0, tzinfo=datetime.timezone.utc)
# 観測の記録の参照の偽物（試験で observed にするときの値）
TEST_OBSERVED = {"ref": "試験の偽物（observed の形）", "client_version": "2.1.317", "date": "2026-11-29"}
TEST_DECIDED = {"ref": "試験の決定"}


class FakeClock(object):
    """秒の偽の時計。now は UTC の datetime、monotonic は始めからの経過、epoch は端末の時計の秒"""

    def __init__(self, start=START):
        self.start = start
        self.elapsed = 0.0

    def now(self):
        return self.start + datetime.timedelta(seconds=self.elapsed)

    def monotonic(self):
        return self.elapsed

    def epoch(self):
        return int(self.start.timestamp() + self.elapsed)

    def advance(self, seconds):
        if seconds < 0:
            raise ValueError("時計を戻さない")
        self.elapsed += seconds


def _below(path, root, sep):
    """path が root そのものか、区切りの境目で root の下か（兄弟の名前〔root-x〕を下に数えない）"""
    return path == root or path.startswith(root.rstrip(sep) + sep)


class SplitTree(object):
    """1 つの一時フォルダ W を、端末の綴り（host_root。実体パス）と仮想マシンの綴り（vm_root）の 2 通りで読む偽物。
    綴りの置き換えは区切りの境目で一致する接頭辞だけを置き換え、外の綴りは ValueError（12 の 3.3.3 の Write の形と同じ）"""

    def __init__(self, name="W", vm_mount=VM_MOUNT, plugin_version="0.1.0"):
        self.parent = tempfile.mkdtemp(prefix="bb-split-")
        self.host_root = os.path.realpath(os.path.join(self.parent, name))
        os.makedirs(self.host_root)
        self.vm_root = posixpath.join(vm_mount, name)
        # 仮想マシンから見えるプラグインのルートの綴り（W の外。版のフォルダ名で終わる）
        self.vm_plugin_root = posixpath.join(vm_mount, ".remote-plugins", "plugin_test", "bug-bounty", plugin_version)

    def close(self):
        shutil.rmtree(self.parent, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def host(self, *parts):
        return os.path.join(self.host_root, *parts)

    def vm(self, *parts):
        return posixpath.join(self.vm_root, *parts)

    def to_host(self, vm_path):
        """仮想マシンの綴り → 端末の綴り（W の下だけ）"""
        if not isinstance(vm_path, str) or not _below(vm_path, self.vm_root, "/"):
            raise ValueError("W の外の仮想マシンの綴りです")
        rest = vm_path[len(self.vm_root):].strip("/")
        return os.path.join(self.host_root, *rest.split("/")) if rest else self.host_root

    def to_vm(self, host_path):
        """端末の綴り → 仮想マシンの綴り（W の下だけ。区切りは端末の OS の規則）"""
        if not isinstance(host_path, str):
            raise ValueError("綴りが文字列ではありません")
        absolute = os.path.abspath(host_path)
        if not _below(os.path.normcase(absolute), os.path.normcase(self.host_root), os.sep):
            raise ValueError("W の外の端末の綴りです")
        rest = absolute[len(self.host_root):].strip(os.sep)
        return posixpath.join(self.vm_root, *rest.split(os.sep)) if rest else self.vm_root

    def vm_realpath(self, vm_path):
        """仮想マシンの綴りの実体パス（端末の側でリンクを解き、仮想マシンの綴りに戻す）"""
        return self.to_vm(os.path.realpath(self.to_host(vm_path)))

    def base_host(self):
        return self.host(*BASE_PARTS)

    def base_vm(self):
        return self.vm(*BASE_PARTS)

    def make_base(self):
        """W/.claude/.local/plugins/bug-bounty と control・pending・work を作り、(端末の綴り, 仮想マシンの綴り) を返す"""
        for name in BASE_DIRS:
            os.makedirs(os.path.join(self.base_host(), name), exist_ok=True)
        return self.base_host(), self.base_vm()

    def entry(self, plugin_root=None):
        """仮想マシンの綴りの ENTRY（既定はプラグインのルートの下の references/scripts/entry/bb.sh）"""
        return posixpath.join(plugin_root or self.vm_plugin_root, "references", "scripts", "entry", "bb.sh")

    def write_pending(self, run_id, nonce, clock=None, entry=None, ttl_s=600, uname="Linux", plugin_digest="0" * 64):
        """W の基点の pending に、--base work の B01 の形（schema.PENDING_WORK）の記録を書き、記録を返す"""
        self.make_base()
        now = (clock or FakeClock()).now()
        record = {
            "schema": "bb.pending/1",
            "run_id": run_id,
            "nonce_sha256": jsonio.sha256_hex(nonce),
            "entry": entry or self.entry(),
            "issued_at": jsonio.iso_utc(now),
            "expires_at": jsonio.iso_utc(now + datetime.timedelta(seconds=ttl_s)),
            "base_kind": "work",
            "base_vm": self.base_vm(),
            "uname": uname,
            "plugin_digest": plugin_digest,
        }
        path = os.path.join(self.base_host(), "pending", record["nonce_sha256"] + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(jsonio.canonical(record))
        return record


class OneWayFolder(object):
    """端末の側（host）と仮想マシンの側（vm）の 2 つの実フォルダ。片方に書いた物は、その側ではすぐ見え、もう片方には
    偽の時計で delay 秒の後に写る（delay が None なら写らない）。sleep を deps.sleep に渡すと、読み直しの待ちの間に写る"""

    SIDES = ("host", "vm")

    def __init__(self, delay_to_vm=0.0, delay_to_host=0.0, clock=None):
        self.parent = tempfile.mkdtemp(prefix="bb-oneway-")
        self.dirs = dict((side, os.path.realpath(os.path.join(self.parent, side))) for side in self.SIDES)
        for path in self.dirs.values():
            os.makedirs(path)
        # 写し先の側 → 遅れ（秒か None）
        self.delays = {"vm": delay_to_vm, "host": delay_to_host}
        self.clock = clock or FakeClock()
        self._queue = []
        self._seq = 0

    def close(self):
        shutil.rmtree(self.parent, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    @staticmethod
    def other(side):
        return "vm" if side == "host" else "host"

    def path(self, side, rel):
        if side not in self.SIDES:
            raise ValueError("側は host か vm です")
        return os.path.join(self.dirs[side], *rel.split("/"))

    def _put(self, side, rel, data):
        path = self.path(side, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp = path + ".tmp-oneway"
        with open(temp, "wb") as handle:
            handle.write(data)
        os.replace(temp, path)

    def _drop(self, side, rel):
        path = self.path(side, rel)
        if os.path.lexists(path):
            os.remove(path)

    def _schedule(self, side, rel, action, data=None):
        dest = self.other(side)
        delay = self.delays[dest]
        if delay is None:
            return
        self._seq += 1
        self._queue.append((self.clock.monotonic() + delay, self._seq, dest, rel, action, data))
        self.flush()

    def flush(self):
        """時刻が来た写しを、書いた順に当てる"""
        now = self.clock.monotonic()
        due = sorted(item for item in self._queue if item[0] <= now)
        self._queue = [item for item in self._queue if item[0] > now]
        for _due, _seq, dest, rel, action, data in due:
            if action == "put":
                self._put(dest, rel, data)
            else:
                self._drop(dest, rel)

    @staticmethod
    def _bytes(data):
        return data.encode("utf-8") if isinstance(data, str) else bytes(data)

    def write(self, side, rel, data):
        """side の側に書き（置き換え）、もう片方へ写す予定を入れる"""
        data = self._bytes(data)
        self._put(side, rel, data)
        self._schedule(side, rel, "put", data)

    def append(self, side, rel, data):
        """side の側の末尾に足し、足した後の全体をもう片方へ写す予定を入れる（jsonl の追記の偽物）"""
        current = self.read(side, rel) or b""
        self.write(side, rel, current + self._bytes(data))

    def remove(self, side, rel):
        self._drop(side, rel)
        self._schedule(side, rel, "remove")

    def read(self, side, rel):
        """side の側から見える中身（無ければ None）"""
        path = self.path(side, rel)
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as handle:
            return handle.read()

    def exists(self, side, rel):
        return os.path.lexists(self.path(side, rel))

    def sleep(self, seconds):
        """偽の時計を進めて写しを当てる（読み直しの待ちの deps.sleep に渡す）"""
        self.clock.advance(seconds)
        self.flush()

    def now(self):
        return self.clock.now()


# ---- フォルダのリンク（Windows の回でもリンクの停止を確かめる。rev-impl-tests の不足 1・LD-128 の (6)）----

# Windows の FILE_ATTRIBUTE_REPARSE_POINT（junction とシンボリックリンク）
REPARSE_POINT = 0x400


def make_dir_link(target, link):
    """link の場所に target を指すフォルダのリンクを作り、種類（"junction"・"symlink"）を返す。作れなければ None（呼ぶ側が
    skip か失敗を決める）。Windows は junction（権限が要らない。Python 3.8 以降の os.path.islink は junction に偽を返すので、本体が
    リンクの検出を islink だけに頼ると素通りする形を、Windows の回で確かめられる）、ほかの OS はシンボリックリンク"""
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(target, link)
            return "junction"
        os.symlink(target, link, target_is_directory=True)
        return "symlink"
    except (OSError, AttributeError, ImportError):
        return None


def remove_dir_link(link):
    """リンクそのものだけを外す（先には触れない。Windows の junction は rmdir で外す）"""
    if os.name == "nt":
        os.rmdir(link)
    else:
        os.remove(link)


def is_dir_link(path):
    """シンボリックリンクか junction（Windows の reparse point）か（lstat の属性で見る。無ければ偽）"""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)


# ---- 実物の面の表と許可名を写して差し替える ----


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


# ---- 分かれた形を有効にした試験用の表（LD-129 の (3)）----

# cowork の enabled を真にする差し替え（印は decided。試験の決定の参照）
SPLIT_ON = ("cowork", "enabled", True, "decided")


def split_profiles_with(*changes):
    """分かれた形を有効にした面の表に、さらに差し替えを当てて読んだ表（0.2.0 のための分かれた形の試験）"""
    return profiles_with(SPLIT_ON, *changes)


def enable_split(case, *changes):
    """surface.load_profiles が、分かれた形を有効にした面の表（と差し替え）を返すようにする（case の addCleanup で戻す。
    dispatch・probe・scope・guard などの本体は呼んだ時に surface.load_profiles を引くので、どの読み手にも効く）。読んだ表を返す"""
    table = split_profiles_with(*changes)
    patcher = mock.patch.object(surface, "load_profiles", return_value=table)
    patcher.start()
    case.addCleanup(patcher.stop)
    return table


def split_plugin_copy(dest):
    """開発の木のプラグインを dest に写し（__pycache__ を除く）、写しの面の表の cowork の enabled を、bb.sh の読む文字の形のまま
    true にする（bash の段の分かれた形の試験。LD-129 の (3)）。写しのプラグインのルートを返す"""
    shutil.copytree(paths.plugin_root(), dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    target = os.path.join(dest, "references", "safety", "surface-profiles.json")
    with open(target, "r", encoding="utf-8", newline="") as handle:
        text = handle.read()
    match = surface.PY_ENABLED_RE.search(text)
    if match is None:
        raise AssertionError("面の表の cowork の enabled が bb.sh の読む形でない")
    text = text[:match.start(1)] + "true" + text[match.end(1):]
    with open(target, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return dest


_SHARED = {}


def shared_split_plugin():
    """split_plugin_copy の写しを、試験の処理の中で 1 つだけ作って返す（試験は種で混ぜて回すので、モジュールの setUp にしない。
    写しを書き換えない試験だけが使う。処理の終わりに消す）"""
    if "root" not in _SHARED:
        parent = tempfile.mkdtemp(prefix="bb-split-plugin-")
        atexit.register(shutil.rmtree, parent, True)
        _SHARED["root"] = split_plugin_copy(os.path.join(parent, "bug-bounty"))
    return _SHARED["root"]
