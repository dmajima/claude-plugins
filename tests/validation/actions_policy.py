"""Regression checks for the public-only GitHub Actions workflow."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import re
import textwrap
import unittest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
PUBLIC = "github.event.repository.visibility == 'public'"
# The tests of the previous structure. main still develops it. The restructuring branch holds a copy, which the job
# "packages" compares with the imported one, so its pull requests do not repeat them.
FORMER = PUBLIC + " && github.base_ref != 'restructure/agent-plugins-v1'"
ALWAYS = {"packages", "native", "plugins", "native-next"}
PARTS = ["anaguma", "investigation", "project-harness-1", "project-harness-2", "others"]


def text(block):
    """The value of a literal block in the workflow."""
    return textwrap.dedent(block.lstrip("\n").rstrip(" "))


class ActionsPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # BaseLoader keeps 'on' as a string even with YAML 1.1 parsers.
        cls.workflow = yaml.load((WORKFLOWS / "plugin-checks.yml").read_text(encoding="utf-8"),
                                 Loader=yaml.BaseLoader)

    def test_public_standard_runners_only(self):
        self.assertEqual({p.name for p in WORKFLOWS.iterdir() if p.suffix in (".yml", ".yaml")},
                         {"plugin-checks.yml"})
        self.assertEqual(self.workflow["on"], {
            "pull_request": {"branches": ["main", "restructure/agent-plugins-v1"]},
            "push": {"branches": ["main"]},
            "workflow_dispatch": "",
        })
        jobs = self.workflow["jobs"]
        self.assertEqual(set(jobs), ALWAYS | {"former", "screens", "investigation", "isolated-cli"})
        systems = {"os": ["ubuntu-latest", "windows-latest"]}
        for name, condition, matrix in (("packages", PUBLIC, systems), ("native", PUBLIC, {**systems, "part": ["generator", "others"]}),
                                        ("plugins", PUBLIC, {**systems, "part": PARTS}), ("former", FORMER, systems),
                                        ("screens", FORMER, systems), ("investigation", FORMER, {**systems, "node": ["22", "24"]})):
            self.assertEqual(jobs[name]["if"], condition, name)
            self.assertEqual(jobs[name]["runs-on"], "${{ matrix.os }}")
            self.assertEqual(jobs[name]["strategy"]["matrix"], matrix)
        self.assertEqual(jobs["native-next"]["if"], PUBLIC)
        self.assertEqual(jobs["native-next"]["runs-on"], "ubuntu-latest")
        self.assertEqual(jobs["isolated-cli"]["if"], PUBLIC + " && github.event_name == 'workflow_dispatch'")
        self.assertEqual(jobs["isolated-cli"]["runs-on"], "ubuntu-latest")

    def test_node_is_pinned_to_a_patch(self):
        for name, job in self.workflow["jobs"].items():
            versions = [step["with"]["node-version"] for step in job["steps"] if step.get("uses", "").startswith("actions/setup-node@")]
            # The plugin "investigation" is tested with the versions its own scripts support.
            self.assertEqual(versions, [{"native-next": "26", "investigation": "${{ matrix.node }}"}.get(name, "24.24.0")], name)

    def test_new_structure_is_checked(self):
        # The steps that hold the new structure are compared as a whole. A looser match would not notice a step that
        # still names the command but ignores its result, drops its base, or no longer runs.
        jobs = self.workflow["jobs"]
        packages = {step.get("name"): step for step in jobs["packages"]["steps"]}
        self.assertEqual(packages["Regenerate the distributions and check catalogues, hooks, versions, secrets and Git boundaries"], {
            "name": "Regenerate the distributions and check catalogues, hooks, versions, secrets and Git boundaries",
            "env": {"BASE_SHA": "${{ github.event.pull_request.base.sha || github.event.before }}"},
            "shell": "bash",
            "run": text('''
                # A manual run and the first push of a branch have no base: compare with the fork point from main.
                if [[ ! "$BASE_SHA" =~ ^[0-9a-f]{40}$ || "$BASE_SHA" == 0000000000000000000000000000000000000000 ]]; then
                  BASE_SHA=$(git merge-base HEAD origin/main)
                  # On main itself that is the checked commit, and comparing it with itself would find nothing.
                  if [[ "$BASE_SHA" == "$(git rev-parse HEAD)" ]]; then BASE_SHA=$(git rev-parse HEAD^1); fi
                fi
                node tooling/toolkit.mjs check --root . --base "$BASE_SHA"
                '''),
        })
        self.assertIn(text('''
            for plugin in plugins/*; do
              node tooling/toolkit.mjs layout "$plugin"
            done
            '''), next(step["run"] for step in jobs["former"]["steps"] if step.get("name") == "Exercise local workflows with synthetic inputs"))
        # Nothing else shares the time limit of the whole-repository check.
        self.assertEqual([step["name"] for step in jobs["packages"]["steps"] if "run" in step], ["Regenerate the distributions and check catalogues, hooks, versions, secrets and Git boundaries"])
        example = "node tooling/toolkit.mjs validate --root tests/fixtures/example --shared-root . --name example"
        self.assertEqual([step["run"] for step in jobs["native-next"]["steps"] if "run" in step], ["node tooling/toolkit.mjs check", example])
        native = [step for step in jobs["native"]["steps"] if "run" in step]
        self.assertEqual([(step["name"], step.get("if")) for step in native], [
            ("Regenerate the example and compare paths, contents and modes", None),
            ("Run the tests written for Node.js and count them by number", None),
            ("Refuse to guard when the account has no home directory", "runner.os == 'Linux' && matrix.part == 'others'"),
            ("Run the tests written for Python", "matrix.part == 'others'"),
        ])
        regenerate, node, homeless, python = native
        self.assertEqual(regenerate["run"], example)
        # Both parts together run every test file once.
        self.assertEqual(node["env"], {"V100_DISPOSABLE_HOME": "1", "PART": "${{ matrix.part }}"})
        self.assertEqual(node["run"], text(r'''
            set -u
            shopt -s extglob # Read before the patterns below are parsed.
            status=0
            run() {
              node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=./tests/v100/support/summary.mjs --test-reporter-destination="$RUNNER_TEMP/v100-$1.json" "${@:2}" || status=$?
              cat "$RUNNER_TEMP/v100-$1.json"
            }
            if [[ "$PART" == generator ]]; then
              run generator tests/v100/generator/*.test.mjs
            else
              # The time limits of the launcher and of the hooks are measured while nothing else runs.
              run time --test-concurrency=1 tests/v100/launch/form.test.mjs tests/v100/hooks/duration.test.mjs
              # A drive letter appears for every program on the machine, and PowerShell reports drives that vanish while it starts.
              V100_DRIVES=1 run drives tests/v100/launch/drives.test.mjs
              # Skipping them on Windows would prove nothing.
              if [[ "$RUNNER_OS" == Windows ]]; then grep -q '"skipped": \[\]' "$RUNNER_TEMP/v100-drives.json" || status=1; fi
              run others tests/v100/!(generator|hooks|launch|plugins)/*.test.mjs tests/v100/hooks/!(duration).test.mjs tests/v100/launch/!(form|drives).test.mjs
            fi
            exit "$status"
            '''))
        self.assertTrue(homeless["run"].startswith("set -eu\n"))
        self.assertRegex(homeless["run"], r"setpriv --reuid=12345[\s\S]*launch/entry\.test\.mjs[\s\S]*launch/markers\.test\.mjs")
        self.assertRegex(homeless["run"], r"grep -Eq '\^ℹ pass \[2-9\]'[\s\S]*grep -Eq '\^ℹ skipped 0\$'")
        self.assertTrue(python["run"].startswith("set -eu\n"))
        for path in ("tests/validation/actions_policy.py", "tests/v100/checks/test_run_checks.py", "tests/v100/checks/test_run_evals.py", "tests/v100/license/test_license.py"):
            self.assertIn(f'\n"$py" -I -B {path}\n', python["run"] + "\n")
        # Every plugin of the new structure is tested once, each with the packages that it pins.
        [plugins] = [step for step in jobs["plugins"]["steps"] if "run" in step]
        self.assertEqual({key: plugins["env"][key] for key in ("PART", "V100_DISPOSABLE_HOME")}, {"PART": "${{ matrix.part }}", "V100_DISPOSABLE_HOME": "1"})
        self.assertEqual(plugins["run"], text('''
            set -eu
            shopt -s nullglob
            shard=()
            if [[ "$PART" == *-[12] ]]; then shard=("--test-shard=${PART##*-}/2"); PART="${PART%-*}"; fi
            venv="$RUNNER_TEMP/plugins/.venv"
            python -m venv "$venv"
            py="$venv/bin/python"
            if [[ -f "$venv/Scripts/python.exe" ]]; then py="$venv/Scripts/python.exe"; fi
            tests=()
            for source in sources/*; do
              name="$(basename "$source")"
              case "$name" in anaguma | investigation | project-harness) part="$name" ;; *) part=others ;; esac
              if [[ "$part" != "$PART" ]]; then continue; fi
              for list in "$source"/core/scripts/setup/requirements*.txt; do
                "$py" -m pip install --quiet --require-hashes --only-binary :all: -r "$list"
              done
              if [[ -f "tests/v100/plugins/$name.test.mjs" ]]; then tests+=("tests/v100/plugins/$name.test.mjs"); fi
              tests+=("tests/v100/plugins/$name"/*.test.mjs)
            done
            export V100_PLUGIN_PYTHON="$py"
            # The browser of the runner. The tests of convert-doc that need one are skipped without it.
            if command -v google-chrome > /dev/null; then V100_PLUGIN_CHROMIUM="$(command -v google-chrome)"; else V100_PLUGIN_CHROMIUM='C:/Program Files/Google/Chrome/Application/chrome.exe'; fi
            test -f "$V100_PLUGIN_CHROMIUM"
            export V100_PLUGIN_CHROMIUM
            node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=./tests/v100/support/summary.mjs --test-reporter-destination="$RUNNER_TEMP/v100-plugins.json" "${shard[@]}" "${tests[@]}"
            cat "$RUNNER_TEMP/v100-plugins.json"
            '''))
        # Both halves of project-harness run, so that each of its files is run once.
        self.assertEqual({re.sub(r"-[12]$", "", part) for part in PARTS} - {"others"}, set(re.findall(r"[a-z-]+", re.search(r"in ([a-z| -]+)\) part=\"\$name\"", plugins["run"]).group(1))))
        # The checker of the old toolkit stops at the first plugin that moves to the new structure.
        self.assertNotIn("plugins/extension-toolkit/references/scripts/native/", str(self.workflow))

    def test_no_result_is_ignored(self):
        for name, job in self.workflow["jobs"].items():
            self.assertNotIn("continue-on-error", job, name)
            for step in job["steps"]:
                self.assertNotIn("continue-on-error", step, name)
                self.assertNotRegex(step.get("run", ""), r"\|\|\s*(?:true|:|exit 0|echo)|set \+e|;\s*(?:true|exit 0)\b", name)
        # The jobs do not wait for each other, so one failure does not hide the others.
        self.assertFalse([name for name, job in self.workflow["jobs"].items() if "needs" in job])

    def test_read_only_and_offline_model_fixtures(self):
        self.assertEqual(self.workflow["permissions"], {"contents": "read"})
        for job in self.workflow["jobs"].values():
            self.assertNotIn("permissions", job)
            self.assertGreater(int(job["timeout-minutes"]), 0)
            for step in job["steps"]:
                if "uses" in step:
                    self.assertRegex(step["uses"], r"^actions/(checkout|setup-python|setup-node)@[0-9a-f]{40}$")
                    options = step.get("with", {})
                    self.assertNotIn("cache", options)
                    if step["uses"].startswith("actions/checkout@"):
                        self.assertEqual(options["persist-credentials"], "false")
                    if step["uses"].startswith("actions/setup-node@"):
                        self.assertEqual(options["package-manager-cache"], "false")
                self.assertNotRegex(step.get("run", ""), r"measure\.mjs|paired/run\.mjs|--live\b|"
                                    r"\bclaude\s+-p\b|\bcodex\s+(exec|review)\b|gh\s+pr\s+(merge|review)")
        self.assertNotRegex(str(self.workflow), r"(?i)\bsecrets\s*[.\[]")


if __name__ == "__main__":
    unittest.main()
