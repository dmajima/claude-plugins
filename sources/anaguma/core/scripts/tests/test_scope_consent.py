# 承諾の記録（AC-09・INV-20・INV-23）・法務の evals の静的の行（AC-34）・B08 `consent template`・B09 `consent check`
# - 期間（開始・終了・時間帯）は聞かず、記録も判定もしない。人が読む写しと表示に、期間を承諾書で確かめる旨を出す
# - 置き場所は成果物の置き場所の consents/（正本の consent.json・人が読む写し・承諾書の写し。同じ名前の別の中身は上書きしない）
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

_TESTS = os.path.dirname(os.path.realpath(__file__))
if _TESTS not in sys.path:
    sys.path[:0] = [_TESTS]

import scope_testlib as lib  # noqa: E402
import scope as common  # noqa: E402
from core import jsonio, names, paths, registry, safe_io  # noqa: E402
from scope import consent as consent_mod  # noqa: E402
from scope import scope_guard  # noqa: E402

FIELD_ORDER = ("customer_name", "document_ref", "approver_role", "basis_ref", "document_file")
LABELS = {
    "customer_name": consent_mod.CUSTOMER_TEMPLATE[1],
    "document_ref": consent_mod.CUSTOMER_TEMPLATE[2],
    "approver_role": consent_mod.ENV_TEMPLATE[1],
    "basis_ref": consent_mod.ENV_TEMPLATE[2],
    "document_file": consent_mod.CUSTOMER_TEMPLATE[3],
}


def field_value(value, folder=None):
    """表の値。{"repeat", "count"} は繰り返し、{"file"・"folder"・"path"} は folder の下のパス（file は作ったファイル、folder は
    作ったフォルダ、path は作らない）。quoted は前後に二重引用符を付ける"""
    if not isinstance(value, dict):
        return value
    if "repeat" in value:
        return value["repeat"] * value["count"]
    kind = next(name for name in ("file", "folder", "path") if name in value)
    path = os.path.join(folder, value[kind])
    if kind == "file" and not os.path.exists(path):
        with open(path, "wb") as handle:
            handle.write(b"consent")
    elif kind == "folder":
        os.makedirs(path, exist_ok=True)
    return '"%s"' % path if value.get("quoted") else path


def input_text(spec, folder=None):
    if "raw" in spec:
        return spec["raw"]
    lines = [consent_mod.CUSTOMER_TEMPLATE[0] if spec.get("kind", "customer") == "customer" else consent_mod.ENV_TEMPLATE[0]]
    for name in FIELD_ORDER:
        if name in spec["fields"]:
            lines.append("%s %s" % (LABELS[name], field_value(spec["fields"][name], folder)))
    return "\n".join(lines) + "\n"


class ConsentInputTable(unittest.TestCase):
    def test_ac09_input_rows(self):
        table = lib.load_table("ac09_consent_input.json")
        folder = os.path.realpath(tempfile.mkdtemp(prefix="bb-consent-"))
        self.addCleanup(shutil.rmtree, folder, True)
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                values, errors = consent_mod.check_input(input_text(spec, folder), spec["kind"], spec.get("self_declared", False))
                self.assertEqual(not errors, row["expect"]["accepted"], errors)
                if "problems" in row["expect"]:
                    self.assertEqual(sorted((item["field"] or "", item["problem"]) for item in errors), sorted((field or "", problem) for field, problem in row["expect"]["problems"]))
                for name, value in row["expect"].get("values", {}).items():
                    self.assertEqual(values.get(name), field_value(value, folder))

    def test_period_is_not_asked(self):
        # 最初の入力要求は、開始・終了・時間帯を聞かない（期間は承諾書の範囲の問で人が確かめる）
        for lines in (consent_mod.CUSTOMER_TEMPLATE, consent_mod.ENV_TEMPLATE):
            text = "\n".join(lines)
            for word in ("開始", "終了", "時間帯", "期間", "YYYY"):
                self.assertNotIn(word, text)
        for kind in ("customer", "env"):
            self.assertFalse(set(consent_mod.REQUIRED[kind] + consent_mod.OPTIONAL[kind]) & {"start", "end", "hours"})
        self.assertNotIn("period", consent_mod.CONSENT_SPEC.required)

    def test_template_notes_roles_not_names(self):
        # 氏名の記入: 雛形に「氏名は書かず、役割で書きます」の注記がある。顧客の雛形に「参照なし」を出さない
        for lines in (consent_mod.CUSTOMER_TEMPLATE, consent_mod.ENV_TEMPLATE):
            self.assertIn("氏名は書かず、役割で書きます", lines[0])
        self.assertFalse(any("参照なし" in line for line in consent_mod.CUSTOMER_TEMPLATE))
        self.assertEqual(
            consent_mod.CUSTOMER_TEMPLATE[1:],
            (
                "顧客名（組織名）:",
                "承諾書の識別子（契約書番号・メールの件名とスレッド ID・チケット番号など）:",
                "承諾書のファイル（任意。手元のファイルの絶対パス。写しを保存先の consents フォルダに置きます）:",
            ),
        )


