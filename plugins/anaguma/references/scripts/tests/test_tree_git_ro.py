# tree/git_ro の L1 の試験（T1-06。AC-55 の git・INV-43・LD-46・AC-03 の除外の確認）
# 使い捨てのリポジトリは試験の一時フォルダに作る（tree_testlib.Sandbox）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import json
import os
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.append(HERE)

import tree_testlib as tl  # noqa: E402
from core import paths  # noqa: E402
from tree import git_ro, tree_guard  # noqa: E402


def _call_from(row_input):
    return git_ro.Call(
        row_input["call_id"],
        row_input["sub"],
        fixed=row_input.get("fixed", ()),
        ok_codes=row_input.get("ok_codes", (0,)),
        config=row_input.get("config", ()),
    )


class CallTable(unittest.TestCase):
    """呼び出し表の静的な検査（LD-46 の「付けられない命令の一覧を静的に検査する」）"""

    def test_ld46_static_table(self):
        self.assertEqual(git_ro.table_violations(), [])

    def test_ld46_argv_shape(self):
        for call_id, call in sorted(git_ro.CALLS.items()):
            with self.subTest(id=call_id):
                argv = git_ro.build_argv(call, [git_ro._SAMPLE[kind] for kind, _ in call.params])
                self.assertEqual(tuple(argv[: len(git_ro.GLOBAL_FLAGS)]), git_ro.GLOBAL_FLAGS)
                self.assertNotIn(call.sub, git_ro.WORKTREE_CONTENT_COMMANDS)
                if call.sub in git_ro.NO_DIFF_FLAG_COMMANDS:
                    for flag in git_ro.DIFF_FLAGS:
                        self.assertNotIn(flag, argv)
                for arg in argv:
                    self.assertNotIn(arg, git_ro.FORBIDDEN_ARGS)

    def test_ld106_multi_pack_index_is_fixed(self):
        # LD-106 の (4): multi-pack-index を使わせない固定のフラグ。呼び出しごとの -c で上書きさせない（ac55-mut-019）
        flags = list(git_ro.GLOBAL_FLAGS)
        index = flags.index("core.multiPackIndex=false")
        self.assertEqual(flags[index - 1], "-c")
        self.assertIn("core.multipackindex", git_ro.PROTECTED_CONFIG)
        for call in git_ro.CALLS.values():
            self.assertIn("core.multiPackIndex=false", git_ro.build_argv(call, [git_ro._SAMPLE[kind] for kind, _ in call.params]))

    def test_ld109_sparse_overrides_are_fixed(self):
        # LD-109 の (1): 索引を読む段で skip-worktree の項目の名前を lstat させず、tree のオブジェクトを書かせない 3 つの上書き。
        # 固定のフラグの -c の後ろにあり、どの呼び出しの引数にも入り、PROTECTED_CONFIG に入っていて、呼び出しごとの -c（大文字小文字を
        # 変えた綴りも）で外せない（ac55-mut-020〜022 も同じ）
        flags = list(git_ro.GLOBAL_FLAGS)
        for setting in ("core.sparseCheckout=false", "sparse.expectFilesOutsideOfPatterns=true", "index.sparse=false"):
            with self.subTest(setting=setting):
                index = flags.index(setting)
                self.assertEqual(flags[index - 1], "-c")
                self.assertIn(setting.split("=", 1)[0].lower(), git_ro.PROTECTED_CONFIG)
                for call in git_ro.CALLS.values():
                    self.assertIn(setting, git_ro.build_argv(call, [git_ro._SAMPLE[kind] for kind, _ in call.params]))
        for setting in ("core.sparseCheckout=true", "Core.SparseCheckout=true", "sparse.expectFilesOutsideOfPatterns=false",
                        "SPARSE.expectfilesoutsideofpatterns=false", "index.sparse=true", "Index.Sparse=true"):
            with self.subTest(override=setting):
                call = git_ro.Call("override", "rev-parse", ("HEAD",), config=("-c", setting))
                found = git_ro.table_violations({call.call_id: call}, allowed={call.call_id: git_ro.call_shape(call)})
                self.assertTrue(any("固定の設定を上書き" in text for text in found), found)

    def test_ld109_fixed_settings_are_all_protected(self):
        # LD-109 の (3): 固定のフラグの -c の鍵は、どれも呼び出しごとの -c から守る（固定のフラグに鍵を足したら PROTECTED_CONFIG にも
        # 足す。git の版を上げるときの点検の項目）
        flags = list(git_ro.GLOBAL_FLAGS)
        keys = set(flags[index + 1].split("=", 1)[0].lower() for index in range(len(flags) - 1) if flags[index] == "-c")
        self.assertEqual(keys, set(git_ro.PROTECTED_CONFIG))

    def test_ld110_index_threads_is_fixed(self):
        # LD-110 の (1)（M-3）: index.threads が 2 以上だと、git は索引の末尾の EOIE の offset から拡張を読む。-c index.threads=1 は
        # 固定のフラグの -c の後ろにあり、どの呼び出しの引数にも入り、PROTECTED_CONFIG に入っていて、呼び出しごとの -c（大文字小文字を
        # 変えた綴り・true・0 も）で外せない（ac55-mut-023 も同じ）
        flags = list(git_ro.GLOBAL_FLAGS)
        index = flags.index("index.threads=1")
        self.assertEqual(flags[index - 1], "-c")
        self.assertIn("index.threads", git_ro.PROTECTED_CONFIG)
        for call in git_ro.CALLS.values():
            self.assertIn("index.threads=1", git_ro.build_argv(call, [git_ro._SAMPLE[kind] for kind, _ in call.params]))
        for setting in ("index.threads=2", "Index.Threads=2", "INDEX.THREADS=true", "index.threads=0"):
            with self.subTest(override=setting):
                call = git_ro.Call("override", "ls-files", ("-z", "-s"), config=("-c", setting))
                found = git_ro.table_violations({call.call_id: call}, allowed={call.call_id: git_ro.call_shape(call)})
                self.assertTrue(any("固定の設定を上書き" in text for text in found), found)

    def test_ld46_builder_adds_diff_and_signature_flags(self):
        argv = git_ro.build_argv(git_ro.Call("probe", "log", ("-1", "--format=%H")))
        at = argv.index("log")
        self.assertEqual(argv[at + 1 : at + 4], ["--no-ext-diff", "--no-textconv", "--no-show-signature"])
        argv = git_ro.build_argv(git_ro.Call("probe", "status", ("-z",)))
        self.assertIn("--ignore-submodules=all", argv)

    def test_ac55_mutants(self):
        # 否定の規則（読み取りの命令・使わない引数・固定の設定など）の行。LD-108 の (5) の呼び出しごとの許可の一覧は、確かめる行
        # そのものの形を渡して外す（許可の一覧の行は test_ld108_allowlist_mutants）
        for row in tl.load_table("ac55_git_mutants.json"):
            with self.subTest(id=row["id"]):
                call = _call_from(row["input"])
                found = git_ro.table_violations({call.call_id: call}, allowed={call.call_id: git_ro.call_shape(call)})
                expected = row["expect"]["violation"]
                if expected is None:
                    self.assertEqual(found, [])
                else:
                    self.assertTrue(any(expected in text for text in found), found)

    def test_run_rejects_outside_the_table(self):
        cwd = os.path.abspath(os.sep)
        with self.assertRaises(ValueError):
            git_ro.run("status", cwd=cwd)
        with self.assertRaises(ValueError):
            git_ro.run("rev_commit", (), cwd=cwd)
        with self.assertRaises(ValueError):
            git_ro.run("rev_commit", ("--output=x",), cwd=cwd)
        with self.assertRaises(ValueError):
            git_ro.run("toplevel", cwd="relative/dir")

    def test_ld107_no_worktree_walk_in_table(self):
        # LD-107 の (1): 表に git が作業ツリーをたどる命令を置かない（前の untracked〔ls-files --others〕を外した）。標準入力を読むのは
        # 無視の判定（check-ignore --no-index --stdin -z）だけ
        self.assertNotIn("untracked", git_ro.CALLS)
        for call_id, call in sorted(git_ro.CALLS.items()):
            with self.subTest(id=call_id):
                argv = git_ro.build_argv(call, [git_ro._SAMPLE[kind] for kind, _ in call.params])
                if call.sub == "ls-files":
                    self.assertFalse(set(argv) & git_ro.LS_FILES_WALK_ARGS, argv)
                self.assertEqual(call.stdin, call_id == "ignored_paths")
        call = git_ro.CALLS["ignored_paths"]
        self.assertEqual((call.sub, call.fixed, call.ok_codes, call.config), ("check-ignore", ("--no-index", "--stdin", "-z"), (0, 1), ()))

    def test_ld107_table_mutants(self):
        rows = (
            ("ls-files-others", git_ro.Call("m1", "ls-files", ("-z", "--others", "--exclude-standard")), "作業ツリーをたどらせる引数 --others"),
            ("ls-files-o", git_ro.Call("m2", "ls-files", ("-z", "-o")), "作業ツリーをたどらせる引数 -o"),
            ("ls-files-directory", git_ro.Call("m3", "ls-files", ("-z", "--directory")), "作業ツリーをたどらせる引数 --directory"),
            ("stdin-without-flag", git_ro.Call("m4", "check-ignore", ("--no-index", "--stdin", "-z")), "標準入力を読む呼び出しの印"),
            ("flag-without-stdin", git_ro.Call("m5", "rev-parse", ("HEAD",), stdin=True), "標準入力を読む呼び出しの印"),
        )
        for row_id, call, expected in rows:
            with self.subTest(id=row_id):
                found = git_ro.table_violations({call.call_id: call})
                self.assertTrue(any(expected in text for text in found), found)

    def test_ld108_allowlist_mutants(self):
        # LD-108 の (5): 表の各行の引数は、呼び出しごとの許可の一覧と完全一致でなければならない。否定の一覧が当てない形（長い
        # オプションの省略・束ねた短いオプション・作業ツリーを読むほかの引数・除外のファイルを開く引数）も当たる
        self.assertEqual(sorted(git_ro.ALLOWED_CALLS), sorted(git_ro.CALLS))
        base = git_ro.CALLS["index_entries"]
        rows = (
            ("abbreviated-others", ("-z", "--oth")),
            ("bundled-short", ("-zo",)),
            ("modified", ("-z", "-s", "-m")),
            ("deleted", ("-z", "-s", "-d")),
            ("eol", ("-z", "-s", "--eol")),
            ("exclude-pattern", ("-z", "-s", "-X", "x")),
            ("exclude-from", ("-z", "-s", "--exclude-from=x")),
            ("reordered", ("-s", "-z")),
        )
        for row_id, fixed in rows:
            with self.subTest(id=row_id):
                call = git_ro.Call(base.call_id, base.sub, fixed)
                found = git_ro.table_violations({call.call_id: call})
                self.assertTrue(any("許可の一覧と完全一致しない" in text for text in found), found)
        found = git_ro.table_violations({"new_call": git_ro.Call("new_call", "rev-parse", ("--show-toplevel",))})
        self.assertTrue(any("許可の一覧（ALLOWED_CALLS）に無い" in text for text in found), found)
        # 表の外の行（許可の一覧にだけある行）も違反
        extra = dict(git_ro.ALLOWED_CALLS, ghost=("rev-parse", (), ("--show-toplevel",), ()))
        with mock.patch.object(git_ro, "ALLOWED_CALLS", extra):
            self.assertTrue(any("許可の一覧の行が表に無い" in text for text in git_ro.table_violations()))

    def test_ld107_run_stdin_rules(self):
        # 標準入力はバイト列で、標準入力を読む呼び出しにだけ渡せる（.git を探す前に止める）
        cwd = os.path.abspath(os.sep)
        with self.assertRaises(ValueError):
            git_ro.run("toplevel", cwd=cwd, stdin=b"x")
        with self.assertRaises(ValueError):
            git_ro.run("ignored_paths", cwd=cwd, stdin="./a" + chr(0))

    def test_ld107_fake_runner_gets_stdin_only_when_the_call_reads_it(self):
        seen = []

        def fake(argv, cwd, **kwargs):
            seen.append((argv[len(git_ro.GLOBAL_FLAGS)], kwargs))
            return git_ro.RawResult(0, "", "", None)

        sb = tl.Sandbox()
        self.addCleanup(sb.close)
        repo = sb.path("marker")
        tl.make_git_marker(repo)
        deps = tl.deps_mod.default_deps(git=fake)
        git_ro.run("head", cwd=repo, deps=deps)
        git_ro.run("ignored_paths", cwd=repo, deps=deps, stdin=b"./a" + bytes([0]))
        git_ro.run("ignored_paths", cwd=repo, deps=deps)
        self.assertEqual(seen, [("rev-parse", {}), ("check-ignore", {"stdin": b"./a" + bytes([0])}), ("check-ignore", {"stdin": b""})])


