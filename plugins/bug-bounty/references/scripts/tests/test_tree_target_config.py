# tree/tree_guard の、開始前の記録（B06）の対象の設定の数えの試験（LD-126 の (3)・N6。12-desktop-cowork-design の 3.4.7 の 3）
# - 対象の中の CLAUDE.md・CLAUDE.local.md・.claude・.mcp.json・.claude-plugin を、どの深さでも、名前を大文字小文字によらずに数える
# - リンクをたどらない（リンクの項目はその名前の 1 件）。git 方式で畳んだ入れ子のリポジトリの .git の中は数えない（走査が降りない）
# - 今の記録（entries・git_entries・digest・止め・上限・リンクの判定）を変えない（数えを外した記録と比べる）
# - 記録の target_config の形（相対パスは記録の detail の paths と同じく表示の置き換えを通す）と、読む側の recorded_target_config
#   （形が合わなければ止める側に倒す）
# 使い捨てのリポジトリとフォルダは試験の一時フォルダに作る（tree_testlib.Sandbox）。見えない文字は chr で作る（ソースに置かない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import itertools
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import paths, registry, safe_io, window  # noqa: E402
from tree import tree_guard  # noqa: E402

KIND_NAMES = tree_guard.TARGET_CONFIG_NAMES
REPL = tree_guard.REPLACEMENT
# 書式の文字（Unicode の Cf）と、大文字小文字の表で ASCII にそろう文字・名前を変える文字
ZWSP = chr(0x200B)
ZWNJ = chr(0x200C)
ZWJ = chr(0x200D)
RLO = chr(0x202E)
BOM = chr(0xFEFF)
LONG_S = chr(0x017F)
DOTLESS_I = chr(0x0131)
ACUTE = chr(0x0301)
FULLWIDTH_C = chr(0xFF23)
LONE_SURROGATE = chr(0xDC80)
# 記録の比べに使う欄（taken_at・target_config のほか。数えを外しても変わらないこと）
SAME_FIELDS = ("schema", "run_id", "phase", "target_realpath", "method", "status", "reasons", "detail", "limits", "git", "entries",
               "git_entries", "counts", "digest", "link_network")


def touch(root, rel, data="x\n"):
    tl.write(os.path.join(root, *rel.split("/")), data)