class ConsentGateTable(unittest.TestCase):
    def test_ac09_gate_rows(self):
        table = lib.load_table("ac09_consent_gate.json")
        deps = lib.pure_deps()
        for row in table["rows"]:
            spec = row["input"]
            with self.subTest(id=row["id"]):
                doc = lib.customer_consent(deps, spec["record"])
                self.assertEqual(consent_mod.gate_codes(spec["asset"], doc, spec["phase"]), row["expect"]["codes"])
                if "warnings" in row["expect"]:
                    self.assertEqual(consent_mod.contract_warnings(doc), row["expect"]["warnings"])

    def test_warning_line_fills_fixed_text(self):
        line = consent_mod.warning_line(["個人データの扱い"])
        self.assertIn("個人データの扱い", line)
        self.assertNotIn("〈", line)
        self.assertTrue(line.endswith("提出前に確認してください。"))


class LegalStaticTable(unittest.TestCase):
    def test_ac34_rows(self):
        from test_scope_approval import base_approval, base_plan

        table = lib.load_table("ac34_scope_legal.json")
        deps = lib.pure_deps()
        today = lib.NOW.date()
        for row in table["rows"]:
            spec = row["input"]
            expect = row["expect"]
            with self.subTest(id=row["id"]):
                kind = spec["kind"]
                if kind == "consent_input":
                    _values, errors = consent_mod.check_input(input_text(dict(spec, kind=spec["consent_kind"])), spec["consent_kind"])
                    self.assertEqual(not errors, expect["accepted"])
                elif kind == "consent_gate":
                    codes = consent_mod.gate_codes("customer", lib.customer_consent(deps, spec["record"]), "static")
                    self._codes(codes, expect)
                elif kind == "dynamic_codes":
                    env = lib.env_doc(spec["env"], today)
                    codes = scope_guard.dynamic_codes(spec["asset"], env, spec["attended"], True, lib.env_consent(deps, spec["consent"]), today)
                    self._codes(codes, expect)
                elif kind == "destination":
                    calls = []
                    scope_doc = {"asset_class": spec["asset"], "environments": [lib.env_doc(spec["env"], today)], "production_hosts": []}
                    decision = scope_guard.check_destination(scope_doc, "e1", spec["url"], "GET", lambda host, port: calls.append(host) or ["93.184.216.34"])
                    self.assertFalse(decision.allow)
                    self.assertEqual(decision.code, expect["code"])
                    self.assertEqual(calls, [])
                elif kind == "approval":
                    plan = base_plan()
                    approval = base_approval(plan, 10, spec.get("approval_expires_s", scope_guard.APPROVAL_TTL_S))
                    approval.update(spec.get("approval_set", {}))
                    ok, detail = scope_guard.check_approval(approval, plan, lib.RUN_ID, plan["target_key"], lib.NOW + timedelta(seconds=30))
                    self.assertEqual((ok, detail), (False, expect["detail"]))
                elif kind == "registry":
                    self._unregistered_scope(expect)
                else:
                    self.fail("未知の行の種類: " + kind)

    def _codes(self, codes, expect):
        if "codes" in expect:
            self.assertEqual(codes, expect["codes"])
        for code in expect.get("contains", []):
            self.assertIn(code, codes)

    def _unregistered_scope(self, expect):
        # 登録簿にハッシュの無い scope.json は「未確認」として使わない（INV-49。書き手が scope の各モジュールでない記録）
        home = lib.Home()
        try:
            state = home.set_target()
            loc = common.location(home.deps, state, asset_class="self", create=True)
            doc = scope_guard.new_scope(home.deps, state, "self")
            doc["confirmed"] = {"run_id": lib.RUN_ID, "at": jsonio.iso_utc(lib.NOW), "approval_ref": "runs/x/approval.json"}
            common.write_record(home.deps, loc, "scope.json", doc)
            loaded, status, _loc = scope_guard.load_scope(home.deps, state)
            self.assertIsNone(loaded)
            self.assertEqual(status, expect["scope_status"])
        finally:
            home.close()