class Args(unittest.TestCase):
    def test_ac55_arg_rows(self):
        for row in tl.load_table("ac55_git_args.json"):
            with self.subTest(id=row["id"]):
                check = git_ro.PARAM_KINDS[row["input"]["kind"]]
                self.assertEqual(check(row["input"]["value"]), row["expect"]["valid"])


class Classify(unittest.TestCase):
    def test_ac55_classify_rows(self):
        for row in tl.load_table("ac55_git_classify.json"):
            with self.subTest(id=row["id"]):
                given = row["input"]
                raw = git_ro.RawResult(given["code"], "", given["err"], given["kind"])
                self.assertEqual(git_ro.classify(git_ro.CALLS[given["call"]], raw), row["expect"]["kind"])

    def test_fake_runner_tuple_and_summary(self):
        seen = []

        def fake(argv, cwd):
            seen.append(list(argv))
            return (128, "", "fatal: detected dubious ownership in repository at 'x'\n")

        deps = tl.deps_mod.default_deps(git=fake)
        sb = tl.Sandbox()
        self.addCleanup(sb.close)
        # LD-97 の (2): 有効な形の .git があるときだけ git を呼ぶ（無ければ実行器を呼ばずに NOT_REPOSITORY）
        repo = sb.path("marker")
        tl.make_git_marker(repo)
        result = git_ro.run("head", cwd=repo, deps=deps)
        self.assertEqual(result.kind, git_ro.UNSAFE_REPOSITORY)
        self.assertEqual(seen[0], git_ro.build_argv(git_ro.CALLS["head"]))
        self.assertEqual(sorted(result.summary()), ["call", "code", "kind"])


