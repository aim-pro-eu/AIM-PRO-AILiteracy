import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.ci.changes import changed_paths, classify


class ClassifyTest(unittest.TestCase):
    def assertScope(self, paths, code, harness):
        self.assertEqual(classify(paths), {"code": code, "harness": harness}, paths)

    def test_documentation_only_runs_nothing(self):
        self.assertScope(["README.md"], False, False)
        self.assertScope(["AGENTS.md", "CLAUDE.md", "examples/se-ai/README.md"], False, False)
        self.assertScope(["docs/architecture/role-applications.md", "docs/uml-architecture.svg",
                          "docs/architecture/alm-model.dot", "docs/guides/harness-guide.it.md"], False, False)
        self.assertScope([".agents/skills/aim-task/SKILL.md"], False, False)

    def test_roadmap_files_run_only_the_harness(self):
        self.assertScope(["docs/plans/handoffs/chat-44.md", "docs/plans/steps.json"], False, True)
        self.assertScope(["aim", "tools/harness/aim.py", "tests/test_aim_harness.py"], False, True)
        self.assertScope(["README.md", "docs/plans/STATUS.md"], False, True)

    def test_text_read_by_the_code_or_the_tests_runs_everything(self):
        for path in ("agents/lesson-explainer.md", "control/lead.md", "categories/teacher.md",
                     "skills/planning/SKILL.md", "docs/aimpro/generated/README.md",
                     "docs/aimpro/generated-2026-11-04/contracts.md",
                     "docs/aimpro/evidence/scn01-evaluator/report.md",
                     "docs/resources/metamodello-agnostico-apprendimento.json",
                     "examples/scn01/synthetic-attempt.txt", "examples/teacher-led/biology/lesson-1.md"):
            self.assertScope([path], True, True)

    def test_code_and_ci_changes_run_everything(self):
        self.assertScope(["README.md", "learning/store.py"], True, True)
        self.assertScope([".github/workflows/aimpro-contracts.yml"], True, True)
        self.assertScope(["tools/ci/changes.py"], True, True)
        self.assertScope(["apps/studio/src/App.tsx"], True, True)

    def test_an_unknown_change_set_runs_everything(self):
        self.assertScope([], True, True)


class ChangedPathsTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        self.git("init", "-q", "-b", "main")
        self.commit("README.md")
        self.main = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/main", self.main)
        self.git("switch", "-q", "-c", "feature")
        self.commit("learning/store.py")
        self.first = self.git("rev-parse", "HEAD")
        self.commit("docs/guide.md")
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=ci", "-c", "user.email=ci@example.invalid", *args],
                              cwd=self.repo, capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, path):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(path)
        self.git("add", path)
        self.git("commit", "-q", "-m", path)

    def test_a_later_push_lists_only_its_own_commits(self):
        self.assertEqual(changed_paths(self.first, self.head, cwd=self.repo), ["docs/guide.md"])

    def test_the_first_push_of_a_branch_is_compared_with_main(self):
        self.assertEqual(changed_paths("0" * 40, self.head, cwd=self.repo), ["docs/guide.md", "learning/store.py"])

    def test_an_unknown_base_lists_nothing_so_everything_runs(self):
        self.assertEqual(changed_paths("f" * 40, self.head, cwd=self.repo), [])


if __name__ == "__main__":
    unittest.main()