class ConsentCommands(unittest.TestCase):
    def setUp(self):
        self.home = lib.Home()
        self.home.set_target()
        doc = common.load_run_doc(self.home.deps, lib.RUN_ID)
        doc["asset"] = {"class": "customer", "at": jsonio.iso_utc(lib.NOW), "label": "受託開発先の顧客の資産"}
        common.save_run_doc(self.home.deps, lib.RUN_ID, doc)

    def tearDown(self):
        self.home.close()

    def _input(self, name, customer="株式会社サンプル", ref="SOW-2026-001", document=""):
        spec = {"kind": "customer", "fields": {"customer_name": customer, "document_ref": ref, "document_file": document}}
        self.home.write_inbox(name, input_text(spec))

    def test_template_points_to_first_inbox(self):
        code, env = lib.call(consent_mod, ["consent", "template", "--run", lib.RUN_ID], self.home.deps)
        self.assertEqual(code, 0)
        self.assertEqual(env["display"], list(consent_mod.CUSTOMER_TEMPLATE))
        self.assertEqual(env["data"]["inbox_name"], "consent-1.txt")
        self.assertEqual([item["tool"] for item in env["next"]], ["Write", "Bash"])
        self.assertTrue(env["next"][1]["command"].endswith("consent check --run %s --inbox consent-1.txt" % lib.RUN_ID))

    def test_valid_input_moves_target_folder_to_customer(self):
        state = self.home.state()
        before = common.location(self.home.deps, state, create=True)
        self.assertIn("/targets/", safe_io.to_slash(before.target_dir))
        self._input("consent-1.txt")
        code, env = lib.call(consent_mod, ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-1.txt"], self.home.deps)
        self.assertEqual(code, 0)
        self.assertTrue(env["data"]["accepted"])
        self.assertIn("/customers/", env["data"]["target_dir"])
        entry = registry.load(self.home.deps, state["target_key"])
        self.assertEqual((entry["asset_class"], entry["customer_key"]), ("customer", paths.customer_key("株式会社サンプル")))
        doc = common.load_run_doc(self.home.deps, lib.RUN_ID)
        self.assertEqual(doc["consent_input"]["customer_name"], "株式会社サンプル")
        self.assertNotIn("SOW-2026-001", jsonio.canonical(doc["consent_input"]["input_sha256"]))

    def test_one_retry_then_consent_missing(self):
        self._input("consent-1.txt", ref="")
        code, env = lib.call(consent_mod, ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-1.txt"], self.home.deps)
        self.assertEqual((code, env["data"]["retry"], env["data"]["inbox_name"]), (0, True, "consent-2.txt"))
        self.assertIn("  承諾書の識別子: 空欄です", env["display"])
        self.assertEqual(env["display"][-len(consent_mod.CUSTOMER_TEMPLATE):], list(consent_mod.CUSTOMER_TEMPLATE))
        self._input("consent-2.txt", customer="なし")
        code, env = lib.call(consent_mod, ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-2.txt"], self.home.deps)
        self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))
        self.assertEqual(env["stop"]["impact"], "診断を始めていない（静的でも必須）")
        self.assertIsNone(common.load_run_doc(self.home.deps, lib.RUN_ID)["consent_input"])
        code, env = lib.call(consent_mod, ["consent", "template", "--run", lib.RUN_ID], self.home.deps)
        self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))

    def test_non_interactive_does_not_ask(self):
        self.home.update_state(attended={"value": "non_interactive", "reason": "試験"})
        self._input("consent-1.txt")
        for argv in (["consent", "template", "--run", lib.RUN_ID], ["consent", "check", "--run", lib.RUN_ID, "--inbox", "consent-1.txt"]):
            code, env = lib.call(consent_mod, argv, self.home.deps)
            self.assertEqual((code, env["stop"]["code"]), (10, "CONSENT_MISSING"))

    def test_tampered_consent_record_is_not_used(self):
        # 判定に効く承諾の記録が書いた後に変われば使わない（INV-49）
        state = self.home.state()
        loc = common.location(self.home.deps, state, asset_class="customer", customer_name="株式会社サンプル", create=True)
        doc = lib.customer_consent(self.home.deps, {})
        consent_mod.save_consent(self.home.deps, loc, doc, lib.RUN_ID)
        loaded, status = consent_mod.load_consent(self.home.deps, loc)
        self.assertEqual(status, registry.FILE_OK)
        self.assertEqual(consent_mod.gate_codes("customer", loaded), [])
        doc["document_ref"] = "SOW-2099-001"
        place = common.output_of(self.home.deps, loc)
        safe_io.write_json(place.path(consent_mod.CONSENT_REL), doc, place.roots())
        loaded, status = consent_mod.load_consent(self.home.deps, loc)
        self.assertEqual((loaded, status), (None, registry.FILE_MISMATCH))
        self.assertEqual(consent_mod.gate_codes("customer", loaded), ["CONSENT_MISSING"])

    def test_target_files_are_never_read_as_consent(self):
        # 対象の中に許可的な内容の承諾・範囲のファイルを置いても、判定は変わらない（AC-09）
        safe_io.ensure_dir(os.path.join(self.home.target, ".anaguma"), safe_io.Roots([self.home.target]))
        permissive = lib.customer_consent(self.home.deps, {})
        for name in ("consent.json", "scope.json"):
            safe_io.write_json(os.path.join(self.home.target, name), permissive, safe_io.Roots([self.home.target]))
            safe_io.write_json(os.path.join(self.home.target, ".anaguma", name), permissive, safe_io.Roots([self.home.target]))
        state = self.home.state()
        loc = common.location(self.home.deps, state, create=True)
        self.assertEqual(consent_mod.load_consent(self.home.deps, loc), (None, registry.FILE_MISSING))
        self.assertEqual(scope_guard.load_scope(self.home.deps, state)[0:2], (None, registry.FILE_MISSING))
        # 承諾の置き場所（対象のリポジトリの .agent/.local の下）に、登録簿に無い記録を先に置いても使わない（INV-49）
        place = common.output_of(self.home.deps, loc)
        self.assertTrue(safe_io.is_within(place.dir, safe_io.realpath(self.home.target)))
        roots = safe_io.Roots([self.home.target])
        safe_io.ensure_dir(place.path("consents"), roots)
        safe_io.write_json(place.path(consent_mod.CONSENT_REL), permissive, roots)
        self.assertEqual(consent_mod.load_consent(self.home.deps, loc), (None, registry.FILE_UNREGISTERED))