class RemoteValue(unittest.TestCase):
    """LD-106 の (11): remote_url の値（git の出力の終わりの改行 1 つを除いた全体）に制御文字（Cc・Zl・Zp）があれば、値を返さずに
    CONTROL_CHARACTERS（呼び手は読めないとして扱い、値を表示にも記録にも出さない）。値は偽の実行器が返す"""

    MARK = "bb-remote-mark"

    def setUp(self):
        self.sb = tl.Sandbox()
        self.repo = self.sb.path("marker")
        tl.make_git_marker(self.repo)

    def tearDown(self):
        self.sb.close()

    def run_remote(self, code, out):
        deps = self.sb.deps(git=lambda argv, cwd: git_ro.RawResult(code, out, "", None))
        return git_ro.run("remote_url", cwd=self.repo, deps=deps)

    def test_control_characters_refuse_the_value(self):
        cr, esc = chr(13), chr(27)
        rows = (
            ("cr-hides-the-head", "https://evil.example/" + self.MARK + cr + "https://example.invalid/org/app.git\n"),
            ("escaped-lf-in-the-value", "https://evil.example/" + self.MARK + "\nhttps://example.invalid/org/app.git\n"),
            ("esc", "https://example.invalid/org/app.git" + esc + "[2K" + self.MARK + "\n"),
            ("line-separator", "https://example.invalid/org/app.git" + chr(0x2028) + self.MARK + "\n"),
            ("paragraph-separator", "https://example.invalid/" + self.MARK + chr(0x2029) + "\n"),
            ("nel", "https://example.invalid/" + self.MARK + chr(0x85) + "\n"),
            ("tab", "https://example.invalid/" + self.MARK + "\tx\n"),
            ("trailing-cr", "https://example.invalid/" + self.MARK + cr + "\n"),
            ("no-final-newline", "https://example.invalid/" + self.MARK + esc),
            # LD-107 の (2): 方向の制御（同じ行の後ろの文の並びを、表示の上で入れ替える）
            ("right-to-left-override", "https://example.invalid/" + self.MARK + chr(0x202E) + "tig.ppa\n"),
            ("left-to-right-isolate", "https://example.invalid/" + chr(0x2066) + self.MARK + chr(0x2069) + "\n"),
        )
        for row_id, out in rows:
            with self.subTest(id=row_id):
                result = self.run_remote(0, out)
                self.assertEqual((result.kind, result.out), (git_ro.CONTROL_CHARACTERS, ""))
                self.assertFalse(result.ok)
                self.assertNotIn(self.MARK, repr(result.summary()) + result.out + result.err)

    def test_plain_values_are_unchanged(self):
        result = self.run_remote(0, "https://user:pw@example.invalid/org/app.git\n")
        self.assertEqual((result.kind, result.out), (git_ro.OK, "https://example.invalid/org/app.git"))
        result = self.run_remote(0, "git@example.invalid:org/app.git\n")
        self.assertEqual((result.kind, result.out), (git_ro.OK, "example.invalid:org/app.git"))
        # remote が無い（終了コード 1）は今のまま
        result = self.run_remote(1, "")
        self.assertEqual((result.kind, result.code, result.out), (git_ro.OK, 1, ""))

    def test_has_control_characters(self):
        for text in ("a" + chr(13), chr(27), chr(0x2028), chr(0x2029), chr(0x85), "\t", "\n", chr(0), chr(0x7F), chr(0x9B)):
            with self.subTest(refused=repr(text)):
                self.assertTrue(git_ro.has_control_characters(text))
        # LD-107 の (2): 方向の制御（U+061C・U+200E・U+200F・U+202A〜U+202E・U+2066〜U+2069）
        for code in [0x061C, 0x200E, 0x200F] + list(range(0x202A, 0x202F)) + list(range(0x2066, 0x206A)):
            with self.subTest(bidi=hex(code)):
                self.assertTrue(git_ro.has_control_characters("a" + chr(code) + "b"))
        # LD-108 の (9): 幅の無い文字（U+200B〜U+200D・U+2060〜U+2064・U+FEFF）。前の期待（U+200B と U+200D は通す）はこの決定と
        # 合わないので、通さない側へ移した
        for code in list(range(0x200B, 0x200E)) + list(range(0x2060, 0x2065)) + [0xFEFF]:
            with self.subTest(zero_width=hex(code)):
                self.assertTrue(git_ro.has_control_characters("a" + chr(code) + "b"))
        # LD-109 の (5): 隠し文字の表（report/mask の一覧と Unicode の Cf のすべて）を共有する。前の期待（U+2065・U+206A は通す）は
        # この決定と合わないので、通さない側へ移した（U+206A は Cf、U+2065 は report/mask の一覧の U+2060〜U+2069 の中）
        mask_list = [0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180E, 0x2065, 0x3164, 0xFFA0, 0xE0000, 0xE0041, 0xE007F]
        format_chars = [0x00AD, 0x0600, 0x0605, 0x06DD, 0x070F, 0x08E2, 0x206A, 0x206F, 0xFFF9, 0xFFFB, 0x110BD, 0x1D173, 0xE0001]
        for code in mask_list + format_chars:
            with self.subTest(hidden=hex(code)):
                self.assertTrue(git_ro.has_control_characters("a" + chr(code) + "b"))
        for text in ("https://example.invalid/a b", "機能", "", None, b"\r", chr(0x200A), chr(0x3000), chr(0x00A0), chr(0xFFFC)):
            with self.subTest(accepted=repr(text)):
                self.assertFalse(git_ro.has_control_characters(text))


