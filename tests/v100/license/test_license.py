"""mit-license-toolkit の同梱スクリプトの試験。標準ライブラリだけで動く。

    <作業用の仮想環境の python> -I -B tests/v100/license/test_license.py

期待値は、ライセンスの方針（references/policies/license-policy.md）と、構造規約の 3 節による。
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True

REPO = Path(__file__).resolve().parents[3]
CORE = REPO / "sources" / "extension-toolkit" / "core"
SKILL = CORE / "skills" / "mit-license-toolkit"
SCRIPTS = SKILL / "scripts" / "license"
MIT = (SKILL / "references" / "template" / "LICENSE").read_text(encoding="utf-8")
BOM = b"\xef\xbb\xbf"


def license_text(year="2026", holder="確認用"):
    return MIT.replace("{year}", year).replace("{copyright_holder}", holder)


def standard(**extra):
    return {"$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json", "name": "sample", "version": "0.1.0", **extra}


class Case(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="v100 ライセンス-")).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)

    # --- 検体 ---

    def put(self, path, content):
        full = self.base / path
        full.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, dict):
            content = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
        full.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return full

    def source(self, manifest=None, license_=None):
        """新構成の正本。"""
        self.put("sources/sample/targets.json", {"formatVersion": 1, "name": "sample"})
        self.put("sources/sample/core/plugin.json", manifest or standard())
        if license_ is not None:
            self.put("sources/sample/core/LICENSE", license_)
        return self.base / "sources" / "sample"

    def ready(self, **values):
        """そのまま検証に合格する正本。"""
        return self.source(standard(author={"name": "作者"}, license="MIT"), license_text(**values))

    def legacy(self, hosts=("claude", "codex"), end="\r\n"):
        for host in hosts:
            self.put(f"plugins/sample/.{host}-plugin/plugin.json", json.dumps({"name": "sample", "license": "Other"}) + end)
        return self.base / "plugins" / "sample"

    def store(self, *entries, **edition):
        return self.put("license-info.json", {**(edition or {"formatVersion": 1, "version": 1}), "licenses": list(entries)})

    @staticmethod
    def entry(**changes):
        return {"id": "acme", "type": "MIT", "copyright_year": "2025", "copyright_holder": "Acme 社", "author": "Acme", **changes}

    # --- 呼び出し ---

    def run_script(self, name, *args, scripts=SCRIPTS, flags=("-I", "-B"), cwd=None):
        return subprocess.run([sys.executable, *flags, str(scripts / f"{name}_license.py"), *map(str, args)], cwd=cwd or self.base,
                              capture_output=True, encoding="utf-8", timeout=60, check=False)

    def apply(self, target, *args, **options):
        done = self.run_script("apply", target, *args, **options)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def refuse(self, target, *args, says):
        done = self.run_script("apply", target, *args)
        self.assertEqual((done.returncode, done.stdout), (1, ""), done.stderr)
        self.assertIn(says, done.stderr)

    def verify(self, target, code, *args, says=""):
        done = self.run_script("verify", target, *args)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertIn(says, done.stdout + done.stderr)
        self.assertTrue((done.stdout if code == 0 else done.stderr).strip())

    def everything(self):
        return {path.relative_to(self.base).as_posix(): path.read_bytes() for path in self.base.rglob("*") if path.is_file()}


VALUES = ("--year", "2026", "--holder", "確認用")


class Apply(Case):
    def test_source_preview_then_apply(self):
        """新構成: プレビューは何も書かない。digest を渡すと LICENSE と plugin.json を書き、もう一度では何も変わらない"""
        target = self.source()
        before = self.everything()
        shown = self.apply(target, *VALUES, "--author", "作者")
        self.assertEqual((shown["preview"], shown["layout"], shown["changes"]), (True, "source", ["LICENSE", "plugin.json"]))
        self.assertEqual(shown["license"], {"year": "2026", "holder": "確認用"})
        self.assertEqual(self.everything(), before)
        done = self.apply(target, *VALUES, "--author", "作者", "--apply", shown["digest"])
        self.assertEqual((done["preview"], done["changes"]), (False, ["LICENSE", "plugin.json"]))
        self.assertEqual((target / "core/LICENSE").read_bytes(), license_text().encode("utf-8"))
        manifest = json.loads((target / "core/plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest, standard(license="MIT", author={"name": "作者"}))
        self.assertEqual(self.apply(target, *VALUES)["changes"], [])
        self.assertEqual(sorted(path.name for path in (target / "core").iterdir()), ["LICENSE", "plugin.json"])
        self.verify(target, 0, says="[PASS]")
        self.verify(target / "core", 0)

    def test_source_is_normalized(self):
        """新構成: BOM と CRLF の付いた LICENSE は、BOM なしと LF にそろえる"""
        target = self.source(standard(license="MIT"), BOM + license_text().replace("\n", "\r\n").encode("utf-8"))
        shown = self.apply(target, *VALUES)
        self.assertEqual(shown["changes"], ["LICENSE"])
        self.apply(target, *VALUES, "--apply", shown["digest"])
        self.assertEqual((target / "core/LICENSE").read_bytes(), license_text().encode("utf-8"))

    def test_author_is_kept(self):
        """既にある作者名は変えない"""
        target = self.source(standard(license="MIT", author={"name": "元の作者"}), license_text())
        self.assertEqual(self.apply(target, *VALUES, "--author", "別の作者")["changes"], [])

    def test_legacy(self):
        """旧構成: 片方だけでも両方でも、ある manifest だけを変え、元の改行と BOM を保つ"""
        for hosts in (("claude",), ("codex",), ("claude", "codex")):
            with self.subTest(hosts=hosts):
                shutil.rmtree(self.base / "plugins", ignore_errors=True)
                target = self.legacy(hosts)
                self.put("plugins/sample/LICENSE", BOM + b"old\r\n")
                files = [f".{host}-plugin/plugin.json" for host in hosts]
                shown = self.apply(target, *VALUES)
                self.assertEqual((shown["layout"], shown["changes"]), ("legacy", ["LICENSE", *files]))
                self.apply(target, *VALUES, "--apply", shown["digest"])
                self.assertEqual((target / "LICENSE").read_bytes(), BOM + license_text().replace("\n", "\r\n").encode("utf-8"))
                for path in files:
                    self.assertEqual(json.loads((target / path).read_text(encoding="utf-8"))["license"], "MIT")
                    self.assertIn(b"\r\n", (target / path).read_bytes())
                self.assertEqual(len([path for path in target.rglob("plugin.json")]), len(hosts))
                self.verify(target, 0)

    def test_stale_preview(self):
        """プレビューの後に対象が変わったら、何も書かない"""
        target = self.legacy()
        shown = self.apply(target, *VALUES)
        self.put("plugins/sample/.codex-plugin/plugin.json", {"name": "sample", "license": "Changed"})
        before = self.everything()
        self.refuse(target, *VALUES, "--apply", shown["digest"], says="プレビューからやり直す")
        self.refuse(target, "--year", "2027", "--holder", "確認用", "--apply", self.apply(target, *VALUES)["digest"], says="プレビュー")
        self.assertEqual(self.everything(), before)

    def test_generated_and_frozen(self):
        """生成した配布物と、取り込み済みの旧構成には書かない"""
        self.put("distributions/codex/sample/plugin.json", standard())
        self.put("distributions/claude-code/sample/.claude-plugin/plugin.json", {"name": "sample"})
        self.refuse(self.base / "distributions/codex/sample", *VALUES, says="sources/sample/core")
        self.refuse(self.base / "distributions/claude-code/sample", *VALUES, says="sources/sample/core")
        target = self.legacy()
        self.apply(target, *VALUES)
        self.source()
        self.refuse(target, *VALUES, says="凍結")

    def test_wrong_target(self):
        """manifest の無い場所、新旧の混在、名前の食い違い、リンクを通る経路を断る"""
        (self.base / "empty").mkdir()
        self.refuse(self.base / "empty", *VALUES, says="plugin.json が無い")
        self.refuse(self.base / "none", *VALUES, says="ディレクトリが無い")
        mixed = self.legacy()
        self.put("plugins/sample/plugin.json", standard())
        self.refuse(mixed, *VALUES, says="両方ある")
        self.put("plugins/other/.claude-plugin/plugin.json", {"name": "other"})
        self.put("plugins/other/.codex-plugin/plugin.json", {"name": "another"})
        self.refuse(self.base / "plugins/other", *VALUES, says="一致しない")
        self.source()
        link = self.base / "link"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.base / "sources"), str(link))
        else:
            link.symlink_to(self.base / "sources", target_is_directory=True)
        self.refuse(link / "sample", *VALUES, says="別の綴り")

    def test_wrong_values(self):
        """年の書式、空の値、波括弧と改行を断る。著作権者は推測しない"""
        target = self.source()
        self.refuse(target, "--year", "26", "--holder", "確認用", says="4 桁")
        self.refuse(target, "--year", "2024, 2026", "--holder", "確認用", says="4 桁")
        self.refuse(target, "--year", "2026", "--holder", "{copyright_holder}", says="波括弧")
        self.refuse(target, "--year", "2026", "--holder", " ", says="空")
        self.refuse(target, *VALUES, "--author", "作者\n二行目", says="改行")
        self.refuse(target, "--year", "2026", says="--holder")
        self.assertFalse((target / "core/LICENSE").exists())
        self.apply(target, "--year", "2024-2026", "--holder", "確認用")

    def test_store(self):
        """保存済みの情報は、id が 1 件に決まるときだけ使う"""
        target = self.source()
        store = self.store(self.entry(), self.entry(id="twice"), self.entry(id="twice"), self.entry(id="other", type="Apache-2.0"))
        pick = lambda name: ("--info", store, "--license-id", name)
        shown = self.apply(target, *pick("acme"))
        self.assertEqual(shown["license"], {"year": "2025", "holder": "Acme 社"})
        self.apply(target, *pick("acme"), "--apply", shown["digest"])
        self.assertIn("Copyright (c) 2025 Acme 社\n", (target / "core/LICENSE").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((target / "core/plugin.json").read_text(encoding="utf-8"))["author"], {"name": "Acme"})
        before = self.everything()
        self.refuse(target, *pick("unknown"), says="登録されている id: acme、twice、twice、other")
        self.refuse(target, *pick("twice"), says="2 件")
        self.refuse(target, *pick("other"), says="MIT でない")
        self.refuse(target, *pick("acme"), "--year", "2026", says="--year と --holder を指定しない")
        self.refuse(target, "--info", store, says="両方を指定")
        self.refuse(target, "--info", self.base / "none.json", "--license-id", "acme", says="[FAIL]")
        self.assertEqual(self.everything(), before)
        for edition in ({"version": 2}, {"formatVersion": 2, "version": 1}, {"other": 1}):
            self.refuse(target, "--info", self.store(self.entry(), **edition), "--license-id", "acme", says="書式が違う")
        # 前の書式は version だけを持つ
        self.assertEqual(self.apply(target, "--info", self.store(self.entry(), version=1), "--license-id", "acme")["changes"], [])

    def test_leftover_lock(self):
        """前の適用の印が残っていれば、場所を知らせて止まる"""
        target = self.source()
        digest = self.apply(target, *VALUES)["digest"]
        (target / "core/.license.lock").mkdir()
        self.refuse(target, *VALUES, "--apply", digest, says=".license.lock")
        self.assertFalse((target / "core/LICENSE").exists())

    def test_rollback(self):
        """書いている途中で失敗したら、書いた分だけを戻し、一時ファイルと印を残さない"""
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.remove, str(SCRIPTS))
        spec = importlib.util.spec_from_file_location("apply_license_under_test", SCRIPTS / "apply_license.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for existing in (None, "old\n"):
            with self.subTest(existing=existing):
                target = self.source(license_=existing)
                if existing is None:
                    (target / "core/LICENSE").unlink(missing_ok=True)
                before = self.everything()
                place = module.locate(target)
                values = "2026", "確認用", None
                digest, changes = module.plan(place, *values)
                self.assertEqual(len(changes), 2)
                real, calls = os.replace, []

                def fail_second(source, destination):
                    calls.append(destination)
                    if len(calls) == 2:
                        raise PermissionError("途中の失敗")
                    real(source, destination)

                with mock.patch.object(module.os, "replace", fail_second), self.assertRaisesRegex(PermissionError, "途中の失敗"):
                    module.write(place, values, digest, changes)
                self.assertGreaterEqual(len(calls), 2)
                self.assertEqual(self.everything(), before)
                self.assertFalse((target / "core/.license.lock").exists())


class Verify(Case):
    def test_text(self):
        """本文と著作権の行"""
        target = self.ready()
        path = target / "core/LICENSE"
        self.verify(target, 0, says="2026、確認用")
        path.unlink()
        self.verify(target, 2)
        for code, text in ((3, license_text().replace("free of charge", "for a fee")), (3, "Apache License\n"), (3, b"\xff\xfe"),
                           (4, MIT), (4, license_text(year="26")), (4, license_text(holder="{copyright_holder}")),
                           (4, license_text().replace("Copyright (c) 2026 確認用\n", "")),
                           (4, license_text().replace("確認用\n", "確認用\nCopyright (c) 2020 もう一人\n"))):
            with self.subTest(code=code, text=text[:80]):
                self.put("sources/sample/core/LICENSE", text)
                self.verify(target, code)

    def test_manifest(self):
        """license と、manifest の有無"""
        target = self.ready()
        self.put("sources/sample/core/plugin.json", standard(license="Apache-2.0"))
        self.verify(target, 5)
        self.put("sources/sample/core/plugin.json", standard())
        self.verify(target, 5)
        self.put("sources/sample/core/plugin.json", "{")
        self.verify(target, 7)
        (target / "core/plugin.json").unlink()
        self.verify(target, 7)
        legacy = self.legacy()
        self.put("plugins/sample/LICENSE", license_text())
        self.put("plugins/sample/.claude-plugin/plugin.json", {"name": "sample", "license": "MIT"})
        self.verify(legacy, 5, says=".codex-plugin")

    def test_third_party(self):
        """第三者の資料は、台帳と本文の両方がそろい、互いに対応していること"""
        target = self.ready()
        notices = lambda text: self.put("sources/sample/core/THIRD_PARTY_NOTICES.md", text)
        notices("| 資料 | [Apache License 2.0](licenses/Apache-2.0.txt) |\n")
        self.verify(target, 8, says="本文が無い")
        self.put("sources/sample/core/licenses/Apache-2.0.txt", "Apache License\n")
        self.verify(target, 0)
        self.put("sources/sample/core/licenses/CC-BY-4.0.txt", "CC BY 4.0\n")
        self.verify(target, 8, says="licenses/CC-BY-4.0.txt")
        # URL の中の licenses/ は、同梱した本文の記載に数えない
        notices("[Apache License 2.0](licenses/Apache-2.0.txt)、`licenses/CC-BY-4.0.txt`。https://creativecommons.org/licenses/by/4.0/\n")
        self.verify(target, 0)
        notices("[Apache License 2.0](licenses/Apache-2.0.txt)、`licenses/CC-BY-4.0.txt`、`licenses/none.txt`\n")
        self.verify(target, 8, says="licenses/none.txt")
        (target / "core/THIRD_PARTY_NOTICES.md").unlink()
        self.verify(target, 8, says="THIRD_PARTY_NOTICES.md が無い")

    def test_outputs(self):
        """生成した配布物も照合する。旧構成では、第三者の資料の台帳を求めない"""
        for target, manifest in (("portable", "plugin.json"), ("codex", "plugin.json"), ("copilot", "plugin.json"), ("claude-code", ".claude-plugin/plugin.json")):
            folder = f"distributions/{target}/sample"
            self.put(f"{folder}/{manifest}", standard(license="MIT"))
            self.put(f"{folder}/LICENSE", license_text())
            self.verify(self.base / folder, 0)
            self.put(f"{folder}/licenses/Apache-2.0.txt", "Apache License\n")
            self.verify(self.base / folder, 8)
        legacy = self.base / "plugins/sample"
        self.put("plugins/sample/.codex-plugin/plugin.json", {"name": "sample", "license": "MIT"})
        self.put("plugins/sample/LICENSE", license_text())
        self.put("plugins/sample/THIRD_PARTY_NOTICES.md", "台帳だけ\n")
        self.verify(legacy, 0)

    def test_store(self):
        """保存済みの情報との照合"""
        target = self.ready(year="2025", holder="Acme 社")
        check = lambda code, *entries, name="acme": self.verify(target, code, "--info", self.store(*entries), "--license-id", name)
        check(0, self.entry(author="作者"))
        check(0, {key: value for key, value in self.entry().items() if key != "author"})
        check(9, self.entry(author="別の作者"))
        check(9, self.entry(author="作者", copyright_year="2026"))
        check(9, self.entry(author="作者", copyright_holder="Acme"))
        check(1, self.entry(), name="none")
        check(1, self.entry(), self.entry())
        self.verify(target, 1, "--info", self.base / "license-info.json")

    def test_arguments(self):
        """引数の誤りは 1。LICENSE が無いときの 2 と混ざらない"""
        done = self.run_script("verify")
        self.assertEqual(done.returncode, 1, done.stderr)


class Placement(Case):
    def test_copied_skill(self):
        """Skill のフォルダを別の場所へ写しても、雛形を見つける。導入先に __pycache__ を作らない"""
        copy = self.base / "配布物 1" / "skills" / "mit-license-toolkit"
        shutil.copytree(SKILL, copy, ignore=shutil.ignore_patterns("evals", "__pycache__"))
        scripts = copy / "scripts" / "license"
        target = self.source()
        options = {"scripts": scripts, "flags": (), "cwd": target}
        shown = self.apply("../../sources/sample", *VALUES, **options)
        self.apply("../../sources/sample", *VALUES, "--apply", shown["digest"], **options)
        done = self.run_script("verify", "core", **options)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([path for path in copy.rglob("__pycache__")], [])
        (copy / "references/template/LICENSE").unlink()
        self.assertEqual(self.run_script("verify", "core", **options).returncode, 6)

    def test_same_text(self):
        """標準文は 3 か所（検証の雛形、create の雛形、方針）で同じ"""
        self.assertEqual((CORE / "references/templates/plugin/LICENSE").read_text(encoding="utf-8"), MIT)
        self.assertIn(f"```text\n{MIT}```", (CORE / "references/policies/license-policy.md").read_text(encoding="utf-8"))

    def test_this_repository(self):
        """extension-toolkit の正本が合格する"""
        self.verify(CORE, 0, says="[PASS]")


if __name__ == "__main__":
    unittest.main(verbosity=2)
