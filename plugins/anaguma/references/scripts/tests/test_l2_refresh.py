# L2: 点検の流れ（AC-27・AC-28・INV-24。08-impl-contracts の 7.4、09-phase3-plan の 1 章）
# - maintain-references の C1〜C5（session start --mode refresh → refresh scan → refresh fetch → refresh report → session end）を
#   流れ（l2lib.Flow）で通す。取得は合成のスナップショット（stubs/snapshot_fetch.py。外部に通信しない）
# - AC-28: 質問 0・Agent 0・Write 0、書き込みはホーム側の作業フォルダの中だけ（資産・リポジトリ・データ面に書かない。
#   Python の監査フックで open・rename・remove などを記録して確かめる）、報告は 40 行以内で先頭 1 行が状態と件数、
#   送信は GET だけ・許可リストの URL と robots.txt だけ、同じ入力の 2 回で同じ報告（冪等）
# - AC-27: 時計を進めた通しで、期限切れの項目が走査の一覧と点検の報告に出て止まらない。audit の報告書（要約と詳細）には
#   確認の目安を過ぎた資料の件数・内訳・添え書きを出さず、詳細の付録に「参照資料の確認日: 最も古い確認日 X」を出す
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import contextlib
import os
import re
import time
import unittest
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import l2lib  # noqa: E402
from core import paths, safe_io  # noqa: E402
from refresh import refresh_scan  # noqa: E402
from report import sections  # noqa: E402
from stubs import snapshot_fetch  # noqa: E402

START = datetime(2026, 11, 23, 3, 0, 0, tzinfo=timezone.utc)
STEPS = ["session start", "refresh scan", "refresh fetch", "refresh report", "session end"]
FIRST_LINE = re.compile(r"鮮度点検 [0-9]{4}-[0-9]{2}-[0-9]{2}: (完了|一部失敗|失敗) / 要更新 [0-9]+・要確認 [0-9]+・異常なし [0-9]+・点検不能 [0-9]+")
ROBOTS = re.compile(r"https://[a-z0-9.-]+/robots[.]txt")


class FixedClock(l2lib.RealClock):
    """日付を固定した時計（待ちは飛ばして進める）。点検と、フックを使わない audit だけで使う"""

    def __init__(self, start):
        self.start = start
        self.offset = 0.0
        self._mono0 = time.monotonic()

    def now(self):
        return self.start + timedelta(seconds=time.monotonic() - self._mono0 + self.offset)

    def monotonic(self):
        return time.monotonic() + self.offset

    def sleep(self, seconds):
        self.offset += max(0.0, seconds)


def run_flow(flow):
    """流れを最後まで回す（点検の next の ENTRY は、l2lib.Flow が呼ぶ間だけ sys.argv を cli.py の起動にして求まる）"""
    flow.run()
    return flow


# ---- 書き込みの記録（Python の監査フック。外すことはできないので 1 回だけ入れ、記録中だけ貯める）----

_WATCH = {"on": False, "events": []}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
_PATH_EVENTS = ("os.remove", "os.rmdir", "os.mkdir", "os.truncate", "os.chmod", "os.utime", "shutil.rmtree")
_PAIR_EVENTS = ("os.rename", "os.link", "os.symlink", "shutil.move", "shutil.copyfile")


# 最後の引数が dir_fd の事象（POSIX の shutil.rmtree は記述子のフォルダからの相対の名前で消す）。os.truncate は最後が長さなので入れない
_DIR_FD_LAST = ("os.remove", "os.rmdir", "os.mkdir", "os.chmod", "os.utime", "shutil.rmtree")


def _as_path(value):
    if isinstance(value, (str, bytes)):
        return os.fsdecode(value)
    return None


def _with_dir_fd(path, dir_fd):
    """dir_fd からの相対の名前を、記述子のフォルダ（Linux の /proc/self/fd）で絶対パスにする。解けなければそのまま返す"""
    if path is None or os.path.isabs(path) or not isinstance(dir_fd, int) or isinstance(dir_fd, bool) or dir_fd < 0:
        return path
    try:
        return os.path.join(os.readlink("/proc/self/fd/%d" % dir_fd), path)
    except OSError:
        return path


def _audit(event, args):
    if not _WATCH["on"]:
        return
    try:
        if event == "open":
            path, mode, flags = (list(args) + [None, None, None])[:3]
            writing = (isinstance(mode, str) and any(ch in mode for ch in "wax+")) or (isinstance(flags, int) and flags & _WRITE_FLAGS)
            if writing and _as_path(path):
                _WATCH["events"].append((event, _as_path(path)))
        elif event in _PATH_EVENTS and args and _as_path(args[0]):
            dir_fd = args[-1] if event in _DIR_FD_LAST and len(args) > 1 else None
            _WATCH["events"].append((event, _with_dir_fd(_as_path(args[0]), dir_fd)))
        elif event in _PAIR_EVENTS:
            fds = list(args[2:4]) + [None, None] if event in ("os.rename", "os.link") else [None, None]
            for value, dir_fd in zip(args[:2], fds):
                if _as_path(value):
                    _WATCH["events"].append((event, _with_dir_fd(_as_path(value), dir_fd)))
    except Exception:  # 監査フックから例外を出さない
        pass


_INSTALLED = []


@contextlib.contextmanager
def watch_writes():
    if not _INSTALLED:
        sys.addaudithook(_audit)
        _INSTALLED.append(True)
    _WATCH["events"] = []
    _WATCH["on"] = True
    try:
        yield _WATCH["events"]
    finally:
        _WATCH["on"] = False


def within(path, root):
    return safe_io.is_within(os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root)))