class Parse(unittest.TestCase):
    def test_ac55_parse_rows(self):
        for row in tl.load_table("ac55_git_parse.json"):
            with self.subTest(id=row["id"]):
                fn = row["input"]["fn"]
                out = row["input"]["out"]
                expect = row["expect"]
                if fn == "check_ignore":
                    self.assertEqual(git_ro.parse_check_ignore(out), expect["value"])
                elif fn == "userinfo":
                    self.assertEqual(git_ro.strip_userinfo(out), expect["value"])
                elif expect.get("error"):
                    with self.assertRaises(ValueError):
                        git_ro.parse_index_entries(out)
                else:
                    self.assertEqual([list(e) for e in git_ro.parse_index_entries(out)], expect["value"])


def _params_for(call, head):
    values = []
    for kind, _ in call.params:
        if kind == "rev":
            values.append(head)
        elif kind == "hex_prefix":
            values.append(head[:6])
        else:
            values.append(".claude/.local/")
    return values


class RealGit(unittest.TestCase):
    """実物の git（2026-11-23 の確認は git 2.41.0.windows.2）での固定のフラグと読み取り専用"""

    def setUp(self):
        self.sb = tl.Sandbox()
        self.repo = self.sb.init_repo(self.sb.path("repo"), {"a.txt": "a\n", "sub/b.txt": "b\n", ".gitignore": "*.log\n"})
        self.sb.git(["remote", "add", "origin", "https://user:pw@example.com/org/repo.git"], self.repo)
        self.head = self.sb.git(["rev-parse", "HEAD"], self.repo).stdout.strip()

    def tearDown(self):
        self.sb.close()

    def test_ld46_every_call_runs_with_fixed_flags(self):
        deps = self.sb.deps()
        for call_id, call in sorted(git_ro.CALLS.items()):
            with self.subTest(id=call_id):
                result = git_ro.run(call_id, _params_for(call, self.head), cwd=self.repo, deps=deps)
                self.assertEqual(result.kind, git_ro.OK, (result.code, result.err))
        remote = git_ro.run("remote_url", cwd=self.repo, deps=deps)
        self.assertEqual(remote.out, "https://example.com/org/repo.git")

    def test_ld46_diff_flags_rejected_by_table_commands(self):
        env = self.sb.setup_env()
        for sub in sorted(set(call.sub for call in git_ro.CALLS.values())):
            with self.subTest(sub=sub):
                call = sorted((c for c in git_ro.CALLS.values() if c.sub == sub), key=lambda c: c.call_id)[0]
                tail = list(call.fixed) + [template.format(v) for (_, template), v in zip(call.params, _params_for(call, self.head))]
                argv = list(git_ro.GLOBAL_FLAGS) + list(call.config) + [sub] + list(git_ro.DIFF_FLAGS) + tail
                raw = git_ro._spawn(self.sb.git_exe, argv, self.repo, env)
                if sub == "rev-parse":
                    # 終了 0 のまま 2 つのフラグを出力に混ぜる（付けると出力が壊れる）
                    self.assertEqual(raw.code, 0)
                    self.assertIn("--no-ext-diff", raw.out)
                else:
                    self.assertEqual(raw.code, 129, raw.err)

    def test_ld46_diff_flags_accepted_by_diff_commands(self):
        env = self.sb.setup_env()
        for sub, tail in (("log", ["-1", "--format=%H"]), ("diff-tree", ["-r", "--name-only", "HEAD"]), ("rev-list", ["-1", "HEAD"])):
            with self.subTest(sub=sub):
                argv = list(git_ro.GLOBAL_FLAGS) + [sub] + list(git_ro.DIFF_FLAGS) + tail
                raw = git_ro._spawn(self.sb.git_exe, argv, self.repo, env)
                self.assertEqual(raw.code, 0, raw.err)

    def test_inv01_table_calls_write_nothing(self):
        # stat の情報を索引と合わなくしてから読み取りの命令をすべて動かし、.git/index を含むバイト列が変わらないこと
        for rel in ("a.txt", "sub/b.txt"):
            tl.shift_mtime(os.path.join(self.repo, *rel.split("/")))
        before = tl.raw_digest(self.repo)
        deps = self.sb.deps()
        for call_id, call in sorted(git_ro.CALLS.items()):
            git_ro.run(call_id, _params_for(call, self.head), cwd=self.repo, deps=deps)
        git_ro.check_excluded(self.repo, deps)
        tree_guard.take_snapshot(self.repo, deps=deps)
        self.assertEqual(tl.raw_digest(self.repo), before)

    def test_ld106_remote_url_with_control_characters(self):
        # LD-106 の (11): 実際の git が返す remote の url に制御文字（ESC・引用の中の \n の逃がし）があれば、値を返さない。
        # 前の読み方（最後の行だけを取る）では、\n の後ろの別の URL を、git の使う値と違うまま返していた
        deps = self.sb.deps()
        config = os.path.join(self.repo, ".git", "config")
        rows = (("esc", "https://example.invalid/a" + chr(27) + "b"),
                ("escaped-lf", '"https://evil.example/x' + chr(92) + 'nhttps://example.com/org/repo.git"'))
        for row_id, text in rows:
            with self.subTest(id=row_id):
                self.sb.git(["config", "--unset-all", "remote.origin.url"], self.repo)
                tl.append(config, '[remote "origin"]\n\turl = ' + text + "\n")
                shown = self.sb.git(["config", "--get", "remote.origin.url"], self.repo, plain=True).stdout
                self.assertTrue(git_ro.has_control_characters(shown.rstrip("\n")), repr(shown))
                result = git_ro.run("remote_url", cwd=self.repo, deps=deps)
                self.assertEqual((result.kind, result.out), (git_ro.CONTROL_CHARACTERS, ""))

    def test_ld107_ignored_paths_with_real_git(self):
        # LD-107 の (1): 無視の判定は与えたパスの規則だけを引き、入力の綴り（頭の ./ を含む）のまま無視されるものを返す。魔法に見える
        # 綴りも頭の ./ で字句どおり。入力が無ければ終了 1 で空。索引を読まない（追跡の a.txt も規則だけで決まる）
        deps = self.sb.deps()
        stdin = b"".join(name + bytes([0]) for name in (b"./x.log", b"./a.txt", b"./:(glob)y.log", b"./sub/z.log"))
        result = git_ro.run("ignored_paths", cwd=self.repo, deps=deps, stdin=stdin)
        self.assertEqual((result.kind, result.code), (git_ro.OK, 0), result.err)
        self.assertEqual(result.data, b"./x.log" + bytes([0]) + b"./:(glob)y.log" + bytes([0]) + b"./sub/z.log" + bytes([0]))
        result = git_ro.run("ignored_paths", cwd=self.repo, deps=deps)
        self.assertEqual((result.kind, result.code, result.out), (git_ro.OK, 1, ""))

    def test_git_path_inside_cwd_is_not_used(self):
        fake_dir = os.path.join(self.repo, "bin")
        name = "git.exe" if os.name == "nt" else "git"
        tl.write(os.path.join(fake_dir, name), "not a real git\n")
        os.chmod(os.path.join(fake_dir, name), 0o755)
        env = dict(self.sb.env, PATH=fake_dir)
        result = git_ro.run("toplevel", cwd=self.repo, deps=self.sb.deps(env=env))
        self.assertEqual(result.kind, git_ro.UNSAFE_GIT_PATH)

    def test_git_missing(self):
        env = dict(self.sb.env, PATH="")
        result = git_ro.run("toplevel", cwd=self.repo, deps=self.sb.deps(env=env))
        self.assertEqual(result.kind, git_ro.GIT_MISSING)

    def test_inv43_safe_directory_is_not_overridden(self):
        deps = self.sb.deps(git=self.sb.runner({"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}))
        for call_id in ("toplevel", "index_entries", "check_ignore"):
            with self.subTest(id=call_id):
                params = (git_ro.PROBE_RELPATH,) if call_id == "check_ignore" else ()
                self.assertEqual(git_ro.run(call_id, params, cwd=self.repo, deps=deps).kind, git_ro.UNSAFE_REPOSITORY)
        for flag in ("safe.directory",):
            self.assertFalse(any(flag in arg for arg in git_ro.build_argv(git_ro.CALLS["toplevel"])))

    def test_not_a_repository(self):
        plain = self.sb.path("plain")
        os.makedirs(plain)
        result = git_ro.run("toplevel", cwd=plain, deps=self.sb.deps(git=self.sb.runner()))
        self.assertEqual(result.kind, git_ro.NOT_REPOSITORY)


class SpawnLimits(unittest.TestCase):
    """実行器の時間と出力の上限（git の代わりに venv の python を起動して確かめる）"""

    PRELUDE = "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8'); "

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def test_timeout(self):
        code = self.PRELUDE + "import time; time.sleep(30)"
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env), timeout_s=1)
        self.assertEqual(raw.kind, git_ro.TIMEOUT)

    def test_output_limit(self):
        code = self.PRELUDE + "sys.stdout.write('x' * 300000)"
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env), out_limit=1000)
        self.assertEqual(raw.kind, git_ro.OUTPUT_LIMIT)
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env))
        self.assertEqual((raw.kind, len(raw.out)), (None, 300000))

    def test_exec_error(self):
        raw = git_ro._spawn(os.path.join(self.sb.root, "no-such-git"), ["--version"], self.sb.root, dict(self.sb.env))
        self.assertEqual(raw.kind, git_ro.EXEC_ERROR)

    def test_output_keeps_line_ends(self):
        # LD-106 の (1): 出力はバイト列で受け、改行を変えずに UTF-8 で解く（単独の CR・CRLF が LF にならない）。out は不正な
        # バイトを置き換え、data は受けたバイト列のまま（設定の読み取りは strict_text で厳しく解く）。多バイトの文字は塊の境目で
        # 分かれても崩れない
        code = self.PRELUDE + ("sys.stdout.buffer.write(b'a' + bytes([13]) + b'b' + bytes([13, 10]) + b'c' + bytes([10]) + "
                               "bytes([0xe3, 0x81, 0x82]) * 30000 + bytes([0xff]))")
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env))
        self.assertEqual(raw.kind, None, raw.err)
        expected = b"a\rb\r\nc\n" + bytes([0xE3, 0x81, 0x82]) * 30000 + bytes([0xFF])
        self.assertEqual(raw.data, expected)
        self.assertEqual(raw.out, "a\rb\r\nc\n" + chr(0x3042) * 30000 + chr(0xFFFD))
        self.assertIsNone(git_ro.strict_text(raw))
        # 標準エラーも改行を変えない
        code = self.PRELUDE + "sys.stderr.buffer.write(b'x' + bytes([13]) + b'y')"
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env))
        self.assertEqual((raw.err, raw.data, git_ro.strict_text(raw)), ("x\ry", b"", ""))

    def test_ld107_stdin_is_written_and_closed(self):
        # 標準入力のバイト列は別の thread で書いて閉じる（読み手と同時に動くので、大きな入力と出力でも詰まらない）
        data = bytes(range(256)) * 12000
        code = self.PRELUDE + "sys.stdout.buffer.write(sys.stdin.buffer.read())"
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env), stdin=data)
        self.assertEqual((raw.kind, raw.code, raw.data == data), (None, 0, True), raw.err)
        # 標準入力を渡さないときは、読むと空（何も渡さない）
        code = self.PRELUDE + "sys.stdout.write(str(len(sys.stdin.buffer.read())))"
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env))
        self.assertEqual((raw.kind, raw.out), (None, "0"))
        # 子が読まずに終わっても、書き手は止まり、結果は子の終了のまま
        code = self.PRELUDE + "sys.exit(3)"
        raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], self.sb.root, dict(self.sb.env), stdin=b"x" * (8 * 1024 * 1024))
        self.assertEqual((raw.kind, raw.code), (None, 3))

    def test_ld107_reader_still_running_is_timeout(self):
        # LD-107 の (3)・LD-108 の (7): 子が終わっても、出力の管を持ち続ける子の子がいると読み手が終わらない。待っても終わらなければ、
        # 途中までの出力を使わずに TIMEOUT にし、管を閉じずに時間の内に戻る（閉じると、読み手が持つロックを待って、子の子が終わる
        # まで戻らない）。子の子は 6 秒で終わる。作業フォルダの外を cwd にして、一時フォルダの片付けを妨げない
        code = self.PRELUDE + ("import subprocess; sys.stdout.write('partial'); sys.stdout.flush(); "
                               "subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(6)'], stdout=sys.stdout)")
        outside = os.path.dirname(sys.executable)
        started = time.monotonic()
        with mock.patch.object(git_ro, "READER_JOIN_S", 0.5):
            raw = git_ro._spawn(sys.executable, ["-I", "-B", "-c", code], outside, dict(self.sb.env))
        elapsed = time.monotonic() - started
        self.assertEqual((raw.kind, raw.code, raw.out, raw.data), (git_ro.TIMEOUT, 0, "", b""))
        self.assertLess(elapsed, 4.0)
        time.sleep(max(0.0, 6.5 - elapsed))


