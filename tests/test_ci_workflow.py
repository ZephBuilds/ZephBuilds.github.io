from pathlib import Path
import re
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
README_PATH = PROJECT_ROOT / "README.md"
WORKFLOW_PATH = PROJECT_ROOT / ".github" / "workflows" / "ci.yml"


class CIWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.readme = README_PATH.read_text(encoding="utf-8")
        cls.workflow = WORKFLOW_PATH.read_text(encoding="utf-8")

    def test_readme_documents_the_ci_gate_contract(self) -> None:
        normalized_readme = re.sub(r"\s+", " ", self.readme)
        for guarantee in (
            "`push`",
            "`pull_request`",
            "`contents: read`",
            "bounded timeout",
            "single canonical command is `python3 scripts/verify.py`",
        ):
            with self.subTest(guarantee=guarantee):
                self.assertIn(guarantee, normalized_readme)

    def test_runs_only_the_canonical_verification_command(self) -> None:
        run_commands = re.findall(r"^\s+run:\s*(.+?)\s*$", self.workflow, re.MULTILINE)

        self.assertEqual(["python3 scripts/verify.py"], run_commands)

    def test_uses_read_only_permissions_and_a_bounded_timeout(self) -> None:
        self.assertRegex(
            self.workflow,
            r"(?m)^permissions:\n  contents: read$",
        )
        self.assertNotRegex(self.workflow, r"(?m)^\s+\w[\w-]*:\s*write\s*$")
        self.assertRegex(self.workflow, r"(?m)^\s{4}timeout-minutes: 10$")
        self.assertNotIn("pull_request_target:", self.workflow)

    def test_pins_checkout_to_an_immutable_commit(self) -> None:
        checkout_refs = re.findall(
            r"(?m)^\s+uses:\s*actions/checkout@([^\s#]+)", self.workflow
        )

        self.assertEqual(1, len(checkout_refs))
        self.assertRegex(checkout_refs[0], r"^[0-9a-f]{40}$")

    def test_checkout_does_not_persist_credentials(self) -> None:
        checkout_steps = re.findall(
            r"(?m)^        uses: actions/checkout@[0-9a-f]{40}\n"
            r"        with:\n"
            r"          persist-credentials: false$",
            self.workflow,
        )

        self.assertEqual(1, len(checkout_steps))


if __name__ == "__main__":
    unittest.main()