def stable_report(envelope):
    """冪等の比べ方: 表示の全行と、実行ごとに変わらない data の欄"""
    data = dict(envelope["data"])
    return {"display": list(envelope["display"]), "status": data.get("status"), "counts": data.get("counts"), "items": data.get("items"),
            "last_success": data.get("last_success"), "blind_spots": data.get("blind_spots")}


class RefreshChecks(object):
    def assert_routine(self, flow, fetch):
        self.assertTrue(flow.finished)
        self.assertEqual([step.cmd for step in flow.steps], STEPS)
        self.assertEqual(flow.tools(), ["Bash"] * len(STEPS), "質問・Agent・Write はありません")
        for step in flow.steps:
            self.assertEqual(step.exit, 0, "%s: %r" % (step.cmd, (step.envelope or {}).get("display")))
        report = flow.last_envelope("refresh report")
        lines = report["display"]
        self.assertLessEqual(len(lines), 40)
        self.assertEqual(report["data"]["lines"], len(lines))
        self.assertRegex(lines[0], FIRST_LINE)
        allowed = set(target["url"] for target in refresh_scan.fetch_targets(*self._docs())["targets"])
        self.assertGreater(len(fetch.calls), 0)
        for call in fetch.calls:
            self.assertEqual(call["method"], "GET")
            self.assertIsNone(call["body"])
            self.assertTrue(call["url"] in allowed or ROBOTS.fullmatch(call["url"]), call["url"])
        return report

    def _docs(self):
        docs, _errors = refresh_scan.load_documents()
        return docs["sources"], docs["compromised"]


class RefreshFlow(RefreshChecks, unittest.TestCase):
    def test_ac28_refresh_through(self):
        reports = []
        for index in range(2):
            fetch = snapshot_fetch.SnapshotFetch("refresh")
            flow = l2lib.Flow(mode="refresh", hook=None, http_fetch=fetch, clock=FixedClock(START), attended=False)
            try:
                with watch_writes() as events:
                    run_flow(flow)
                report = self.assert_routine(flow, fetch)
                work = paths.work_dir(flow.deps, flow.run_id)
                # 作業フォルダの中と、作業フォルダの親のフォルダの作成（ホーム側の基点の階層）だけを許す
                outside = sorted(set(path for event, path in events if not within(path, work) and not (event == "os.mkdir" and within(work, path))))
                self.assertEqual(outside, [], "%d 回目: 作業フォルダの外に書きました" % (index + 1))
                self.assertFalse(any(within(path, l2lib.PLUGIN_ROOT) for _event, path in events), "プラグインの資料に書きました")
                for name in ("targets", "customers", "registry", "cache", "control"):
                    self.assertFalse(os.path.exists(os.path.join(flow.sb.base, name)), "データ面・制御面を作りました: " + name)
                self.assertFalse(os.path.exists(work), "作業フォルダが片付いていません")
                reports.append(stable_report(report))
            finally:
                flow.close()
        self.assertEqual(reports[0], reports[1], "同じ入力の 2 回で報告が違います（冪等でない）")


class RefreshExpiry(RefreshChecks, unittest.TestCase):
    def test_ac27_expired_listed(self):
        later = START + timedelta(days=401)
        fetch = snapshot_fetch.SnapshotFetch("refresh")
        flow = l2lib.Flow(mode="refresh", hook=None, http_fetch=fetch, clock=FixedClock(later), attended=False)
        try:
            run_flow(flow)
            report = self.assert_routine(flow, fetch)
            scan = flow.last_envelope("refresh scan")
            expired = scan["data"]["summary"]["expired"]
            self.assertGreater(expired, 0, scan["display"])
            self.assertIn("期限切れ %d 件" % expired, scan["display"][0])
            self.assertGreater(report["data"]["counts"]["update"], 0, report["display"][:3])
            self.assertTrue(any(refresh_scan.PROC_EXPIRED in line for line in report["display"]), report["display"])
        finally:
            flow.close()
        # audit の報告書（要約と詳細）には、確認の目安を過ぎた資料の件数・内訳・添え書きを出さない（点検の報告にだけ出る）。
        # 診断は止まらず、詳細の付録に最も古い確認日の 1 行が出る。欄の不正と読めない資産が無いので、留意事項に参照資料の行は無い。
        # 点検は必要なときに行うので、点検の記録（前回の成功日）と点検の状態の警告も出さない
        oldest = scan["data"]["summary"]["oldest_reviewed"]
        self.assertEqual((scan["data"]["summary"]["invalid"], scan["data"]["summary"]["asset_errors"]), (0, []))
        audit = l2lib.Flow(mode="audit", hook=None, clock=FixedClock(later))
        try:
            audit.build_target("before")
            audit.run()
            self.assertEqual(audit.last_envelope("session end")["exit"], 0)
            files = audit.report_files()
            summary = [path for path in files if path.endswith("summary.md")]
            detail = [path for path in files if path.endswith("detail.md")]
            self.assertEqual((len(summary), len(detail)), (1, 1))
            texts = {}
            for path in files:
                with open(path, "r", encoding="utf-8") as handle:
                    texts[path] = handle.read()
            for path, text in texts.items():
                for word in ("目安を過ぎ", "確認の目安", "参照資料の鮮度", "（内訳: ", "前回の成功日", "点検の状態", "期限切れ %d 件" % expired,
                             "次回予定日", sections.REFERENCE_NOTE):
                    self.assertNotIn(word, text, path)
            self.assertNotIn("最も古い確認日", texts[summary[0]])
            dated = [line for line in texts[detail[0]].split("\n") if "最も古い確認日" in line]
            self.assertEqual(dated, ["- 参照資料の確認日: 最も古い確認日 %s" % oldest], "詳細の付録に参照資料の確認日の行がありません")
        finally:
            audit.close()


if __name__ == "__main__":
    unittest.main()