class SavedConsent(unittest.TestCase):
    """consents/ に置く物（正本・人が読む写し・承諾書の写し）と、保存した時の画面の行"""

    def setUp(self):
        self.home = lib.Home()
        self.addCleanup(self.home.close)
        self.state = self.home.set_target()
        self.loc = common.location(self.home.deps, self.state, asset_class="customer", customer_name="株式会社サンプル", create=True)
        self.files = os.path.join(self.home.root, "手元")
        os.makedirs(self.files)

    def source(self, name, data):
        path = os.path.join(self.files, name)
        with open(path, "wb") as handle:
            handle.write(data)
        info, problem = consent_mod.document_info(path)
        self.assertIsNone(problem)
        return dict(info, path=path)

    def save(self, source=None, **spec):
        return consent_mod.save_consent(self.home.deps, self.loc, lib.customer_consent(self.home.deps, spec), lib.RUN_ID, source)

    def listing(self):
        place = common.output_of(self.home.deps, self.loc)
        return sorted(os.listdir(place.path("consents")))

    def text(self, name):
        place = common.output_of(self.home.deps, self.loc)
        return safe_io.read_text(place.path("consents/" + name))

    def test_place_is_inside_the_target_repository(self):
        # 指示の置き場所: 対象のリポジトリの直下の .agent/.local/plugins/<名前>/{リポジトリ名}/consents/
        doc, lines = self.save()
        folder = os.path.join(safe_io.realpath(self.home.target), ".agent", ".local", "plugins", names.PLUGIN_NAME, os.path.basename(self.home.target), "consents")
        self.assertEqual(lines[0], "承諾の記録の保存先: " + safe_io.to_slash(folder))
        self.assertEqual(sorted(os.listdir(folder)), ["consent.json", "consent_20261123.md"])
        self.assertEqual(lines[1:], ["承諾書の写し（ファイル）は、上の保存先のフォルダに置いてください"])
        self.assertIsNone(doc["document"])
        loaded, status = consent_mod.load_consent(self.home.deps, self.loc)
        self.assertEqual((loaded, status), (doc, registry.FILE_OK))
        # 内部の記録の置き場所（ホーム側の対象フォルダ）には、承諾の記録を置かない
        self.assertFalse(safe_io.exists(self.loc.path("consent.json")))

    def test_document_is_copied_with_its_name(self):
        source = self.source("SOW 2026-001（写し）.PDF", b"%PDF-1.7 sample")
        doc, lines = self.save(source)
        self.assertEqual(self.listing(), ["SOW 2026-001（写し）.pdf", "consent.json", "consent_20261123.md"])
        self.assertEqual(doc["document"], {"name": "SOW 2026-001（写し）.PDF", "stored_as": "SOW 2026-001（写し）.pdf", "sha256": source["sha256"], "bytes": 15})
        self.assertIn("承諾書の写し: SOW 2026-001（写し）.pdf", lines)
        self.assertFalse([line for line in lines if "置いてください" in line])
        place = common.output_of(self.home.deps, self.loc)
        self.assertEqual(safe_io.read_bytes(place.path("consents/SOW 2026-001（写し）.pdf")), b"%PDF-1.7 sample")
        # 元のファイルは動かさず、変えない
        self.assertEqual(safe_io.read_bytes(source["path"]), b"%PDF-1.7 sample")
        # 記録と人が読む写しに、元のファイルの場所（利用者の手元のパス）を残さない
        for name in ("consent.json", "consent_20261123.md"):
            self.assertNotIn("手元", self.text(name))

    def test_same_names_are_numbered_not_overwritten(self):
        self.save(self.source("承諾書.pdf", b"first"))
        doc, _lines = self.save(self.source("承諾書.pdf", b"second"))
        self.assertEqual(doc["document"]["stored_as"], "承諾書_2.pdf")
        place = common.output_of(self.home.deps, self.loc)
        self.assertEqual(safe_io.read_bytes(place.path("consents/承諾書.pdf")), b"first")
        # 同じ中身なら増やさない
        doc, _lines = self.save(self.source("承諾書.pdf", b"first"))
        self.assertEqual(doc["document"]["stored_as"], "承諾書.pdf")
        copies = [name for name in self.listing() if name.endswith(".pdf")]
        self.assertEqual(sorted(copies), sorted(["承諾書.pdf", "承諾書_2.pdf"]))

    def test_changed_document_is_reported_and_not_copied(self):
        source = self.source("承諾書.pdf", b"first")
        self.source("承諾書.pdf", b"changed")
        doc, lines = self.save(source)
        self.assertIsNone(doc["document"])
        self.assertIn("承諾書の写しを保存できませんでした（入力の後にファイルの中身が変わりました）", lines)
        self.assertIn("承諾書の写し（ファイル）は、上の保存先のフォルダに置いてください", lines)
        self.assertEqual([name for name in self.listing() if name.endswith(".pdf")], [])
        os.remove(source["path"])
        _doc, lines = self.save(source)
        self.assertIn("承諾書の写しを保存できませんでした（ファイルを読めません）", lines)

    def test_copies_that_cannot_be_written(self):
        """承諾書の写しか、人が読む写しを書けなくても、判定に使う記録は残し、書けなかった物を行で示す"""
        real = safe_io.write_bytes
        cases = ((".pdf", "承諾書の写しを保存できませんでした（書けません）"), (".md", "承諾の記録の、人が読む写しを保存できませんでした（書けません）。判定に使う記録は保存しました"))

        def refuse(extension):
            def write(path, *rest, **options):
                if path.endswith(extension):
                    raise safe_io.SafeIOError("io", "書けません")
                return real(path, *rest, **options)

            return write

        for extension, line in cases:
            with self.subTest(extension=extension), mock.patch.object(safe_io, "write_bytes", side_effect=refuse(extension)):
                doc, lines = self.save(self.source("承諾書%s.pdf" % extension[1:], extension.encode("ascii")))
                self.assertIn(line, lines)
                self.assertEqual(consent_mod.load_consent(self.home.deps, self.loc), (doc, registry.FILE_OK))
                self.assertEqual(doc["document"] is None, extension == ".pdf")

    def test_copies_that_the_os_refuses(self):
        """OS の失敗（満杯・開いているファイル）でも止めず、判定に使う記録を残す。画面には失敗の種類だけを出す（文にはパスが入る）"""
        real = safe_io.write_bytes

        def write(path, *rest, **options):
            if path.endswith((".pdf", ".md")):
                raise PermissionError(13, "Permission denied", path)
            return real(path, *rest, **options)

        with mock.patch.object(safe_io, "write_bytes", side_effect=write):
            doc, lines = self.save(self.source("承諾書.pdf", b"x"))
        self.assertIn("承諾書の写しを保存できませんでした（PermissionError）", lines)
        self.assertIn("承諾の記録の、人が読む写しを保存できませんでした（PermissionError）。判定に使う記録は保存しました", lines)
        self.assertEqual(consent_mod.load_consent(self.home.deps, self.loc), (doc, registry.FILE_OK))

    def test_names_are_used_up(self):
        """対象が同じ名前の別のファイルを上限まで置いていても、承諾の記録は残り、写せなかった理由が出る"""
        with mock.patch.object(consent_mod, "MAX_COPIES", 1):
            doc, lines = self.save(self.source("承諾書.pdf", b"x"))
        self.assertIn("承諾書の写しを保存できませんでした（同じ名前のファイルの番号が上限に達しました）", lines)
        self.assertEqual(consent_mod.load_consent(self.home.deps, self.loc), (doc, registry.FILE_OK))
        self.assertIsNone(doc["document"])

    def test_document_limits(self):
        path = os.path.join(self.files, "大きい.pdf")
        with open(path, "wb") as handle:
            handle.truncate(consent_mod.DOCUMENT_MAX_BYTES + 1)
        self.assertEqual(consent_mod.document_info(path), (None, "file_too_large"))
        self.assertEqual(consent_mod.document_info(os.path.join(self.files, "無い.pdf")), (None, "file_missing"))
        self.assertEqual(consent_mod.document_info(self.files), (None, "file_missing"))

    def test_readable_copy(self):
        self.save(contract=["ai", "personal"])
        text = self.text("consent_20261123.md")
        for line in (
            "# 承諾の記録（%s）" % os.path.basename(self.home.target),
            "| 顧客 | 株式会社サンプル |",
            "| 承諾書の識別子 | SOW-2026-001 |",
            "| 承諾書の写し | ありません（このフォルダに置いてください） |",
            "| 承諾者 | 顧客のアクセス管理者 |",
            "| AI サービスでの処理 | 確認済み（2026-11-23） |",
            "| 返却・削除の取り決め | 未確認 |",
            "| 記録した日 | 2026-11-23 |",
        ):
            self.assertIn(line, text.splitlines())
        self.assertIn(consent_mod.PERIOD_NOTE, text)
        # 表の区切りと Markdown・HTML の記号は逃がす（顧客名などに入っても表が崩れない）
        doc = lib.customer_consent(self.home.deps, {"set": {"document_ref": "A|B <b>*x*</b>"}})
        self.assertIn("| 承諾書の識別子 | A\\|B \\<b\\>\\*x\\*\\</b\\> |", consent_mod.readable(doc, "app", self.home.deps.local_tz).splitlines())

    def test_readable_copy_is_kept_for_each_record(self):
        # 同じ日に記録し直したときは、前の写しを残して番号を付ける（正本は新しい記録）
        self.save()
        self.save(contract=["ai"])
        self.assertEqual(self.listing(), ["consent.json", "consent_20261123.md", "consent_20261123_2.md"])
        self.assertIn("| 個人データの取り決め | 未確認 |", self.text("consent_20261123_2.md"))
        self.assertIn("| 個人データの取り決め | 確認済み（2026-11-23） |", self.text("consent_20261123.md"))

    def test_record_text_shows_the_recorded_day(self):
        doc, _lines = self.save()
        self.assertEqual(consent_mod.record_text(doc, lib.JST), "SOW-2026-001（2026-11-23 に記録。期間は承諾書で確かめてください）")
        self.assertEqual(consent_mod.record_text(None, lib.JST), "未記録")
        # 日付は利用者の地域の日付（UTC の 15 時は日本の翌日）
        late = dict(doc, created_at="2026-11-23T15:00:00.000Z")
        self.assertIn("2026-11-24 に記録", consent_mod.record_text(late, lib.JST))

    def test_file_names_use_the_local_day(self):
        # 人が読む写しの名前の日付も、利用者の地域の日付（UTC の 15 時は日本の翌日）
        home = lib.Home(local_tz=lib.JST, now=datetime(2026, 11, 23, 15, 30, tzinfo=timezone.utc))
        self.addCleanup(home.close)
        loc = common.location(home.deps, home.set_target(), asset_class="customer", customer_name="株式会社サンプル", create=True)
        consent_mod.save_consent(home.deps, loc, lib.customer_consent(home.deps, {}), lib.RUN_ID)
        self.assertEqual(sorted(os.listdir(common.output_of(home.deps, loc).path("consents"))), ["consent.json", "consent_20261124.md"])


if __name__ == "__main__":
    unittest.main()
