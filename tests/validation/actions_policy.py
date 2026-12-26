"""Regression checks for the public-only GitHub Actions workflow."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

from pathlib import Path
import unittest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
PUBLIC = "github.event.repository.visibility == 'public'"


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
            "pull_request": {"branches": ["main"]},
            "push": {"branches": ["main"]},
            "workflow_dispatch": "",
        })
        jobs = self.workflow["jobs"]
        self.assertEqual(set(jobs), {"packages", "screens", "investigation", "isolated-cli"})
        systems = {"os": ["ubuntu-latest", "windows-latest"]}
        for name, matrix in (("packages", systems), ("screens", systems),
                             ("investigation", {**systems, "node": ["22", "24"]})):
            self.assertEqual(jobs[name]["if"], PUBLIC)
            self.assertEqual(jobs[name]["runs-on"], "${{ matrix.os }}")
            self.assertEqual(jobs[name]["strategy"]["matrix"], matrix)
        self.assertEqual(jobs["isolated-cli"]["if"], PUBLIC + " && github.event_name == 'workflow_dispatch'")
        self.assertEqual(jobs["isolated-cli"]["runs-on"], "ubuntu-latest")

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
