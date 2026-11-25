import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "sync_project_metrics.py"
PUBLISHING_CHECKLIST = PROJECT_ROOT / "docs" / "PUBLISHING_CHECKLIST.md"


class SyncProjectMetricsTest(unittest.TestCase):
    def make_source(self, directory: Path) -> Path:
        source = directory / "source-project"
        tests = source / "tests"
        tests.mkdir(parents=True)
        (tests / "test_fixture.py").write_text(
            textwrap.dedent(
                """\
                import unittest


                class FixtureTest(unittest.TestCase):
                    def test_one(self):
                        pass

                    def test_two(self):
                        pass
                """
            ),
            encoding="utf-8",
        )
        return source

    def run_tool(self, source: Path, metrics: Path, *arguments: str):
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--source",
                str(source),
                "--metrics",
                str(metrics),
                *arguments,
            ],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_check_reports_divergence_without_modifying_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = self.make_source(root)
            metrics = root / "project-metrics.v1.json"
            original = '{"schema_version": 1, "project": "enterprise-rag-agent", "test_total": 1}\n'
            metrics.write_text(original, encoding="utf-8")

            result = self.run_tool(source, metrics)

            self.assertEqual(1, result.returncode)
            self.assertIn("MISMATCH", result.stderr)
            self.assertEqual(original, metrics.read_text(encoding="utf-8"))

    def test_write_updates_metrics_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = self.make_source(root)
            metrics = root / "data" / "project-metrics.v1.json"

            first = self.run_tool(source, metrics, "--write")
            first_contents = metrics.read_text(encoding="utf-8")
            second = self.run_tool(source, metrics, "--write")

            self.assertEqual(0, first.returncode, first.stderr)
            self.assertEqual(0, second.returncode, second.stderr)
            self.assertEqual(first_contents, metrics.read_text(encoding="utf-8"))
            self.assertEqual(
                {
                    "schema_version": 1,
                    "project": "enterprise-rag-agent",
                    "test_total": 2,
                    "provenance": {
                        "strategy": "unittest-discovery",
                        "command": "PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test*.py",
                        "test_inventory_sha256": "cd5c8014e98065af6991fccdb30f7cb1a138b18aa75e32dad6d46a30ae580f8b",
                    },
                },
                json.loads(first_contents),
            )
            self.assertTrue(first_contents.endswith("\n"))

    def test_check_detects_inventory_drift_when_total_is_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = self.make_source(root)
            metrics = root / "project-metrics.v1.json"
            written = self.run_tool(source, metrics, "--write")
            self.assertEqual(0, written.returncode, written.stderr)
            test_file = source / "tests" / "test_fixture.py"
            test_file.write_text(
                test_file.read_text(encoding="utf-8").replace("test_two", "test_renamed"),
                encoding="utf-8",
            )

            checked = self.run_tool(source, metrics)

            self.assertEqual(1, checked.returncode)
            self.assertIn("MISMATCH", checked.stderr)

    def test_artifact_only_validates_provenance_without_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = self.make_source(root)
            metrics = root / "project-metrics.v1.json"
            written = self.run_tool(source, metrics, "--write")
            self.assertEqual(0, written.returncode, written.stderr)

            source.rename(root / "source-removed")
            valid = self.run_tool(source, metrics, "--artifact-only")
            self.assertEqual(0, valid.returncode, valid.stderr)
            artifact = json.loads(metrics.read_text(encoding="utf-8"))
            artifact["provenance"]["command"] = "unknown collector"
            metrics.write_text(json.dumps(artifact), encoding="utf-8")
            invalid = self.run_tool(source, metrics, "--artifact-only")

            self.assertEqual(2, invalid.returncode)
            self.assertIn("command does not match", invalid.stderr)

    def test_write_records_explicit_project_identifier(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = self.make_source(root)
            metrics = root / "mcp-rooc-metrics.v1.json"

            result = self.run_tool(
                source, metrics, "--project", "mcp-rooc-demo", "--write"
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("mcp-rooc-demo", json.loads(metrics.read_text())["project"])

    def test_pytest_strategy_records_collected_items(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "pytest-project"
            (source / "tests").mkdir(parents=True)
            dependencies = source / ".deps"
            dependencies.mkdir()
            (dependencies / "pytest.py").write_text(
                textwrap.dedent(
                    """\
                    def main(arguments, plugins):
                        item = lambda nodeid: type("Item", (), {"nodeid": nodeid})()
                        session = type("Session", (), {"items": [
                            item("tests/test_a.py::test_one"),
                            item("tests/test_a.py::test_two"),
                            item("tests/test_b.py::test_three"),
                        ]})()
                        plugins[0].pytest_collection_finish(session)
                        return 0
                    """
                ),
                encoding="utf-8",
            )
            metrics = root / "pytest-metrics.v1.json"

            result = self.run_tool(
                source,
                metrics,
                "--project",
                "pytest-project",
                "--framework",
                "pytest",
                "--write",
            )

            self.assertEqual(0, result.returncode, result.stderr)
            artifact = json.loads(metrics.read_text())
            self.assertEqual(3, artifact["test_total"])
            self.assertEqual("pytest-collection", artifact["provenance"]["strategy"])


class PublishingChecklistContractTest(unittest.TestCase):
    def test_offline_verification_precedes_local_preview(self) -> None:
        checklist = PUBLISHING_CHECKLIST.read_text(encoding="utf-8")

        offline_verification = checklist.index("python3 scripts/verify.py")
        local_preview = checklist.index("python3 -m http.server")

        self.assertLess(offline_verification, local_preview)


if __name__ == "__main__":
    unittest.main()