SIGNED_COMMIT = (
    "tree %s\nparent %s\nauthor t106 <t106@example.invalid> 1700000000 +0000\n"
    "committer t106 <t106@example.invalid> 1700000000 +0000\n"
    "gpgsig -----BEGIN PGP SIGNATURE-----\n \n iQEzBAABCAAdFiEE\n -----END PGP SIGNATURE-----\n\nsigned\n"
)


class Inv43Traps(unittest.TestCase):
    """対象の .git/config が仕掛けた実行の経路（fsmonitor・pager・外部 diff・textconv・filter・hook・署名・遅延取得）"""

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def _markers(self, names):
        mk = self.sb.path("markers")
        os.makedirs(mk)
        scripts = self.sb.path("scripts")
        made = {}
        for name in names:
            marker = os.path.join(mk, name + ".ran")
            made[name] = (tl.marker_script(os.path.join(scripts, name + ".sh"), marker), marker)
        return made

    def _trap_repo(self):
        sb = self.sb
        repo = sb.init_repo(sb.path("trap"), {"a.txt": "a\n", "b.dat": "data\n", "sub/c.txt": "c\n", ".gitattributes": "*.txt diff=tc\n*.dat filter=ev\n"})
        tl.write(os.path.join(repo, "a.txt"), "a changed\n")
        sb.git(["commit", "-q", "-am", "second"], repo)
        tree = sb.git(["rev-parse", "HEAD^{tree}"], repo).stdout.strip()
        head = sb.git(["rev-parse", "HEAD"], repo).stdout.strip()
        body_path = sb.path("signed-commit.txt")
        tl.write(body_path, SIGNED_COMMIT % (tree, head))
        signed = sb.git(["hash-object", "-t", "commit", "-w", body_path.replace("\\", "/")], repo).stdout.strip()
        sb.git(["update-ref", "refs/heads/signed", signed], repo)
        tl.write(os.path.join(repo, "a.txt"), "a changed again\n")
        traps = self._markers(("fsmonitor", "pager", "extdiff", "textconv", "filter", "gpg", "hook"))
        tl.append(
            os.path.join(repo, ".git", "config"),
            "[core]\n\tfsmonitor = %s\n\tpager = %s\n[pager]\n\tlog = %s\n\tstatus = %s\n[diff]\n\texternal = %s\n"
            '[diff "tc"]\n\ttextconv = %s\n[filter "ev"]\n\tclean = %s\n\tsmudge = cat\n[log]\n\tshowSignature = true\n'
            "[gpg]\n\tprogram = %s\n"
            % (traps["fsmonitor"][0], traps["pager"][0], traps["pager"][0], traps["pager"][0], traps["extdiff"][0],
               traps["textconv"][0], traps["filter"][0], traps["gpg"][0]),
        )
        hook = os.path.join(repo, ".git", "hooks", "post-index-change")
        tl.marker_script(hook, traps["hook"][1])
        for rel in ("b.dat", "sub/c.txt"):
            tl.shift_mtime(os.path.join(repo, *rel.split("/")))
        return repo, traps

    def _ran(self, traps):
        return sorted(name for name, (_, marker) in traps.items() if os.path.exists(marker))

    def test_inv43_fixed_flags_block_config_traps(self):
        repo, traps = self._trap_repo()
        head = self.sb.git(["rev-parse", "HEAD"], repo).stdout.strip()
        deps = self.sb.deps()
        for call_id, call in sorted(git_ro.CALLS.items()):
            git_ro.run(call_id, _params_for(call, head), cwd=repo, deps=deps)
        git_ro.check_excluded(repo, deps)
        record = tree_guard.take_snapshot(repo, deps=deps)
        self.assertEqual(record["status"], tree_guard.STATUS_OK)
        # 表の外の diff の機構を持つ命令も、組み立てたフラグ（--no-ext-diff・--no-textconv・--no-show-signature）で動かない
        env = git_ro.git_env(self.sb.env)
        for call in (git_ro.Call("p1", "log", ("-p", "-2")), git_ro.Call("p2", "log", ("-1", "--format=%H", "signed")),
                     git_ro.Call("p3", "diff-tree", ("-p", "HEAD~1", "HEAD"))):
            raw = git_ro._spawn(self.sb.git_exe, git_ro.build_argv(call), repo, env)
            self.assertEqual(raw.code, 0, raw.err)
        self.assertEqual(self._ran(traps), [])
        # 仕掛けが生きていること（同じ対象で、固定のフラグなしの git が実行してしまう）
        self.sb.git(["status", "--porcelain"], repo, check=False, plain=True)
        self.sb.git(["log", "-p", "-2"], repo, check=False, plain=True)
        self.sb.git(["log", "-1", "--format=%H", "signed"], repo, check=False, plain=True)
        self.sb.git(["diff"], repo, check=False, plain=True)
        self.assertEqual(self._ran(traps), ["extdiff", "filter", "fsmonitor", "gpg", "hook", "textconv"])

    def test_inv43_status_runs_filter_even_with_fixed_flags(self):
        # status を表に入れない理由（WORKTREE_CONTENT_COMMANDS）の確認
        repo, traps = self._trap_repo()
        argv = git_ro.build_argv(git_ro.Call("probe", "status", ("--porcelain=v2", "-z")))
        git_ro._spawn(self.sb.git_exe, argv, repo, git_ro.git_env(self.sb.env))
        self.assertEqual(self._ran(traps), ["filter"])

