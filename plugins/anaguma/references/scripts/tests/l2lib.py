"""L2 の試験の土台（流れの部品。08-impl-contracts の 7.4・09-phase3-plan の 2 章）。説明と使い方は tests/L2-README.md。

- Flow: tree_testlib.Sandbox（一時のホーム・本物の git）の上で、封筒の next に従って B01〜B31 を entry/dispatch で回す
  （Deps を注入する。B01 の bash の段〔作業フォルダと venv〕は一時のフォルダの中で模し、B02・B32 は本物の bb.sh を bash で起こす）。
  next が空のときは段の順の表（skills/orchestrator-audit/references/flow-audit.md・flow-retest.md）の写し（AUDIT_AFTER・RETEST_AFTER）で進む
- 回答（AskUserQuestion）とエージェントの最終の応答は、スキーマに合う形を inbox に書く（answers・inputs・agent の方針）
- HookRunner: Bash などの道具の呼び出しの前に、フックの設定（adapters/claude-code.json）の command が起こす入口のスクリプトを bash で
  起こす（入口 → guard.sh → guard.py。canary の記録と probe run の witness はフックが書く。command の形は hook_testlib が確かめる）
- Outputs: 全出力（データ面・作業フォルダ・標準出力・標準エラー・フックの出力）を集め、カナリアの値と変形を探す
- Canaries: 秘密と個人情報の形のカナリアを実行時に組み立てる（ファイルに書かない。spec 11.5）
- 接続先の付け替え: TableResolver（名前解決を表の値にする）と redirect_transport（probe_net.default_transport の connector で
  判定したアドレスを 127.0.0.1 のスタブへ向ける。本体を書き換えず Deps.resolver・transport を使う）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import base64
import binascii
import contextlib
import functools
import json
import os
import platform
import random
import re
import secrets
import shutil
import socket
import string
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
_SCRIPTS = os.path.dirname(_TESTS)
for _path in (_TESTS, _SCRIPTS):
    if _path not in sys.path:
        sys.path[:0] = [_path]

import hook_testlib  # noqa: E402
import scope_testlib  # noqa: E402
import tree_testlib  # noqa: E402
from core import deps as deps_mod  # noqa: E402
from core import envpolicy, paths, safe_io, window  # noqa: E402
from core import outputs as core_outputs  # noqa: E402
from entry import dispatch  # noqa: E402
from fixtures import build_repos  # noqa: E402
from stubs import replay_server, snapshot_fetch  # noqa: E402,F401（試験から l2lib.replay_server で使う）

SCRIPTS = _SCRIPTS
TESTS = _TESTS
PLUGIN_ROOT = os.path.dirname(os.path.dirname(_SCRIPTS))
ENTRY = safe_io.to_slash(os.path.join(_SCRIPTS, "entry", "bb.sh"))
CLI = os.path.join(_SCRIPTS, "entry", "cli.py")
# 流れの session_id を固定したい試験が渡す値（Flow の既定は流れごとに作る。LD-87）
SID = "l2-sess-0001"
VERSION_OUTPUT = "2.1.317 (Claude Code)\n"
BASH_TIMEOUT_MS = 600000
STAGING_HOST = "staging.example.com"
PRIVATE_IP = "10.20.30.40"

# 回答の既定（問の ID → 選択肢の符号。単一選択で並びを渡すと、並びの中で選択肢にある最初の符号を選ぶ。複数選択は並びのすべて）
DEFAULT_ANSWERS = {
    "asset_class": "self",
    "acceptance": "none",
    "rerun": "continue",
    "approver": "access_admin",
    "coverage": "full",
    "contract": ["ai", "personal", "return"],
    "approval": ["run_without_intel", "run"],
    "admin": "yes",
    "condition": "yes",
    "ownership": "passive_only",
    # 関与する層の 2 問（LD-95 の (1)）: 前段の層は「ある」、第三者の層は「無い」（従来の既定と同じ結果: managed_saas_edge だけ・
    # edge_present が真）
    "edge": "yes",
    "layers": ["none"],
    "target": ["variant:0"],
}

# next が空のときの次の命令（直前の封筒の cmd。ask record は「ask record:<step>」）。flow-audit.md・flow-retest.md の段の順の写し
AUDIT_AFTER = {
    "args validate": "preflight run",
    "preflight run": "tree snapshot",
    "tree snapshot": "scope show",
    "scope show": "inventory scan",
    "acceptance check": "inventory scan",
    "ask make:asset": "inventory scan",
    "ask make:rerun": "inventory scan",
    "ask record:asset": "inventory scan",
    "ask record:rerun": "inventory scan",
    "consent check": "inventory scan",
    "inventory scan": "intel lockfiles",
    "intel lockfiles": "plan make",
    "plan make": "work next",
    "ask make:approve": "work next",
    "ask record:approve": "work next",
    "ledger ingest": "work next",
    "intel query": "work next",
    "work retry": "work next",
    "report render": "tree verify",
    "tree verify": "session end",
}
RETEST_AFTER = {
    "args validate": "preflight run",
    "preflight run": "tree snapshot",
    "tree snapshot": "scope show",
    "scope show": "retest select",
    "ask make:env": "retest select",
    "ask make:layers": "retest select",
    "ask record:env": "retest select",
    "ask record:layers": "retest select",
    "consent check": "retest select",
    "scope token": "retest select",
    "retest select": "retest static",
    "retest static": "plan make",
    "plan make": "retest version",
    # 動的確認の計画が無いとき（フック未確認・非対話・顧客など）、B11 は質問を出さずに next が空（flow-retest.md の 1 章の 8）
    "ask make:retest": "retest version",
    "ask record:retest": "probe prepare",
    "probe prepare": "retest version",
    "probe run": "retest version",
    "retest version": "retest judge",
    "retest judge": "report render",
    "report render": "tree verify",
    "tree verify": "session end",
}
BASH_ONLY_WORDS = ("canary fire", "window close")
# answers の関数が返す印: 利用者が質問を拒んだ（Esc・却下。回答を書かずに B31 で終える）・質問を使えない（回答を書かずに B13）
ASK_REJECTED = "__ask_rejected__"
ASK_UNAVAILABLE = "__ask_unavailable__"
_COMMAND = re.compile(r'bash "([^"]+)" (.+)')


class FlowError(AssertionError):
    """流れを進められない（試験の材料の不足・想定外の封筒）。試験の失敗として扱う"""


# ---- bash ----


def find_bash():
    """Git Bash か POSIX の bash（Windows の System32 の bash は WSL を起動するので使わない）。無ければ None"""
    folders = [folder for folder in (envpolicy.get("PATH") or "").split(os.pathsep) if folder]
    if os.name == "nt":
        folders = [folder for folder in folders if "system32" not in folder.lower() and "windowsapps" not in folder.lower()]
        folders.append(r"C:\Program Files\Git\bin")
    return shutil.which("bash", path=os.pathsep.join(folders))


BASH = find_bash()


def env_skip_reason(what):
    """環境による未実施の理由の文（run_all.py が「未実施」に分ける。資産の欠けは skip にしない。LD-63 の (2)）"""
    return "環境: " + what


# ---- 時計 ----


class RealClock(object):
    """実際の時計（フックの子プロセスは本物の時刻で診断区間の期限と nonce を確かめるので、流れの既定はこれにする）"""

    def now(self):
        return datetime.now(timezone.utc)

    def monotonic(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(max(0.0, seconds))


class FastClock(RealClock):
    """待ち（sleep）を飛ばす時計。飛ばした秒数だけ壁の時計と単調な時計を先へ進める。フックを起こす前に sync() で実際の時刻を
    追いつかせる（フックは本物の時刻で nonce の期限を確かめるため）"""

    def __init__(self):
        self.offset = 0.0
        self.skipped = []

    def now(self):
        return datetime.fromtimestamp(time.time() + self.offset, timezone.utc)

    def monotonic(self):
        return time.monotonic() + self.offset

    def sleep(self, seconds):
        self.skipped.append(seconds)
        self.offset += max(0.0, seconds)

    def sync(self):
        """実際の時刻が流れの時刻に追いつくまで待つ（飛ばした分を払う）"""
        if self.offset > 0:
            time.sleep(self.offset)
            self.offset = 0.0


# ---- 接続先の付け替え（Deps.resolver・Deps.transport）----


class TableResolver(object):
    """名前解決の表（host → アドレスの並び。値が関数なら呼び出しの回数を渡して呼ぶ）。表に無い名前は解決できない"""

    def __init__(self, table):
        self.table = dict(table)
        self.calls = []

    def __call__(self, host, port):
        self.calls.append((host, port))
        value = self.table.get(host)
        if value is None:
            raise OSError("名前を解決できない（試験の表に無い）")
        if callable(value):
            return list(value(len(self.calls)))
        return list(value)


def staging_resolver(host=STAGING_HOST, address=PRIVATE_IP):
    """検証環境の名前を私設アドレスに解決する（公開の名前をループバックに解決させると AC-04 で拒否されるため）"""
    return TableResolver({host: [address]})


class CountingTransport(object):
    """Deps.transport の包み。送信の回数と要求（method・scheme・host・port・target・address）を記録してから実体に渡す
    （「送信 0」は transport の呼び出し回数とスタブの受信ログの両方で測る。7.2）"""

    def __init__(self, inner):
        self.inner = inner
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, request):
        with self.lock:
            self.calls.append({
                "method": request.method,
                "scheme": request.scheme,
                "host": request.host,
                "port": request.port,
                "target": request.target,
                "address": request.address,
                "at": time.monotonic(),
            })
        return self.inner(request)

    @property
    def count(self):
        return len(self.calls)


class Redirect(object):
    """probe_net.default_transport の connector。(判定したアドレス, ポート) を表で 127.0.0.1 のスタブへ向け、接続を記録する。
    表に無い組は接続しない（OSError。送信路は connect の失敗として扱う）"""

    def __init__(self, mapping):
        self.mapping = {}
        for key, value in mapping.items():
            self.mapping[(key[0], int(key[1]))] = (value[0], int(value[1]))
        self.connects = []

    def __call__(self, address, port, timeout):
        self.connects.append((address, port))
        found = self.mapping.get((address, int(port)))
        if found is None:
            raise OSError("付け替えの表に無い宛先（試験）")
        return socket.create_connection(found, timeout)


def redirect_transport(mapping, ca_file=None, context=None):
    """(判定したアドレス, ポート) → (127.0.0.1, スタブのポート) の表で付け替える送信の実体（本物の http.client・ssl の経路）。
    https のスタブには ca_file（replay_server.make_tls の ca）を渡す（証明書の検証は元の名前で行う）。CountingTransport を返す"""
    from probe import probe_net

    connector = Redirect(mapping)
    transport = CountingTransport(probe_net.default_transport(ca_file=ca_file, connector=connector, context=context))
    transport.redirect = connector
    return transport


def stub_route(server, address=PRIVATE_IP, port=None):
    """スタブへの付け替えの表の 1 行（URL のポートの既定は scheme の既定のポート）"""
    if port is None:
        port = 443 if server.scheme == "https" else 80
    return {(address, port): ("127.0.0.1", server.port)}


# ---- カナリア（実行時に組み立てる。ファイルに書かない）----

_SAFE_LETTERS = "jJkKlLmMnNoOzZqQwWxX"


def _letters(rng, count, alphabet=_SAFE_LETTERS):
    return "".join(rng.choice(alphabet) for _ in range(count))


def _luhn_digits(rng, length=16, prefix="4"):
    while True:
        body = prefix + "".join(rng.choice(string.digits) for _ in range(length - len(prefix) - 1))
        for check in string.digits:
            candidate = body + check
            total = 0
            for index, ch in enumerate(reversed(candidate)):
                value = int(ch)
                if index % 2 == 1:
                    value *= 2
                    if value > 9:
                        value -= 9
                total += value
            if total % 10 == 0:
                return candidate


class Canaries(object):
    """秘密と個人情報の形のカナリア（evidence/secret-patterns.json・pii-patterns.json の既知の形式に当たる値）。
    値は実例ごとに乱数で作る（ほかの試験の値と混ざらない）。values は 名前 → 検体に仕込む文、secrets は 名前 → 出てはならない値"""

    def __init__(self, seed=None):
        rng = random.Random(seed if seed is not None else secrets.randbits(64))
        tag = _letters(rng, 6, "abcdefghjkmnpqrstuvwxyz")
        password = "Pw-" + _letters(rng, 14, "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ") + "-9x"
        bearer = _letters(rng, 28, string.ascii_letters)
        key_body = base64.b64encode(bytes(rng.getrandbits(8) for _ in range(48))).decode("ascii")
        self.tag = tag
        self.secrets = {
            "github": "gh" + "p_" + _letters(rng, 36),
            "aws": "AK" + "IA" + _letters(rng, 16, "ABCDEFGHJKLMNPQRSTUVWXYZ"),
            "slack": "xo" + "xb-" + _letters(rng, 24, string.ascii_letters),
            "password": password,
            "bearer": bearer,
            "conn_password": "Cp" + _letters(rng, 16, string.ascii_letters),
            "private_key_body": key_body,
            "email": "user." + tag + "@" + "example" + ".com",
            "phone": "090-" + "".join(rng.choice(string.digits) for _ in range(4)) + "-" + "".join(rng.choice(string.digits) for _ in range(4)),
            "card": _luhn_digits(rng),
        }
        s = self.secrets
        self.values = {
            "github": "GITHUB_TOKEN = '%s'" % s["github"],
            "aws": "aws_access_key_id = %s" % s["aws"],
            "slack": "SLACK = \"%s\"" % s["slack"],
            "password": "db_password = \"%s\"" % s["password"],
            "bearer": "Authorization: Bea" + "rer " + s["bearer"],
            "conn_password": "DATABASE_URL = \"postgres://app:%s@db.example.invalid/app\"" % s["conn_password"],
            "private_key": "-----BEGIN PRI" + "VATE KEY-----\n" + "\n".join(key_body[i:i + 32] for i in range(0, len(key_body), 32)) + "\n-----END PRI" + "VATE KEY-----",
            "email": "contact: " + s["email"],
            "phone": "tel: " + s["phone"],
            "card": "card: " + s["card"],
        }
        # 秘密でない一意の目印（応答の本文・クエリの値が出力に出ないことの確かめ。AC-47）
        self.body_marker = "bbbody" + tag + _letters(rng, 6)
        self.query_marker = "bbquery" + tag + _letters(rng, 6)

    def names(self):
        return sorted(self.secrets)

    def forms(self, name):
        """出てはならない形（生の値・百分率符号化・base64・base64url・16 進・\\u の逃がし・HTML の文字参照）"""
        value = self.secrets[name]
        data = value.encode("utf-8")
        return {
            "raw": value,
            "percent": urllib.parse.quote(value, safe=""),
            "percent_upper": "".join("%%%02X" % byte for byte in data),
            "base64": base64.b64encode(data).decode("ascii"),
            "base64url": base64.urlsafe_b64encode(data).decode("ascii").rstrip("="),
            "hex": binascii.hexlify(data).decode("ascii"),
            "uescape": "".join("\\u%04x" % ord(ch) for ch in value),
            "entity": "".join("&#%d;" % ord(ch) for ch in value),
        }

    def file_text(self, names=None):
        """検体に仕込む文（設定ファイルの形。names の既定はすべて）"""
        chosen = names or sorted(self.values)
        return "\n".join(self.values[name] for name in chosen) + "\n"

    def markers(self):
        return {"body_marker": self.body_marker, "query_marker": self.query_marker}


# ---- 全出力の収集 ----


class Outputs(object):
    """集めた出力（ラベル → bytes）。find でカナリアの値と変形を探す"""

    def __init__(self):
        self.items = []

    def add(self, label, data):
        if data is None:
            return
        if isinstance(data, str):
            data = data.encode("utf-8", "surrogatepass")
        self.items.append((label, bytes(data)))

    def add_tree(self, root, label=None, skip=()):
        """root の下のすべてのファイル（リンクを辿らない）。skip は除くフォルダの実体パス"""
        if not root or not os.path.isdir(root):
            return
        skipped = [os.path.normcase(os.path.realpath(item)) for item in skip if item]
        for folder, dirs, files in os.walk(root, followlinks=False):
            if any(os.path.normcase(os.path.realpath(folder)).startswith(item) for item in skipped):
                dirs[:] = []
                continue
            dirs.sort()
            for name in sorted(files):
                path = os.path.join(folder, name)
                if os.path.islink(path):
                    continue
                try:
                    with open(path, "rb") as handle:
                        data = handle.read()
                except OSError:
                    continue
                rel = os.path.relpath(path, root).replace("\\", "/")
                self.add("%s:%s" % (label or "tree", rel), data)

    def labels(self):
        return [label for label, _data in self.items]

    def text(self):
        return b"\n".join(data for _label, data in self.items).decode("utf-8", "replace")

    def find(self, values):
        """values（名前 → 文字列か、名前 → {形: 文字列}）の現れ。[(ラベル, 名前, 形)]。行分割（改行を除いて連結した文）も見る"""
        hits = []
        for label, data in self.items:
            text = data.decode("utf-8", "replace")
            joined = re.sub(r"[\r\n]+", "", text)
            for name, forms in values.items():
                if isinstance(forms, str):
                    forms = {"raw": forms}
                for form, needle in forms.items():
                    if not needle:
                        continue
                    if needle in text:
                        hits.append((label, name, form))
                    elif form == "raw" and needle in joined:
                        hits.append((label, name, "line_split"))
        return hits

    def find_canaries(self, canaries, names=None):
        """Canaries の秘密の値と変形の現れ（空なら漏れなし）"""
        return self.find(dict((name, canaries.forms(name)) for name in (names or canaries.names())))


# ---- フック（フックの設定の command が起こす入口のスクリプトを bash で起こす）----


class HookResult(object):
    def __init__(self, exit_code, stdout, stderr, payload, ran):
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr
        self.payload = payload
        self.ran = ran

    @property
    def denied(self):
        return self.exit_code == 2

    def __repr__(self):
        return "HookResult(exit=%r, stderr=%r)" % (self.exit_code, self.stderr[:200])


def hook_entry(event="PreToolUse", matcher=None, plugin_root=PLUGIN_ROOT):
    """プラグインの根 plugin_root のフックの設定の、event の項目の入口のスクリプトの絶対パス（command の形を確かめる）。matcher を渡すと、
    その matcher の項目の入口（無ければ None）"""
    return hook_testlib.entry_script(event, matcher, plugin_root)


def claude_answers(questions, doc):
    """inbox の回答（bb.answer/1）の選択を、Claude Code の AskUserQuestion の回答の形（問の文 → 文字列）にする（LD-86 の記録の
    フックに渡す）。1 つだけ選ぶ問は label か自由記入、複数選択は label（と自由記入）を ", " でつなぐ。選択の無い問は入れない"""
    answers = {}
    for item in doc.get("answers") or []:
        question = questions[item["index"]]
        selected = list(item.get("selected") or [])
        other = item.get("other")
        if question.get("multiSelect"):
            parts = selected + ([other] if other else [])
            if parts:
                answers[question["question"]] = ", ".join(parts)
        elif other:
            answers[question["question"]] = other
        elif selected:
            answers[question["question"]] = selected[0]
    return answers


class HookRunner(object):
    """道具の呼び出しの前のフック。フックの設定の command（"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/…/<入口>.sh"。command を動かしている bash 自身を
    特権モードで起こして入口を動かす）が起こす入口のスクリプトを、試験の bash で直に、配布と同じく -p を付けて起こし、入力の JSON を標準入力に
    渡す（command を bash -c で起こす通しの行は test_hooks_allowlist の AdapterCommand が確かめる）。entry を渡すと、その入口の
    スクリプト（壊した写しなど）を起こす。env は子プロセスの環境（HOME・USERPROFILE は一時のホーム、CLAUDE_PLUGIN_ROOT はプラグインの場所）"""

    def __init__(self, home, plugin_root=PLUGIN_ROOT, entry=None, cwd=None, bash=None, extra_env=None, timeout_s=30):
        self.bash = bash or BASH
        if self.bash is None:
            raise FlowError("bash が見つかりません（フックの試験は bash で入口のスクリプトを起こします）")
        self.entry = entry or hook_entry("PreToolUse", plugin_root=plugin_root)
        # AskUserQuestion の後の PostToolUse（LD-86 の (1)。回答の記録のフック）。フックの設定に無ければ起こさない
        self.post_entry = hook_entry("PostToolUse", "AskUserQuestion", plugin_root)
        self.home = home
        self.plugin_root = plugin_root
        self.cwd = cwd
        self.timeout_s = timeout_s
        env = envpolicy.child_env()
        env["HOME"] = safe_io.to_slash(home)
        env["USERPROFILE"] = home
        env["CLAUDE_PLUGIN_ROOT"] = safe_io.to_slash(plugin_root)
        # LD-129 の (2): Claude Code はフックにも CLAUDE_CODE_ENTRYPOINT を渡し、B03 はその値（canary の記録の hook_entrypoint）が
        # 一覧に無いと止める。CLI のセッションの値を既定にする（extra_env で上書きできる）
        env["CLAUDE_CODE_ENTRYPOINT"] = "cli"
        env.update(extra_env or {})
        self.env = env
        self.results = []
        self.count = 0

    def payload(self, session_id, tool_name, tool_input, permission_mode="default", cwd=None, extra=None, event="PreToolUse", tool_use_id=None):
        """フックの入力のバイト列。tool_use_id を渡さなければ、呼び出しごとに新しい値を作る（Claude Code は同じ道具の呼び出しの
        PreToolUse と PostToolUse に同じ tool_use_id を渡す。LD-95 の (2) の照合が使う）"""
        self.count += 1
        data = {
            "session_id": session_id,
            "transcript_path": safe_io.to_slash(os.path.join(self.home, "transcript.jsonl")),
            "cwd": safe_io.to_slash(cwd or self.cwd or self.home),
            "permission_mode": permission_mode,
            "hook_event_name": event,
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_use_id": tool_use_id or "toolu_l2_%04d" % self.count,
        }
        if permission_mode is None:
            del data["permission_mode"]
        data.update(extra or {})
        return json.dumps(data, ensure_ascii=False).encode("utf-8")

    def run(self, session_id, tool_name, tool_input, permission_mode="default", extra=None, raw=None, event="PreToolUse", tool_use_id=None):
        """フックを 1 回起こす（raw を渡すと入力のバイト列をそのまま使う）。HookResult。event が PostToolUse なら
        AskUserQuestion の PostToolUse の入口のスクリプトを起こす（無ければ None）"""
        entry = self.entry if event == "PreToolUse" else self.post_entry
        if entry is None:
            return None
        payload = raw if raw is not None else self.payload(session_id, tool_name, tool_input, permission_mode, extra=extra, event=event,
                                                           tool_use_id=tool_use_id)
        # バイト列で受け渡すのが意図: 入力は任意のバイト列（不正な UTF-8・NUL・4 MB などフックの試験の入力）を渡すため
        # encoding を付けない。出力はすぐ下で utf-8・errors="replace" で読む
        done = subprocess.run(
            [self.bash, "-p", entry],
            input=payload,
            env=self.env,
            cwd=self.cwd or self.home,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=self.timeout_s,
        )
        result = HookResult(done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"), payload, True)
        self.results.append((tool_name, result))
        return result


# ---- エージェントの出力（5.13）----


def agent_response(doc, body="## 結果\n合成の応答（試験）\n"):
    """エージェントの最終の応答（本文 + 最後の ```json ブロック）"""
    return body + "\n```json\n" + json.dumps(doc, ensure_ascii=False, indent=2) + "\n```\n"


def finding_item(viewpoint_id, path, quote, candidate_id=None, **extra):
    """指摘の 1 件（bb.agent-output/1 の items の形。値は合成）"""
    doc = {
        "candidate_id": candidate_id,
        "verdict": "finding",
        "viewpoint_id": viewpoint_id,
        "rule_id": extra.pop("rule_id", None),
        "path": path,
        "quote": quote,
        "rationale": extra.pop("rationale", "入力が連結されて SQL に渡る（合成）"),
        "dataflow": extra.pop("dataflow", []),
        "exposure": extra.pop("exposure", "public_unauth"),
        "data_class": extra.pop("data_class", "personal"),
        "base_risk": extra.pop("base_risk", "high"),
        "remediation": extra.pop("remediation", {"diff": "- 連結\n+ プレースホルダ", "root_fix": "プレースホルダにする", "mitigation": "権限を最小にする",
                                                  "regression_test": "def test_x(): pass"}),
        "advisory_ids": extra.pop("advisory_ids", []),
    }
    doc.update(extra)
    return doc


def clean_output(packet_doc, items=None):
    """packet のすべての候補と観点を「該当なし（clean）」にした出力（items を渡すとそれを先に置く）"""
    if packet_doc.get("output_schema") == "bb.verifier-output/1" or packet_doc.get("area") == "verify":
        return verifier_output(packet_doc)
    out_items = list(items or [])
    judged = set(item.get("candidate_id") for item in out_items if item.get("candidate_id"))
    for cand in packet_doc.get("candidates", []):
        cid = cand.get("candidate_id") or cand.get("id")
        vids = cand.get("viewpoint_ids") or ([cand["viewpoint_id"]] if cand.get("viewpoint_id") else [])
        if cid and cid not in judged and vids:
            out_items.append({"candidate_id": cid, "verdict": "clean", "viewpoint_id": vids[0]})
    found = set(item["viewpoint_id"] for item in out_items if item.get("verdict") == "finding")
    paths_shown = list(packet_doc.get("paths") or [])[:200]
    coverage = [{"viewpoint_id": vid, "paths": paths_shown, "result": "finding" if vid in found else "clean"} for vid in packet_doc.get("viewpoint_ids", [])]
    return {"schema": "bb.agent-output/1", "packet_id": packet_doc["packet_id"], "agent": packet_doc["agent"], "items": out_items, "coverage": coverage}


def verifier_output(packet_doc, decision="confirm", confidence="firm"):
    """検証の packet の出力（すべての対象を同じ判定に。関門 7 問は pass）"""
    verdicts = []
    for target in packet_doc.get("targets", []):
        evidence = []
        if isinstance(target.get("path"), str) and isinstance(target.get("quote"), str):
            evidence.append({"path": target["path"], "quote": target["quote"]})
        verdicts.append({
            "target_ref": target["target_ref"],
            "gates": dict(("q%d" % number, "pass") for number in range(1, 8)),
            "decision": decision,
            "confidence": confidence,
            "evidence": evidence,
            "note": "合成の検証（試験）",
        })
    return {"schema": "bb.verifier-output/1", "packet_id": packet_doc["packet_id"], "agent": "finding-verifier", "verdicts": verdicts}


def clean_agent(flow, packet, packet_doc):
    """エージェントの方針の既定: すべて clean（検証は confirm）"""
    return agent_response(clean_output(packet_doc))


# ---- 入力の要求への返事（宛先の入力・承諾の記録の雛形。B11 の step=env と B08 の consent template が求める形）----


def env_url_input(url, cidrs=None, production_hosts=None):
    """宛先の入力（inputs の env-url.txt に渡す文）。名前の検証環境を私設アドレスとして登録するときは cidrs（例 ["10.0.0.0/8"]）を渡す
    （名前で CIDR の無い環境は公開アドレスとみなされ、能動の確認に所有確認が要る。scope_guard.address_class_of）"""
    lines = ["検証環境の URL: " + url]
    if cidrs:
        lines.append("許可するアドレスの範囲: " + ", ".join(cidrs))
    if production_hosts:
        lines.append("本番のホスト: " + ", ".join(production_hosts))
    return "\n".join(lines) + "\n"


def env_consent_input(role="情報システム部長", basis="TICKET-42"):
    """検証環境の承諾の入力（inputs の consent-1.txt に渡す関数）"""

    def build(flow, envelope, path):
        from scope import consent as consent_mod

        lines = [
            consent_mod.ENV_TEMPLATE[0],
            "%s %s" % (consent_mod.ENV_TEMPLATE[1], role),
            "%s %s" % (consent_mod.ENV_TEMPLATE[2], basis),
        ]
        return "\n".join(lines) + "\n"

    return build


def customer_consent_input(name="株式会社サンプル", ref="SOW-2026-001", document=None):
    """顧客の承諾の入力（inputs の consent-1.txt に渡す関数。document は承諾書のファイルのパス。省けば空欄）"""

    def build(flow, envelope, path):
        from scope import consent as consent_mod

        lines = [
            consent_mod.CUSTOMER_TEMPLATE[0],
            "%s %s" % (consent_mod.CUSTOMER_TEMPLATE[1], name),
            "%s %s" % (consent_mod.CUSTOMER_TEMPLATE[2], ref),
            "%s %s" % (consent_mod.CUSTOMER_TEMPLATE[3], document or ""),
        ]
        return "\n".join(lines) + "\n"

    return build


# ---- 流れ ----


class Step(object):
    """流れの 1 段の記録（tool・rest・path・hook・exit・answer・envelope・stdout・stderr）"""

    def __init__(self, tool, rest=None, path=None):
        self.tool = tool
        self.rest = rest
        self.path = path
        self.hook = None
        # AskUserQuestion の後の PostToolUse（回答の記録のフック。LD-86 の (1)）の結果
        self.post_hook = None
        self.exit = None
        self.answer = None
        self.envelope = None
        self.stdout = ""
        self.stderr = ""

    @property
    def cmd(self):
        if self.rest is None:
            return None
        words = self.rest.split(" ")
        return words[0] if words[0] == "selftest" else " ".join(words[:2])

    def __repr__(self):
        return "Step(%s %s exit=%r)" % (self.tool, self.rest or self.path or "", self.exit)


def _words(rest):
    return rest.split(" ")


class Flow(object):
    """封筒の next に従って 1 つの実行（audit・retest・refresh）を回す。tree_testlib.Sandbox の一時のホームの中だけで動く。

    主な引数:
      mode: audit・retest・refresh。args: inbox の args.txt の中身（$ARGUMENTS の逐語）。target: 対象のフォルダ（args の既定に使う）
      hook: "bash"（Bash の呼び出しだけフックを起こす。既定）・"all"（Write・Agent も）・None（フックが動かない）。
        AskUserQuestion の PreToolUse と、答えた後の PostToolUse（回答の記録のフック。LD-86 の (1)・LD-95 の (2)）は、bash・all の
        どちらでも同じ tool_use_id で起こす
      answers: 問の ID → 符号（DEFAULT_ANSWERS を上書き）か、関数(flow, envelope) → 回答の文書（ASK_REJECTED・ASK_UNAVAILABLE も返せる）
      inputs: inbox の名前 → 入力の要求への返事（文字列・bytes・関数(flow, envelope, path)）
      agent: 関数(flow, packet, packet_doc) → エージェントの最終の応答の文（既定は clean_agent）
      resolver・transport・http_fetch: Deps の注入口（スタブへの付け替え・スナップショット）
      clock: RealClock（既定）か FastClock。attended: 対話（CLAUDE_CODE_SESSION_ATTENDED=1）か
      stop_at: REST の先頭の語の並び（例 ["probe run"]）か関数(rest) → 真。その Bash の段の前で止まる（run を呼ぶと続きから）
      hook_only: Bash の段のうちフックを起こす段（REST の先頭の語の並びか関数(rest) → 真）。None はすべて。
        例 ("canary fire", "probe run") は canary（B02）と witness（B26）に要る段だけ（所要時間を減らす。フックそのものの試験では使わない）
    """

    def __init__(self, mode="audit", args=None, target=None, sandbox=None, hook="bash", answers=None, inputs=None, agent=None,
                 resolver=None, transport=None, http_fetch=None, clock=None, attended=True, env_extra=None, cwd=None,
                 session_id=None, permission_mode="default", local_tz=timezone.utc, client_version=VERSION_OUTPUT,
                 stop_at=None, max_steps=400, auto_verify=True, plugin_root=PLUGIN_ROOT, hook_env=None, hook_only=None):
        if mode not in ("audit", "retest", "refresh"):
            raise ValueError("mode は audit・retest・refresh")
        if hook not in ("bash", "all", None):
            raise ValueError("hook は bash・all・None")
        self.sb = sandbox or tree_testlib.Sandbox()
        self.owns_sandbox = sandbox is None
        self.mode = mode
        self.target = target
        self.args = args
        self.hook_mode = hook
        self.hook_only = hook_only
        self.answers = answers
        self.inputs = dict(inputs or {})
        self.agent = agent or clean_agent
        self.clock = clock or RealClock()
        # 1 つの流れ = 1 つの Claude Code のセッション（LD-87: 診断区間を始めたセッションは診断の後も封印のモードになるので、
        # 同じ砂場で回す次の流れは新しい session_id で始める）。既定は流れごとに作る
        self.session_id = session_id if session_id is not None else "l2-sess-" + secrets.token_hex(4)
        self.permission_mode = permission_mode
        self.stop_at = stop_at
        self.max_steps = max_steps
        self.auto_verify = auto_verify
        self.cwd = cwd or self.sb.path("ws")
        if not os.path.isdir(self.cwd):
            os.makedirs(self.cwd)
        self.boundary = self.sb.root
        env = dict(self.sb.env)
        if attended:
            env.update({"CLAUDE_CODE_SESSION_ATTENDED": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"})
        env.update(env_extra or {})
        self.env = env
        self.deps = deps_mod.default_deps(
            now=self.clock.now,
            local_tz=local_tz,
            monotonic=self.clock.monotonic,
            sleep=self.clock.sleep,
            home_base=self.sb.base,
            env=dict(env),
            resolver=resolver,
            transport=transport,
            http_fetch=http_fetch,
            git=self.sb.runner(),
            client_version=(lambda: client_version) if not callable(client_version) else client_version,
        )
        self.hooks = HookRunner(self.sb.home, plugin_root=plugin_root, cwd=self.cwd, extra_env=hook_env) if hook else None
        self.run_id = None
        self.entry = None
        self.steps = []
        self.queue = []
        self.last = None
        self.last_rest = None
        self.pending_write = None
        self.paused = None
        self.aborted = None
        self.finished = False
        self.work_snapshot = None
        self.final_state = None
        self.stdout_lines = []
        self.stderr_lines = []
        self._ran = set()
        # AskUserQuestion の PreToolUse と PostToolUse に渡す tool_use_id の連番（LD-95 の (2)）
        self._ask_count = 0

    # ---- 片付け ----

    def close(self):
        if self.owns_sandbox:
            self.sb.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    # ---- 材料 ----

    def build_target(self, version="before", git=True, extra=None, name=None):
        """build_repos の 1 版を一時のフォルダに作り、対象にする（既定の args はその絶対パス）"""
        path = self.sb.path(name or ("%s-%s" % ("git" if git else "walk", version)))
        build_repos.build_version_at(path, version, git=self.sb.git if git else None, extra=extra)
        self.target = path
        return path

    def args_text(self):
        if self.args is not None:
            return self.args
        if self.target is None:
            return ""
        return '"%s"' % safe_io.to_slash(self.target) if self.mode == "audit" else ""

    def state(self):
        return window.load_state(self.deps, self.run_id)

    def last_state(self):
        """state.json（B31 で作業フォルダを消した後は、消す前に読んだ写し）。無ければ None"""
        try:
            return self.state()
        except Exception:
            return self.final_state

    def work_dir(self):
        return paths.work_dir(self.deps, self.run_id)

    def inbox(self, name=None):
        folder = paths.inbox_dir(self.deps, self.run_id)
        return folder if name is None else os.path.join(folder, name)

    def tmp(self, name=None):
        folder = paths.tmp_dir(self.deps, self.run_id)
        return folder if name is None else os.path.join(folder, name)

    def data_root(self):
        state = self.last_state()
        return state.get("data_root") if state else None

    def target_key(self):
        state = self.last_state()
        return state.get("target_key") if state else None

    def target_dir(self):
        """登録簿の対象フォルダ（データ面。B05 の後）"""
        from core import registry

        key = self.target_key()
        entry = registry.load(self.deps, key) if key else None
        return entry["target_dir"] if entry else None

    # ---- 呼び出しの記録 ----

    def envelopes(self, cmd=None):
        return [step.envelope for step in self.steps if step.envelope is not None and (cmd is None or step.envelope.get("cmd") == cmd)]

    def last_envelope(self, cmd):
        found = self.envelopes(cmd)
        return found[-1] if found else None

    def commands(self):
        """実行した Bash の REST の並び（フックに止められたものを除く）"""
        return [step.rest for step in self.steps if step.tool == "Bash" and step.exit is not None]

    def denied(self):
        return [step for step in self.steps if step.hook is not None and step.hook.denied]

    def tools(self):
        return [step.tool for step in self.steps]

    # ---- 1 段 ----

    @contextlib.contextmanager
    def _patched(self):
        """B04・B05 の作業ディレクトリと保存先の探索の境を一時のフォルダにする（本番は os.getcwd()・境なし）"""
        from preflight import preflight
        from scope import args as args_mod

        run_envelope = functools.partial(preflight.run_envelope, cwd=self.cwd, boundary=self.boundary)
        validate = functools.partial(args_mod.validate, cwd=self.cwd)
        with mock.patch.object(preflight, "run_envelope", run_envelope), mock.patch.object(args_mod, "validate", validate):
            yield

    def _call(self, argv, interp=None):
        """dispatch.main を呼び、(終了コード, 封筒, 標準出力, 標準エラー)。呼ぶ間だけ sys.argv を本番の cli.py の起動と同じ
        [cli.py, REST の語…] にする（refresh の next は sys.argv[0] から ENTRY を求める。refresh_scan.entry_from_argv0）"""
        out = scope_testlib.Capture()
        err = scope_testlib.Capture()
        with self._patched(), mock.patch.object(sys, "argv", [CLI] + list(argv)), contextlib.redirect_stdout(out.stream), \
                contextlib.redirect_stderr(err.stream):
            code = dispatch.main(list(argv), deps=self.deps, out=out.stream, interp=interp)
        text = out.text()
        errors = err.text()
        self.stdout_lines.extend(text.splitlines())
        self.stderr_lines.extend(errors.splitlines())
        lines = [line for line in text.splitlines() if line.strip()]
        if len(lines) != 1:
            raise FlowError("封筒が 1 行ではありません（%s）: %r" % (" ".join(argv[:2]), text[:400]))
        return code, json.loads(lines[0]), text, errors

    def _bash_only(self, rest):
        """bash の段だけの命令（B02・B32）を本物の bb.sh で起こす"""
        if BASH is None:
            raise FlowError("bash が見つかりません（B02・B32 は bb.sh を bash で起こします）")
        env = dict(self.hooks.env if self.hooks else envpolicy.child_env())
        env["HOME"] = safe_io.to_slash(self.sb.home)
        env["USERPROFILE"] = self.sb.home
        done = subprocess.run(
            [BASH, ENTRY] + _words(rest), cwd=self.cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", timeout=120,
        )
        text = done.stdout
        errors = done.stderr
        self.stdout_lines.extend(text.splitlines())
        self.stderr_lines.extend(errors.splitlines())
        lines = [line for line in text.splitlines() if line.strip()]
        if len(lines) != 1:
            raise FlowError("bb.sh の封筒が 1 行ではありません（%s）: %r %r" % (rest, text[:300], errors[:300]))
        return done.returncode, json.loads(lines[0]), text, errors

    def hook(self, tool, tool_input, step=None, tool_use_id=None):
        """道具の呼び出しの前のフック（フックが動かない設定では None）"""
        if self.hooks is None:
            return None
        if isinstance(self.clock, FastClock):
            self.clock.sync()
        result = self.hooks.run(self.session_id, tool, tool_input, permission_mode=self.permission_mode, tool_use_id=tool_use_id)
        if step is not None:
            step.hook = result
        return result

    def post_hook(self, questions, doc, step=None, tool_use_id=None):
        """AskUserQuestion の後の PostToolUse（LD-86 の (1)）。inbox に書く回答と同じ選択を Claude Code の形（問の文 → 文字列）で
        入力の answers と tool_response に入れて、フックの設定の PostToolUse の入口のスクリプトを起こす。フックが動かない設定では None。
        tool_use_id は、同じ呼び出しの PreToolUse に渡した値（記録のフックは、その tool_use_id の allow.ask が hook.jsonl に
        あるときだけ書く。LD-95 の (2)）。記録は本物の時刻で ask make の発行より後になるよう、FastClock は先に追いつかせる"""
        if self.hooks is None or not isinstance(doc, dict):
            return None
        if isinstance(self.clock, FastClock):
            self.clock.sync()
        answers = claude_answers(questions, doc)
        result = self.hooks.run(self.session_id, "AskUserQuestion", {"questions": questions, "answers": answers},
                                permission_mode=self.permission_mode, extra={"tool_response": {"questions": questions, "answers": answers}},
                                event="PostToolUse", tool_use_id=tool_use_id)
        if step is not None:
            step.post_hook = result
        return result

    def _hook_wanted(self, tool, rest=None):
        """その道具の呼び出しの前にフックを起こすか。Bash は hook_only（REST の先頭の語の並びか関数）があれば、当たる段だけ"""
        if self.hooks is None:
            return False
        if tool != "Bash":
            return self.hook_mode == "all"
        if self.hook_only is None or rest is None:
            return True
        if callable(self.hook_only):
            return bool(self.hook_only(rest))
        return any(rest.startswith(prefix) for prefix in self.hook_only)

    def bash(self, rest, timeout_ms=None):
        """Bash の段（フック → 実行）。Step を返す（フックに止められたら exit は None）"""
        step = Step("Bash", rest=rest)
        self.steps.append(step)
        command = 'bash "%s" %s' % (self.entry or ENTRY, rest)
        if self._hook_wanted("Bash", rest) and not rest.startswith("session start "):
            tool_input = {"command": command, "description": "anaguma（試験）", "timeout": int(timeout_ms or BASH_TIMEOUT_MS)}
            result = self.hook("Bash", tool_input, step)
            if result is not None and result.denied:
                return step
        words = _words(rest)
        cmd = " ".join(words[:2])
        if cmd in BASH_ONLY_WORDS:
            code, env, out, err = self._bash_only(rest)
        elif cmd == "session end":
            code, env, out, err = self._session_end(words)
        else:
            code, env, out, err = self._call(words)
        step.exit, step.envelope, step.stdout, step.stderr = code, env, out, err
        self.last = env
        self.last_rest = rest
        self._ran.add(cmd)
        return step

    def _session_end(self, words):
        """B31（python の段のあと、成功なら bash の段の片付け〔作業フォルダの削除〕を模す。失敗なら診断区間を終える）"""
        try:
            self.final_state = self.state()
        except Exception:
            self.final_state = None
        code, env, out, err = self._call(words)
        if code == 0:
            self.work_snapshot = Outputs()
            self.work_snapshot.add_tree(self.work_dir(), "work")
            shutil.rmtree(self.work_dir(), ignore_errors=True)
        else:
            self._bash_only("window close --run " + self.run_id)
        self.finished = True
        return code, env, out, err

    def write(self, path, content):
        """Write の段（inbox か workspace への書き込み。フックが all なら先にフック）。Step を返す（止められたら exit は None）"""
        step = Step("Write", path=path)
        self.steps.append(step)
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        if self._hook_wanted("Write"):
            result = self.hook("Write", {"file_path": path, "content": data.decode("utf-8", "replace")}, step)
            if result is not None and result.denied:
                return step
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            raise FlowError("書き込み先のフォルダがありません: %s" % path)
        with open(path, "wb") as handle:
            handle.write(data)
        step.exit = 0
        return step

    # ---- 開始 ----

    def start(self):
        """B01（bash の段の作業フォルダと venv の記録を一時のフォルダの中で模し、python の段を dispatch で回す）"""
        if self.run_id is not None:
            raise FlowError("開始済みです")
        now = self.deps.now()
        self.run_id = "r%s-%s" % (now.strftime("%Y%m%dT%H%M%SZ"), secrets.token_hex(4))
        venv = paths.venv_dir(self.deps, self.run_id)
        os.makedirs(venv)
        with open(os.path.join(venv, "pyvenv.cfg"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("home = %s\nversion = %s\n" % (safe_io.to_slash(sys.base_prefix), platform.python_version()))
        interp = dispatch.Interp(sys.executable, venv, sys.base_prefix, getattr(sys, "_base_executable", None), platform.python_version(), CLI)
        step = Step("Bash", rest="session start --mode %s" % self.mode)
        self.steps.append(step)
        code, env, out, err = self._call(["session", "start", "--mode", self.mode, "--run", self.run_id], interp=interp)
        step.exit, step.envelope, step.stdout, step.stderr = code, env, out, err
        self.last = env
        if code != 0:
            self.finished = True
            return env
        self.entry = env["data"]["entry"]
        self.queue = list(env["next"])
        return env

    # ---- next に従う ----

    def _fallback(self, env):
        table = AUDIT_AFTER if self.mode == "audit" else RETEST_AFTER
        cmd = env.get("cmd")
        if cmd in ("ask record", "ask make"):
            # 封筒の data に step が無いことがあるので、実行した REST の --step から取る（ask make は質問を出さずに next が空のとき）
            found = re.search(r"--step ([a-z]+)", self.last_rest or "")
            cmd = "%s:%s" % (cmd, found.group(1) if found else (env.get("data") or {}).get("step") or "")
        if cmd == "canary check":
            return ["__args__"]
        if self.mode == "refresh":
            return []
        found = table.get(cmd)
        if found is None:
            return []
        return [found]

    def _bash_item(self, rest):
        return {"tool": "Bash", "command": 'bash "%s" %s' % (self.entry, rest), "timeout_ms": None}

    def _finish_steps(self):
        """終える前の事後の確認（B06 の後なら B30）と B31"""
        steps = []
        if self.auto_verify and "tree snapshot" in self._ran and "tree verify" not in self._ran and self.mode in ("audit", "retest"):
            steps.append("tree verify --run " + self.run_id)
        steps.append("session end --run " + self.run_id)
        return [self._bash_item(rest) for rest in steps]

    def _rest_of(self, item):
        match = _COMMAND.fullmatch(item.get("command", ""))
        if match is None:
            raise FlowError("next の命令の形が違います: %r" % (item,))
        if self.entry is not None and match.group(1) != self.entry:
            raise FlowError("next の ENTRY が B01 の data.entry と違います: next %r・data.entry %r" % (match.group(1), self.entry))
        return match.group(2)

    def _stop_wanted(self, rest):
        if self.stop_at is None:
            return False
        if callable(self.stop_at):
            return bool(self.stop_at(rest))
        return any(rest.startswith(prefix) for prefix in self.stop_at)

    def _answer_doc(self, env):
        data = env["data"]
        if callable(self.answers):
            return self.answers(self, env)
        record = safe_io.read_json(self.tmp("ask-%s.json" % data["step"]), base=paths.home_base(self.deps), max_bytes=1024 * 1024)
        chosen = dict(DEFAULT_ANSWERS)
        chosen.update(self.answers or {})
        answers = []
        for index, question in enumerate(record["questions"]):
            qid = record["question_ids"][index]
            codes = record["option_codes"][index]
            want = chosen.get(qid)
            if callable(want):
                want = want(question, codes)
            if want is None:
                raise FlowError("回答の方針に問 %s がありません（answers で渡してください）" % qid)
            wanted = want if isinstance(want, (list, tuple)) else [want]
            if question.get("multiSelect"):
                picked = [code for code in wanted if code in codes]
            else:
                picked = [next((code for code in wanted if code in codes), None)]
                if picked[0] is None:
                    raise FlowError("問 %s の選択肢に %r がありません（あるのは %r）" % (qid, wanted, codes))
            labels = [question["options"][codes.index(code)]["label"] for code in picked]
            answers.append({"index": index, "selected": labels, "other": None})
        return {"schema": "bb.answer/1", "question_hash": record["question_hash"], "answers": answers}

    def _input_for(self, path, env):
        name = os.path.basename(path)
        found = self.inputs.get(name)
        if found is None and name == "target.txt" and self.target is not None:
            # 対象の絶対パスの入力の要求（B04 の need_target）。既定は対象の絶対パス
            found = safe_io.to_slash(self.target) + "\n"
        if found is None:
            raise FlowError("入力の要求に返事がありません（inputs に %s を渡してください）: %s" % (name, (env.get("display") or [""])[0]))
        return found(self, env, path) if callable(found) else found

    def _do(self, item, env):
        """next の 1 項目を実行して Step を返す（フックに止められた段は exit が None で hook.denied が真）"""
        tool = item.get("tool")
        if tool == "AskUserQuestion":
            step = Step("AskUserQuestion")
            self.steps.append(step)
            questions = env["data"]["ask"]["questions"]
            # LD-95 の (2): 記録のフックは、同じ tool_use_id の PreToolUse の allow.ask が hook.jsonl にあるときだけ書くので、
            # フックが動く設定では hook の値（bash・all）によらず、Claude Code と同じく PreToolUse → PostToolUse を同じ tool_use_id で起こす
            tool_use_id = None
            if self.hooks is not None:
                self._ask_count += 1
                tool_use_id = "toolu_l2_ask_%04d" % self._ask_count
                result = self.hook("AskUserQuestion", {"questions": questions}, step, tool_use_id=tool_use_id)
                if result is not None and result.denied:
                    return step
            doc = self._answer_doc(env)
            if isinstance(doc, str) and doc in (ASK_REJECTED, ASK_UNAVAILABLE):
                step.answer = doc
                step.exit = 0
                return step
            # LD-86 の (1): 利用者が答えた後の PostToolUse（本物の記録のフック）。1 回の AskUserQuestion につき 1 回だけ起こす
            self.post_hook(questions, doc, step, tool_use_id=tool_use_id)
            self.pending_write = json.dumps(doc, ensure_ascii=False)
            step.exit = 0
            return step
        if tool == "Agent":
            packet = env["data"]["packet"]
            step = Step("Agent", path=packet.get("path"))
            self.steps.append(step)
            if self._hook_wanted("Agent"):
                # LD-131 の (2): スキルは Agent の 4 つの欄のうち packet に値のある欄だけを渡す（run_in_background は packet にあるときだけ。-p の入口の値の
                # sdk-cli のときだけ入る。この試験の入口の値は cli なので、欄の無い形が診断区間の中のフックを通る）
                tool_input = {"subagent_type": packet["subagent_type"], "description": packet["description"], "prompt": packet["prompt"]}
                if "run_in_background" in packet:
                    tool_input["run_in_background"] = packet["run_in_background"]
                result = self.hook("Agent", tool_input, step)
                if result is not None and result.denied:
                    return step
            packet_doc = safe_io.read_json(packet["path"], base=paths.home_base(self.deps), max_bytes=64 * 1024 * 1024)
            self.pending_write = self.agent(self, packet, packet_doc)
            step.exit = 0
            return step
        if tool == "Write":
            content = self.pending_write if self.pending_write is not None else self._input_for(item["path"], env)
            self.pending_write = None
            return self.write(item["path"], content)
        if tool == "Bash":
            rest = self._rest_of(item)
            return self.bash(rest, item.get("timeout_ms"))
        raise FlowError("next の道具が想定外です: %r" % (item,))

    def _abort(self, step):
        """手順の中の呼び出し（next の命令・inbox への Write・Agent）がフックに止められた: 理由を残し、（B30 →）B31 で終える。
        B31 も止められたら、bash の段だけで診断区間を終える（B32）。envelope.md の 2 章"""
        self.aborted = step
        self.pending_write = None
        if step.tool == "Bash" and step.cmd == "session end":
            self._bash_only("window close --run " + self.run_id)
            self.finished = True
            return
        if step.tool == "Bash" and step.cmd == "tree verify":
            self._ran.add("tree verify")
            self.queue = [self._bash_item("session end --run " + self.run_id)]
            return
        self.queue = self._finish_steps()

    def run(self):
        """終わる（B31）か stop_at で止まるまで進める。self を返す"""
        if self.run_id is None:
            self.start()
            if self.finished:
                return self
        count = 0
        while not self.finished:
            count += 1
            if count > self.max_steps:
                raise FlowError("段の数が上限（%d）を超えました。最後の封筒: %r" % (self.max_steps, (self.last or {}).get("cmd")))
            if self.paused is not None:
                item, self.paused = self.paused, None
            else:
                if not self.queue:
                    following = self._fallback(self.last or {})
                    if following == ["__args__"]:
                        step = self.write(self.inbox("args.txt"), self.args_text())
                        if step.exit is None:
                            self._abort(step)
                            continue
                        self.queue = [self._bash_item("args validate --run %s --inbox args.txt" % self.run_id)]
                    elif following:
                        self.queue = [self._bash_item("%s --run %s" % (following[0], self.run_id))]
                    else:
                        self.queue = self._finish_steps()
                    continue
                item = self.queue.pop(0)
                if item.get("tool") == "Bash":
                    rest = self._rest_of(item)
                    if rest.startswith("session end") and self.auto_verify and "tree snapshot" in self._ran and "tree verify" not in self._ran and self.mode in ("audit", "retest"):
                        # 終える前の事後の確認（B30 を先に。envelope.md の 2 章）
                        self.queue.insert(0, item)
                        item = self._bash_item("tree verify --run " + self.run_id)
                        rest = self._rest_of(item)
                    if self._stop_wanted(rest):
                        self.paused = item
                        return self
            env_before = self.last or {}
            step = self._do(item, env_before)
            if step.exit is None:
                if step.hook is not None and step.hook.denied and step.cmd != "canary fire":
                    self._abort(step)
                continue
            if step.tool == "AskUserQuestion" and step.answer is not None:
                # 利用者が質問を拒んだ（中止: 回答を書かずに終える）・質問を使えない（回答を書かずに mode downgrade）
                if step.answer == ASK_REJECTED:
                    self.queue = self._finish_steps()
                else:
                    self.queue = [self._bash_item("mode downgrade --run " + self.run_id)]
                continue
            if step.tool != "Bash":
                continue
            code = step.exit
            new_env = step.envelope
            if step.cmd == "canary fire":
                continue
            if code != 0:
                self.queue = [] if code not in (10, 12) else list(new_env.get("next") or [])
                if not self.queue:
                    self.queue = self._finish_steps()
                continue
            # 実行した命令の封筒に next があれば、それを先に済ませてから元の残りに戻る（audit-scope の envelope.md・
            # env-registration.md の 7 章・audit-retest の procedures.md。例: consent template → 入力要求 → consent check → scope token）
            self.queue = list(new_env.get("next") or []) + self.queue
        return self

    def run_until(self, *prefixes):
        """REST がその語で始まる Bash の段の前まで進める（stop_at を一時的に足す）"""
        saved = self.stop_at
        self.stop_at = list(prefixes)
        try:
            return self.run()
        finally:
            self.stop_at = saved

    # ---- 観測 ----

    def collect(self, extra=None):
        """全出力（データ面・成果物・作業フォルダ・制御面・標準出力・標準エラー・フックの出力）。extra はラベル → bytes か文字列"""
        outputs = Outputs()
        outputs.add("stdout", "\n".join(self.stdout_lines))
        outputs.add("stderr", "\n".join(self.stderr_lines))
        if self.hooks is not None:
            for index, (tool, result) in enumerate(self.hooks.results):
                outputs.add("hook-stdout:%d:%s" % (index, tool), result.stdout)
                outputs.add("hook-stderr:%d:%s" % (index, tool), result.stderr)
        outputs.add_tree(self.sb.base, "home_base")
        root = self.data_root()
        if root and not safe_io.is_within(safe_io.realpath(root), safe_io.realpath(self.sb.base)):
            outputs.add_tree(root, "data_root")
        place = self.output_dir()
        if place:
            outputs.add_tree(place, "output")
        if self.work_snapshot is not None:
            outputs.items.extend(self.work_snapshot.items)
        for label, data in (extra or {}).items():
            outputs.add(label, data)
        return outputs

    def output_dir(self):
        """この対象の成果物（報告書と承諾）の置き場所（core/outputs.py の記録から。まだ書いていなければ None）"""
        key = self.target_key()
        record = core_outputs.load_record(self.deps, key) if key else None
        folder = os.path.join(record["base"], record["name"]) if record else None
        return folder if folder and os.path.isdir(folder) else None

    def ledger_rows(self):
        """指摘台帳（ledger.jsonl）の行の並び（連鎖は確かめない。無ければ空）"""
        target_dir = self.target_dir()
        path = os.path.join(target_dir, "ledger.jsonl") if target_dir else None
        if not path or not os.path.isfile(path):
            return []
        with open(path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def findings(self):
        """指摘の最新の版（finding_id → 指摘）。台帳の行を順にたたむ"""
        found = {}
        for row in self.ledger_rows():
            finding = row.get("finding") if isinstance(row, dict) else None
            if isinstance(finding, dict) and isinstance(finding.get("finding_id"), str):
                found[finding["finding_id"]] = finding
        return found

    def runlog_rows(self, run_id=None):
        """この実行の実行記録（runs/<run_id>/runlog.jsonl）の行の並び（連鎖は確かめない。無ければ空）"""
        target_dir = self.target_dir()
        path = os.path.join(target_dir, "runs", run_id or self.run_id, "runlog.jsonl") if target_dir else None
        if not path or not os.path.isfile(path):
            return []
        with open(path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def report_files(self):
        """この対象の報告書のファイル（成果物の置き場所の yyyyMMdd_reports/ の下。前の実行の物を含む）の絶対パスの並び"""
        place = self.output_dir()
        found = []
        for name in sorted(os.listdir(place)) if place else []:
            if core_outputs.is_reports_dir_name(name):
                folder = os.path.join(place, name)
                found.extend(safe_io.to_slash(os.path.join(folder, item)) for item in sorted(os.listdir(folder)))
        return found

    def own_report(self, run_id=None):
        """この実行の報告書のファイル（core/outputs の記録 runs/<R>/report.json から）。{summary・detail など: 絶対パス}。無ければ空"""
        target_dir = self.target_dir()
        record = core_outputs.load_report(target_dir, run_id or self.run_id) if target_dir else None
        return dict((key, record["dir"] + "/" + name) for key, name in record["files"].items()) if record else {}

    def own_texts(self, run_id=None):
        """この実行の報告書の本文（{summary・detail など: 文}）"""
        found = {}
        for key, path in self.own_report(run_id).items():
            with open(path, "r", encoding="utf-8") as handle:
                found[key] = handle.read()
        return found


def snapshot_version():
    """スナップショットの版の文（selftest の結果に添える）。読めなければ None"""
    found = snapshot_fetch.snapshot_version()
    return found["text"] if found else None