def make_dir_link(source, link):
    """フォルダへのリンク（POSIX はシンボリックリンク、Windows は作れなければ junction）。作れなければ False"""
    try:
        os.symlink(source, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(source, link)
            return True
        except (OSError, ImportError, AttributeError):
            return False
    return False


def kinds_of(rels):
    kinds = dict((name, 0) for name in KIND_NAMES)
    for rel in rels:
        kinds[tree_guard._config_kind(rel.rsplit("/", 1)[-1])] += 1
    return kinds


def summary_of(rels, complete=True):
    """期待の target_config（生の綴りの昇順の先頭を、表示の置き換えに通す）"""
    rels = sorted(rels)
    return {"complete": complete, "count": len(rels), "kinds": kinds_of(rels),
            "paths": [tree_guard._shown(rel) for rel in rels[:tree_guard.TARGET_CONFIG_IN_DATA]]}


# 作業ツリーの中（追跡・未追跡・無視・入れ子のリポジトリの作業ツリー）の設定の物。綴りの違う名前を含む
TRACKED = {
    "README.md": "readme\n",
    "CLAUDE.md": "tracked memory\n",
    "pkg/.claude/settings.json": "{}\n",
    "pkg/sub/claude.md": "lower case\n",
    "docs/CLAUDE.md.bak": "not a config name\n",
    "docs/notes.md": "notes\n",
    ".gitignore": "node_modules/\n",
}
UNTRACKED = ("CLAUDE.local.md", ".mcp.json", "tools/.Claude-Plugin/plugin.json", "tools/agents.md")
IGNORED = ("node_modules/dep/CLAUDE.md", "node_modules/dep/.claude-plugin/plugin.json", "node_modules/dep/index.js")
WORKTREE_FOUND = ("CLAUDE.md", "pkg/.claude", "pkg/sub/claude.md", "CLAUDE.local.md", ".mcp.json", "tools/.Claude-Plugin",
                  "node_modules/dep/CLAUDE.md", "node_modules/dep/.claude-plugin", "vendor/lib/CLAUDE.md")


def build_git_layout(sb, name="git-config"):
    """git 方式の対象。最上位の .git の中に CLAUDE.md、入れ子のリポジトリ vendor/lib の作業ツリーと .git の中に設定の物を置く"""
    target = sb.init_repo(sb.path(name), TRACKED)
    for rel in UNTRACKED + IGNORED:
        touch(target, rel)
    touch(target, ".git/CLAUDE.md")
    # 入れ子のリポジトリは外のコミットの後に作る（外の索引に gitlink として入れない）
    nested = sb.init_repo(os.path.join(target, "vendor", "lib"), {"CLAUDE.md": "nested\n", "lib.py": "x = 1\n"})
    touch(nested, ".git/.claude/skills/x/SKILL.md")
    return target


def build_walk_layout(sb, name="walk-config"):
    """walk 方式の対象（最上位に .git が無い）。入れ子の .git のフォルダの中の設定の物も歩いて数える"""
    target = sb.path(name)
    for rel in tuple(TRACKED) + UNTRACKED + IGNORED + ("vendor/lib/CLAUDE.md", "vendor/lib/lib.py", "vendor/lib/.git/HEAD",
                                                       "vendor/lib/.git/.claude/skills/x/SKILL.md"):
        touch(target, rel)
    return target


def without_counting(func, *args, **kwargs):
    """数えを外して（名前がどれにも当たらないとして）記録を作る"""
    with mock.patch.object(tree_guard, "_config_kind", lambda name: None):
        return func(*args, **kwargs)


class NameMatch(unittest.TestCase):
    """N6: 名前は、書式の文字（Cf）を除き、末尾の空白とピリオドを除き、大文字小文字によらずに比べる（数える側に倒す）"""

    def test_canonical_and_case_variants(self):
        for name in KIND_NAMES:
            with self.subTest(name=name):
                self.assertEqual(tree_guard._config_kind(name), name)
                self.assertEqual(tree_guard._config_kind(name.upper()), name)
                self.assertEqual(tree_guard._config_kind(name.lower()), name)
                self.assertEqual(tree_guard._config_kind(name.swapcase()), name)
        for name, kind in (("claude.md", "CLAUDE.md"), ("Claude.Md", "CLAUDE.md"), ("claude.LOCAL.md", "CLAUDE.local.md"),
                           (".Claude", ".claude"), (".MCP.JSON", ".mcp.json"), (".Claude-Plugin", ".claude-plugin")):
            with self.subTest(name=name):
                self.assertEqual(tree_guard._config_kind(name), kind)

    def test_loose_forms_are_counted(self):
        rows = (
            ("CLAUDE.md.", "CLAUDE.md"),  # Windows の名前の正規化（末尾のピリオド）
            ("CLAUDE.md  ", "CLAUDE.md"),  # 末尾の空白
            (".claude. .", ".claude"),
            ("CLAUDE" + ZWNJ + ".md", "CLAUDE.md"),  # HFS+ が比べで無視する書式の文字
            (BOM + ".mcp.json", ".mcp.json"),
            (".clau" + RLO + "de", ".claude"),
            (".mcp.j" + LONG_S + "on", ".mcp.json"),  # U+017F は casefold も大文字も s・S
            (".claude-plug" + DOTLESS_I + "n", ".claude-plugin"),  # U+0131 は大文字が I（大文字の表で比べるファイルシステムの備え）
            ("CLAUDE.LOCAL.MD" + ZWSP, "CLAUDE.local.md"),
        )
        for name, kind in rows:
            with self.subTest(name=ascii(name)):
                self.assertEqual(tree_guard._config_kind(name), kind)

    def test_other_names_are_not_counted(self):
        rows = ("", ".", "CLAUDE", "CLAUDE.mdx", "xCLAUDE.md", " CLAUDE.md", "CLAUDE.md.bak", "CLAUDE_md", ".claude.json",
                ".claudeignore", ".claude-plugins", "claude", "mcp.json", ".mcp.json5", "AGENTS.md", "CLAUDE.local",
                FULLWIDTH_C + "LAUDE.md",  # 全角の C（ファイルシステムは同じ名前とみなさない）
                ".claude" + ACUTE,  # 結合の文字は名前を変える
                LONE_SURROGATE + "CLAUDE.md", "CLAUDE.md" + LONE_SURROGATE)
        for name in rows:
            with self.subTest(name=ascii(name)):
                self.assertIsNone(tree_guard._config_kind(name))
        self.assertIsNone(tree_guard._config_kind(None))
        self.assertIsNone(tree_guard._config_kind(b"CLAUDE.md"))

    def test_ascii_fast_path_matches_the_full_rule(self):
        # ASCII の名前の速い道と、書式の文字を除く道の結果が同じ（数える名前を取りこぼさない）
        for name in KIND_NAMES:
            for flips in itertools.islice(itertools.product((False, True), repeat=len(name)), 0, 64):
                variant = "".join(ch.upper() if flip else ch.lower() for ch, flip in zip(name, flips))
                for tail in ("", ".", " ", ". "):
                    with self.subTest(name=variant + tail):
                        self.assertEqual(tree_guard._config_kind(variant + tail), name)
                        # 書式の文字を 1 つ足すと遅い道を通る。結果は同じ
                        self.assertEqual(tree_guard._config_kind(ZWJ + variant + tail), name)

    def test_summary_shape(self):
        # 相対パスは生の綴りの昇順の先頭を表示の置き換えに通す（隠し文字・制御文字は U+FFFD）。数と種類ごとの数は全部
        hits = {"b/CLAUDE" + ZWNJ + ".md": "CLAUDE.md", "a" + RLO + "z/.claude": ".claude", "c/.mcp.json": ".mcp.json"}
        summary = tree_guard._config_summary(hits, True)
        self.assertEqual(summary["paths"], ["a" + REPL + "z/.claude", "b/CLAUDE" + REPL + ".md", "c/.mcp.json"])
        self.assertEqual((summary["complete"], summary["count"]), (True, 3))
        self.assertEqual(summary["kinds"], {"CLAUDE.md": 1, "CLAUDE.local.md": 0, ".claude": 1, ".mcp.json": 1, ".claude-plugin": 0})
        self.assertTrue(tree_guard._valid_config(summary, True))
        self.assertFalse(tree_guard._valid_config(summary, False))
        many = dict(("d%03d/CLAUDE.md" % i, "CLAUDE.md") for i in range(tree_guard.TARGET_CONFIG_IN_DATA + 3))
        summary = tree_guard._config_summary(many, False)
        self.assertEqual((summary["count"], len(summary["paths"])), (tree_guard.TARGET_CONFIG_IN_DATA + 3, tree_guard.TARGET_CONFIG_IN_DATA))
        self.assertEqual(summary["paths"], sorted(many)[:tree_guard.TARGET_CONFIG_IN_DATA])
        self.assertTrue(tree_guard._valid_config(summary, False))


class GitMethod(unittest.TestCase):
    """git 方式: 作業ツリーの走査（無視されるフォルダ・入れ子のリポジトリの作業ツリーを含む）と最上位の .git の中を数える"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.deps = self.sb.deps()

    def tearDown(self):
        self.sb.close()

    def test_counts_every_depth_and_spelling(self):
        target = build_git_layout(self.sb)
        record = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual((record["status"], record["method"]), (tree_guard.STATUS_OK, tree_guard.METHOD_GIT), record["reasons"])
        expected = WORKTREE_FOUND + (".git/CLAUDE.md",)
        self.assertEqual(record["target_config"], summary_of(expected))
        self.assertEqual(record["target_config"]["kinds"],
                         {"CLAUDE.md": 5, "CLAUDE.local.md": 1, ".claude": 1, ".mcp.json": 1, ".claude-plugin": 2})
        # 畳んだ入れ子のリポジトリの .git の中は数えない（走査が降りない。README の限界）。名前の違う物は数えない
        for rel in ("vendor/lib/.git/.claude", "docs/CLAUDE.md.bak", "tools/agents.md", "pkg/.claude/settings.json"):
            self.assertNotIn(rel, record["target_config"]["paths"])
        # 記録の形は今のまま（無視されたファイルは記録しない・入れ子のリポジトリは 1 件）
        self.assertNotIn("node_modules/dep/CLAUDE.md", record["entries"])
        self.assertIn("vendor/lib", record["entries"])
        self.assertIn(".git/CLAUDE.md", record["git_entries"])

    def test_overlay_does_not_change_the_record(self):
        target = build_git_layout(self.sb)
        counted = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        plain = without_counting(tree_guard.take_snapshot, target, deps=self.deps, run_id=tl.RUN_ID)
        for field in SAME_FIELDS:
            with self.subTest(field=field):
                self.assertEqual(counted[field], plain[field])
        self.assertEqual(plain["target_config"], summary_of(()))
        self.assertTrue(counted["target_config"]["count"] > 0)
        # 事後の記録も同じ数えで、比べ（compare）は数えを見ない
        after = tree_guard.take_snapshot(target, deps=self.deps, phase="after", run_id=tl.RUN_ID)
        self.assertEqual(after["target_config"], counted["target_config"])
        self.assertEqual(tree_guard.compare(counted, after)["result"], tree_guard.UNCHANGED)
        self.assertEqual(tree_guard.compare(plain, after)["result"], tree_guard.UNCHANGED)

    def test_git_folder_outside_the_target_is_not_counted(self):
        # linked worktree: 共有の git のフォルダ（対象の外）の中の CLAUDE.md は対象の中でないので数えない
        main = self.sb.init_repo(self.sb.path("main"), {"app.py": "print(1)\n"})
        touch(main, ".git/CLAUDE.md")
        worktree = self.sb.path("wt")
        self.sb.git(["worktree", "add", "-q", "-b", "wt-branch", worktree], main)
        touch(worktree, "pkg/CLAUDE.md")
        record = tree_guard.take_snapshot(worktree, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        self.assertIn(".git/CLAUDE.md", record["git_entries"])
        self.assertEqual(record["target_config"], summary_of(("pkg/CLAUDE.md",)))

    def test_links_are_counted_by_name_and_not_followed(self):
        outside = self.sb.path("outside")
        touch(outside, "CLAUDE.md")
        touch(outside, ".claude/skills/x/SKILL.md")
        target = self.sb.init_repo(self.sb.path("git-links"), {"README.md": "readme\n"})
        if not (make_dir_link(outside, os.path.join(target, ".claude")) and make_dir_link(outside, os.path.join(target, "docs"))):
            self.skipTest("環境: フォルダへのリンクを作れない")
        record = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        # .claude はリンクの項目として 1 件。docs の先（CLAUDE.md・.claude）はたどらない
        self.assertEqual(record["target_config"], summary_of((".claude",)))
        self.assertEqual(record["entries"][".claude"][0], "l")


class WalkMethod(unittest.TestCase):
    """walk 方式: 対象のすべてを歩いて数える（入れ子の .git のフォルダの中も歩く）"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.deps = self.sb.deps()

    def tearDown(self):
        self.sb.close()

    def test_counts_every_depth_and_spelling(self):
        target = build_walk_layout(self.sb)
        record = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual((record["status"], record["method"]), (tree_guard.STATUS_OK, tree_guard.METHOD_WALK), record["reasons"])
        self.assertEqual(record["target_config"], summary_of(WORKTREE_FOUND + ("vendor/lib/.git/.claude",)))

    def test_overlay_does_not_change_the_record(self):
        target = build_walk_layout(self.sb)
        counted = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        plain = without_counting(tree_guard.take_snapshot, target, deps=self.deps, run_id=tl.RUN_ID)
        for field in SAME_FIELDS:
            with self.subTest(field=field):
                self.assertEqual(counted[field], plain[field])

    def test_links_are_counted_by_name_and_not_followed(self):
        outside = self.sb.path("outside")
        touch(outside, "CLAUDE.md")
        touch(outside, ".mcp.json")
        target = self.sb.path("walk-links")
        touch(target, "README.md")
        if not (make_dir_link(outside, os.path.join(target, ".claude-plugin")) and make_dir_link(outside, os.path.join(target, "docs"))):
            self.skipTest("環境: フォルダへのリンクを作れない")
        record = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        self.assertEqual(record["target_config"], summary_of((".claude-plugin",)))

    def test_hidden_and_folded_spellings_on_the_file_system(self):
        # ファイルシステムに置いた綴りの違う名前（別のフォルダに分ける。大文字小文字を区別しないファイルシステムで重ならないように）
        target = self.sb.path("walk-spellings")
        hidden = "b/CLAUDE" + ZWNJ + ".md"
        found = set()
        for rel in ("a/Claude.MD", hidden, "c/.mcp.j" + LONG_S + "on", "d/claude.local.MD", "e/.CLAUDE-PLUGIN/x"):
            folder = rel.split("/", 1)[0]
            try:
                touch(target, rel)
                # ファイルシステムが置いた綴り（名前を正規化するものがあるので、一覧の名前で期待を作る）
                found.update(folder + "/" + name for name in os.listdir(os.path.join(target, folder)))
            except OSError:
                continue
        if len(found) < 3:
            self.skipTest("環境: 綴りの違う名前を置けない")
        record = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        self.assertEqual(record["target_config"], summary_of(found))
        if hidden in found:
            # 記録の相対パスは表示の置き換えを通す（見えない文字を記録に入れない）
            self.assertIn("b/CLAUDE" + REPL + ".md", record["target_config"]["paths"])
            self.assertNotIn(hidden, record["target_config"]["paths"])


class Limits(unittest.TestCase):
    """記録と data の相対パスは昇順の先頭 TARGET_CONFIG_IN_DATA 件。検査不能で打ち切った記録は数え終えていない（complete が偽）"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.deps = self.sb.deps()

    def tearDown(self):
        self.sb.close()

    def test_paths_are_capped(self):
        target = self.sb.path("many")
        total = tree_guard.TARGET_CONFIG_IN_DATA + 5
        rels = ["p%03d/.claude" % i for i in range(total)]
        for rel in rels:
            touch(target, rel + "/settings.json")
        record = tree_guard.take_snapshot(target, deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual(record["status"], tree_guard.STATUS_OK, record["reasons"])
        summary = record["target_config"]
        self.assertEqual((summary["count"], summary["kinds"][".claude"], len(summary["paths"])), (total, total, tree_guard.TARGET_CONFIG_IN_DATA))
        self.assertEqual(summary["paths"], sorted(rels)[:tree_guard.TARGET_CONFIG_IN_DATA])
        self.assertTrue(tree_guard._valid_config(summary, True))

    def test_stopped_walks_are_not_complete(self):
        git_target = build_git_layout(self.sb)
        walk_target = build_walk_layout(self.sb)
        rows = (
            (git_target, {"worktree_walk": 4}, "limit_worktree"),
            (walk_target, {"entries": 4}, "limit_entries"),
            (git_target, {"git_entries": 2}, "limit_git_entries"),
        )
        for target, limits, reason in rows:
            with self.subTest(reason=reason):
                record = tree_guard.take_snapshot(target, deps=self.deps, limits=limits, run_id=tl.RUN_ID)
                self.assertEqual((record["status"], record["reasons"][0]), (tree_guard.STATUS_UNVERIFIABLE, reason))
                summary = record["target_config"]
                self.assertFalse(summary["complete"])
                self.assertTrue(tree_guard._valid_config(summary, False))
                full = set(WORKTREE_FOUND + (".git/CLAUDE.md", "vendor/lib/.git/.claude"))
                self.assertTrue(set(summary["paths"]) <= full, summary["paths"])
                # 止め・上限は数えを外しても同じ
                plain = without_counting(tree_guard.take_snapshot, target, deps=self.deps, limits=limits, run_id=tl.RUN_ID)
                self.assertEqual((plain["status"], plain["reasons"], plain["detail"]), (record["status"], record["reasons"], record["detail"]))
        # 作業ツリーの走査を終えた後の git の段の検査不能: 作業ツリーの分は見つけてある（最上位の .git の中はまだ歩いていない）
        deps = self.sb.deps(git=self.sb.runner({"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}))
        record = tree_guard.take_snapshot(git_target, deps=deps, run_id=tl.RUN_ID)
        self.assertEqual(record["reasons"], ["safe_directory"])
        self.assertEqual(record["target_config"], summary_of(WORKTREE_FOUND, complete=False))

    def test_records_without_a_walk(self):
        empty = summary_of((), complete=False)
        record = tree_guard.take_snapshot(self.sb.path("missing"), deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual((record["reasons"], record["target_config"]), (["target_missing"], empty))
        touch(self.sb.root, "file-target")
        record = tree_guard.take_snapshot(self.sb.path("file-target"), deps=self.deps, run_id=tl.RUN_ID)
        self.assertEqual((record["reasons"], record["target_config"]), (["target_not_dir"], empty))


class Envelope(unittest.TestCase):
    """B06 の封筒（data に数え。表示は変えない）と、読む側の recorded_target_config（形が合わなければ止める側に倒す）"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.deps = self.sb.deps()
        self.target = build_git_layout(self.sb, "env-config")
        # 表示の置き換えを通す名前（書式の制御の文字を含むフォルダ）
        self.bidi = "x" + RLO + "y"
        touch(self.target, self.bidi + "/CLAUDE.md")
        self.real = safe_io.to_slash(safe_io.realpath(self.target))
        self.key = paths.target_key(self.real)
        target_dir = paths.target_dir(self.sb.base, self.real, self.key)
        safe_io.ensure_dir(paths.work_dir(self.deps, tl.RUN_ID), paths.roots(self.deps))
        state = window.new_state(tl.RUN_ID, "audit")
        state.update(target_realpath=self.real, target_key=self.key, data_root=safe_io.to_slash(self.sb.base), data_root_kind="home")
        window.save_state(self.deps, tl.RUN_ID, state)
        registry.ensure_target(self.deps, self.key, self.real, "self", None, self.sb.base, "home", target_dir)
        self.record_path = os.path.join(paths.work_dir(self.deps, tl.RUN_ID), tree_guard.BEFORE_NAME)

    def tearDown(self):
        self.sb.close()

    def expected(self, complete=True, extra=(".git/CLAUDE.md",)):
        return summary_of(WORKTREE_FOUND + extra + (self.bidi + "/CLAUDE.md",), complete=complete)

    def test_b06_data_and_reader(self):
        self.assertEqual(tree_guard.recorded_target_config(self.deps, tl.RUN_ID), (None, "record_missing"))
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["status"]), (0, "ok"), env["display"])
        # 表示は今のまま（1 行）。data・記録・読む側の相対パスは表示の置き換えを通したもの（見えない文字を入れない）
        self.assertEqual(len(env["display"]), 1)
        self.assertTrue(env["display"][0].startswith("対象の記録: "))
        expected = self.expected()
        self.assertEqual(env["data"]["target_config"], expected)
        record = safe_io.read_json(self.record_path, max_bytes=tree_guard.RECORD_MAX_READ)
        self.assertEqual(record["target_config"], expected)
        summary, problem = tree_guard.recorded_target_config(self.deps, tl.RUN_ID)
        self.assertIsNone(problem)
        self.assertEqual(summary, expected)
        self.assertIn("x" + REPL + "y/CLAUDE.md", summary["paths"])
        self.assertFalse(any(RLO in rel for rel in summary["paths"]))
        # 返す値は写し（呼び手が変えても記録に響かない）
        summary["paths"].append("x")
        summary["kinds"]["CLAUDE.md"] = 0
        self.assertEqual(tree_guard.recorded_target_config(self.deps, tl.RUN_ID), (expected, None))

    def test_unverifiable_record_is_not_zero(self):
        deps = self.sb.deps(git=self.sb.runner({"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}))
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=deps)
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["safe_directory"]))
        self.assertFalse(env["data"]["target_config"]["complete"])
        summary, problem = tree_guard.recorded_target_config(self.deps, tl.RUN_ID)
        self.assertEqual(problem, "record_unverifiable")
        self.assertEqual(summary, self.expected(complete=False, extra=()))

    def test_target_unknown_record(self):
        window.update_state(self.deps, tl.RUN_ID, target_realpath=None)
        env = tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        self.assertEqual((env["exit"], env["data"]["reasons"]), (12, ["target_unknown"]))
        self.assertEqual(tree_guard.recorded_target_config(self.deps, tl.RUN_ID), (summary_of((), complete=False), "record_unverifiable"))

    def _rewrite(self, change):
        record = safe_io.read_json(self.record_path, max_bytes=tree_guard.RECORD_MAX_READ)
        change(record)
        safe_io.write_json(self.record_path, record, paths.roots(self.deps))

    def test_reader_rejects_bad_shapes(self):
        tree_guard.snapshot_envelope(tl.RUN_ID, deps=self.deps)
        original = safe_io.read_json(self.record_path, max_bytes=tree_guard.RECORD_MAX_READ)

        def config(**fields):
            return lambda record: record["target_config"].update(fields)

        def kinds(**fields):
            return lambda record: record["target_config"]["kinds"].update(fields)

        paths_now = original["target_config"]["paths"]
        invalid = (
            ("no_field", lambda record: record.pop("target_config")),
            ("not_dict", lambda record: record.update(target_config=[])),
            ("extra_key", config(note="x")),
            ("complete_false", config(complete=False)),
            ("complete_int", config(complete=1)),
            ("count_zero", config(count=0)),
            ("count_bool", config(count=True)),
            ("count_negative", config(count=-1)),
            ("kinds_sum", kinds(**{"CLAUDE.md": 0})),
            ("kinds_extra", kinds(**{"AGENTS.md": 0})),
            ("kinds_bool", kinds(**{".mcp.json": True})),
            ("paths_short", config(paths=paths_now[:-1])),
            ("paths_not_config", config(paths=paths_now[:-1] + ["zz/notes.md"])),
            ("paths_replaced_not_config", config(paths=paths_now[:-1] + ["zz/notes" + REPL + ".md"])),
            ("paths_dotdot", config(paths=["../CLAUDE.md"] + paths_now[1:])),
            ("paths_empty_part", config(paths=["a//CLAUDE.md"] + paths_now[1:])),
            ("paths_not_str", config(paths=[1] + paths_now[1:])),
            # 記録の本体（digest）・run_id・phase が合わない
            ("digest", lambda record: record["entries"].update({"README.md": ["f", 1, "0" * 64]})),
            ("run_id", lambda record: record.update(run_id="r20261123T010203Z-00000000")),
            ("phase", lambda record: record.update(phase="after")),
        )
        for name, change in invalid:
            with self.subTest(row=name):
                safe_io.write_json(self.record_path, original, paths.roots(self.deps))
                self.assertIsNone(tree_guard.recorded_target_config(self.deps, tl.RUN_ID)[1])
                self._rewrite(change)
                self.assertEqual(tree_guard.recorded_target_config(self.deps, tl.RUN_ID), (None, "record_invalid"))
        # 置き換えの後の名前（U+FFFD を除けば設定の物の名前）は形に合う
        safe_io.write_json(self.record_path, original, paths.roots(self.deps))
        self._rewrite(config(paths=paths_now[:-1] + ["zz/CLAUDE" + REPL + ".md"]))
        self.assertIsNone(tree_guard.recorded_target_config(self.deps, tl.RUN_ID)[1])
        # 検査不能の記録で complete を真にした形も合わない
        safe_io.write_json(self.record_path, dict(original, status=tree_guard.STATUS_UNVERIFIABLE), paths.roots(self.deps))
        self.assertEqual(tree_guard.recorded_target_config(self.deps, tl.RUN_ID), (None, "record_invalid"))
        # 読めない記録
        tl.write(self.record_path, b"{not json")
        self.assertEqual(tree_guard.recorded_target_config(self.deps, tl.RUN_ID), (None, "record_invalid"))


if __name__ == "__main__":
    unittest.main()