class LazyFetch(unittest.TestCase):
    """LD-53: 部分クローンの対象で、表の命令が遅延取得を起こさず、対象の uploadpack を実行しない"""

    PROTECTED = {"GIT_ALLOW_PROTOCOL": "none", "GIT_NO_LAZY_FETCH": "1"}

    def setUp(self):
        sb = self.sb = tl.Sandbox()
        self.src = sb.init_repo(sb.path("lazy-src"), {"old.txt": "old\n", "keep.txt": "keep\n"})
        tl.write(os.path.join(self.src, "old.txt"), "new\n")
        sb.git(["commit", "-q", "-am", "second"], self.src)
        sb.git(["config", "uploadpack.allowfilter", "true"], self.src)
        # 最初のコミットの old.txt の blob は、部分クローンの手元に無い（HEAD の取り出しでは取得されない）
        self.blob = sb.git(["rev-parse", "HEAD~1:old.txt"], self.src).stdout.strip()
        self.url = "file:///" + self.src.replace("\\", "/").lstrip("/")
        self.work = sb.path("lazy-work")
        os.makedirs(self.work)
        self.marker = sb.path("uploadpack.ran")

    def tearDown(self):
        self.sb.close()

    def _clone(self, name):
        sb = self.sb
        dst = os.path.join(self.work, name)
        sb.git(["clone", "-q", "--filter=blob:none", "--no-local", self.url, dst], self.work)
        sb.git(["config", "remote.origin.uploadpack", "echo ran > '%s'; git-upload-pack" % self.marker.replace("\\", "/")], dst)
        sb.git(["config", "protocol.file.allow", "always"], dst)
        # 行の前提: blob が手元に無い（確かめる側も取得しない環境で見る）
        missing = sb.git(["cat-file", "-e", self.blob], dst, check=False, extra_env=self.PROTECTED)
        self.assertNotEqual(missing.returncode, 0)
        self.assertFalse(os.path.exists(self.marker))
        return dst

    def _params(self, call):
        return [self.blob if kind == "rev" else self.blob[:8] if kind == "hex_prefix" else ".claude/.local/" for kind, _ in call.params]

    def test_ld53_git_env_has_fixed_values(self):
        env = git_ro.git_env(dict(self.sb.env, GIT_DIR="x", GIT_ALLOW_PROTOCOL="file", GIT_NO_LAZY_FETCH="0"))
        for name, value in git_ro.FIXED_ENV:
            self.assertEqual(env[name], value, name)
        self.assertNotIn("GIT_DIR", env)

    def _refused(self, result):
        # LD-106 の (3): 部分 clone の対象では、git_ro は git を呼ばない（細目 partial_clone）
        self.assertEqual((result.kind, result.detail, result.code), (git_ro.METADATA_LINK, git_ro.DETAIL_PARTIAL_CLONE, None))

    def _spawn_call(self, dst, call):
        """git_ro の確かめを通さずに、固定のフラグと環境（git_env）の git で表の命令を直接動かす（多層の備えの確かめ）"""
        env = git_ro.git_env(self.sb.env, ceiling=git_ro.ceiling_for(dst))
        return git_ro._spawn(self.sb.git_exe, git_ro.build_argv(call, self._params(call)), dst, env)

    def test_ld53_lazy_fetch_rows(self):
        # LD-106 の (3) の後: call・all_calls・check_excluded の行は git_ro が git を呼ばないことも、snapshot の行は検査不能に
        # なることも確かめる（前の期待〔snapshot は ok〕は (3) と合わない）。spawn・spawn_all の行は、git が呼ばれても決まった
        # 環境（GIT_ALLOW_PROTOCOL=none など）で遅延取得が動かないこと（LD-53 の備え）を確かめる
        for row in tl.load_table("ac55_git_lazy_fetch.json"):
            with self.subTest(id=row["id"]):
                dst = self._clone(row["id"])
                given = row["input"]
                deps = self.sb.deps()
                if given["run"] == "call":
                    call = git_ro.CALLS[given["call"]]
                    self._refused(git_ro.run(call.call_id, self._params(call), cwd=dst, deps=deps))
                elif given["run"] == "all_calls":
                    for call_id, call in sorted(git_ro.CALLS.items()):
                        self._refused(git_ro.run(call_id, self._params(call), cwd=dst, deps=deps))
                elif given["run"] == "snapshot":
                    record = tree_guard.take_snapshot(dst, deps=deps)
                    self.assertEqual(record["status"], row["expect"]["status"], record["reasons"])
                elif given["run"] == "check_excluded":
                    detail = git_ro.exclusion_detail(dst, deps)
                    self.assertEqual((detail["state"], detail["reason"], detail["detail"]),
                                     (paths.UNKNOWN, git_ro.METADATA_LINK, git_ro.DETAIL_PARTIAL_CLONE))
                elif given["run"] == "spawn":
                    self._spawn_call(dst, git_ro.CALLS[given["call"]])
                elif given["run"] == "spawn_all":
                    for _call_id, call in sorted(git_ro.CALLS.items()):
                        self._spawn_call(dst, call)
                else:
                    args = [arg.replace("<blob>", self.blob) for arg in given["args"]]
                    self.sb.git(args, dst, check=False, plain=True)
                self.assertEqual(os.path.exists(self.marker), row["expect"]["uploadpack_ran"])
                if os.path.exists(self.marker):
                    os.remove(self.marker)


class Exclusion(unittest.TestCase):
    """4.2 の 5（AC-03 の除外の行）。グローバルの除外は数えない（LD-39）"""

    def setUp(self):
        self.sb = tl.Sandbox()

    def tearDown(self):
        self.sb.close()

    def _build(self, row_id, given):
        sb = self.sb
        root = sb.path(row_id)
        if given.get("no_repo"):
            os.makedirs(root)
            return root
        files = {"a.txt": "a\n"}
        if "gitignore" in given:
            files[".gitignore"] = given["gitignore"]
        files.update(given.get("files", {}))
        sb.init_repo(root, files)
        if "info_exclude" in given:
            tl.write(os.path.join(root, ".git", "info", "exclude"), given["info_exclude"])
        if "tracked" in given:
            tl.write(os.path.join(root, *given["tracked"].split("/")), "kept\n")
            sb.git(["add", "-f", given["tracked"]], root)
            sb.git(["commit", "-q", "-m", "tracked"], root)
        if "global_excludes" in given:
            excludes = os.path.join(sb.home, "global-excludes")
            tl.write(excludes, given["global_excludes"])
            tl.write(os.path.join(sb.home, ".gitconfig"), "[core]\n\texcludesFile = %s\n" % excludes.replace("\\", "/"))
        if given.get("worktree"):
            wt = sb.path(row_id + "-wt")
            sb.git(["worktree", "add", "-q", "-b", "wt-" + row_id, wt], root)
            return wt
        return root

    def test_output_exclusion_rows(self):
        """成果物の置き場所（.agent/.local の下）の除外の確認（output_exclusion）は、保存先の確認と同じ規則で判定する。表の
        .claude の綴りを .agent に置き換えて使う"""
        text = json.dumps(tl.load_table("ac03_git_exclusion.json"), ensure_ascii=False).replace(".claude/", ".agent/")
        # 登録済みのファイルは、本プラグインの置き場所の中のものだけを数える（ほかの .agent/.local のファイルは数えない）
        rows = json.loads(text.replace(".agent/.local/keep.txt", ".agent/.local/plugins/anaguma/app/keep.txt"))

        def check(target, deps, files=()):
            return git_ro.output_exclusion(target, files, deps)

        self._check_rows(rows, check)
        # 保存先（.claude/.local）だけを除外しているリポジトリでは、成果物の置き場所は除外されていない
        target = self._build("only-state", {"gitignore": ".claude/.local/\n"})
        self.assertEqual(check(target, self.sb.deps())["state"], paths.NOT_EXCLUDED)
        target = self._build("other-tracked", {"gitignore": ".agent/.local/\n", "tracked": ".agent/.local/keep.txt"})
        self.assertEqual(check(target, self.sb.deps())["state"], paths.EXCLUDED)

    def test_output_exclusion_checks_every_file(self):
        """対象の .gitignore は信用しない: 印の名前だけを無視する書き方・置き場所の中を戻す書き方でも、除外済みと答えない。追跡済みは、
        大文字小文字の違う綴りも数える（区別しない OS）"""
        own = ".agent/.local/plugins/anaguma/"
        files = [own + "app/20261224_reports/detail.md", own + "app/consents/consent.json"]
        for name, ignore, state, reason in (
            ("probe-only", ".bb-probe\n", paths.NOT_EXCLUDED, "not_ignored"),
            ("reopened", own + "*\n!" + own + "app/\n", paths.NOT_EXCLUDED, "not_ignored"),
            ("one-file", "/.agent/.local/plugins/anaguma/*\n!/.agent/.local/plugins/anaguma/app\n/.agent/.local/plugins/anaguma/app/consents\n", paths.NOT_EXCLUDED, "not_ignored"),
            ("all", "/.agent/.local/\n", paths.EXCLUDED, "excluded"),
        ):
            with self.subTest(case=name):
                target = self._build("every-" + name, {"gitignore": ignore})
                detail = git_ro.output_exclusion(target, files, self.sb.deps())
                self.assertEqual((detail["state"], detail["reason"]), (state, reason))
        target = self._build("every-case", {"gitignore": ".agent/.local/\n", "tracked": ".Agent/.local/plugins/anaguma/app/x.md"})
        expected = paths.NOT_EXCLUDED if os.name == "nt" or sys.platform == "darwin" else paths.EXCLUDED
        self.assertEqual(git_ro.output_exclusion(target, files, self.sb.deps())["state"], expected)

    def test_ac03_exclusion_rows(self):
        self._check_rows(tl.load_table("ac03_git_exclusion.json"), git_ro.exclusion_detail, git_ro.check_excluded)

    def _check_rows(self, rows, detail_of, state_of=None):
        for row in rows:
            with self.subTest(id=row["id"]):
                given = row["input"]
                target = self._build(row["id"], given)
                if given.get("unsafe"):
                    deps = self.sb.deps(git=self.sb.runner({"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}))
                elif given.get("no_repo"):
                    deps = self.sb.deps(git=self.sb.runner())
                elif given.get("path_empty"):
                    deps = self.sb.deps(env=dict(self.sb.env, PATH=""))
                else:
                    deps = self.sb.deps()
                try:
                    detail = detail_of(target, deps)
                    state = state_of(target, deps) if state_of else detail["state"]
                finally:
                    gitconfig = os.path.join(self.sb.home, ".gitconfig")
                    if os.path.exists(gitconfig):
                        os.remove(gitconfig)
                self.assertEqual(detail["state"], getattr(paths, row["expect"]["state"].upper()))
                self.assertEqual(state, detail["state"])
                self.assertEqual(detail["reason"], row["expect"]["reason"])
                if "source" in row["expect"]:
                    self.assertEqual(detail["source"], row["expect"]["source"])
