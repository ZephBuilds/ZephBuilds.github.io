import ast
import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import call, patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VERIFY_PATH = PROJECT_ROOT / "scripts" / "verify.py"
HTTP_SMOKE_PATH = PROJECT_ROOT / "tests" / "test_http_smoke.py"

SPEC = importlib.util.spec_from_file_location("verify", VERIFY_PATH)
assert SPEC is not None and SPEC.loader is not None
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)

HTTP_SMOKE_SPEC = importlib.util.spec_from_file_location(
    "test_http_smoke", HTTP_SMOKE_PATH
)
assert HTTP_SMOKE_SPEC is not None and HTTP_SMOKE_SPEC.loader is not None
http_smoke = importlib.util.module_from_spec(HTTP_SMOKE_SPEC)
HTTP_SMOKE_SPEC.loader.exec_module(http_smoke)


def validate_documented_gate_matrix(
    documentation: str, verification_directory: Path
) -> None:
    matrix = documentation.split("## Gate matrix", 1)[1]
    table_lines = [line for line in matrix.splitlines() if line.startswith("|")]
    rows = [
        [cell.strip().strip("*") for cell in line.strip().strip("|").split("|")]
        for line in table_lines
        if line.startswith("| **")
    ]

    assert [
        "Structure",
        "Privacy",
        "Metrics",
        "HTTP",
        "Visual validation",
        "Visual regeneration",
        "CI",
    ] == [row[0] for row in rows]
    assert all(len(row) == 4 and row[2] and row[3] for row in rows)
    assert "python3 scripts/" not in "\n".join(table_lines)

    link_pattern = re.compile(r"\[[^]]+\]\(([^)]+)\)")
    for category, _gate, local_proof, _failure in rows:
        references = link_pattern.findall(local_proof)
        assert len(references) == 1, (
            f"{category} must link to exactly one local proof"
        )
        reference = references[0]
        assert not reference.startswith(("/", "http://", "https://")), (
            f"{category} proof must be a relative local path"
        )
        path_reference, separator, symbol_reference = reference.partition("#")
        assert separator == "#", f"{category} proof must include a symbol fragment"
        assert symbol_reference, f"{category} proof must name a symbol"
        proof_path = verification_directory / path_reference
        assert proof_path.is_file(), (
            f"{category} proof does not exist: {path_reference}"
        )
        assert proof_path.suffix == ".py", (
            f"{category} proof must link to Python source"
        )

        scope = ast.parse(proof_path.read_text(encoding="utf-8")).body
        for name in symbol_reference.split("."):
            matches = [
                node
                for node in scope
                if isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                )
                and node.name == name
            ]
            assert len(matches) == 1, (
                f"{category} proof symbol does not exist: {symbol_reference}"
            )
            scope = matches[0].body


def validate_readme_gate_matrix_link(readme: str, project_root: Path) -> None:
    target = "docs/VERIFICATION.md#gate-matrix"
    destinations = re.findall(r"\[[^]]+\]\(([^)]+)\)", readme)
    matching_destinations = [link for link in destinations if link == target]

    assert matching_destinations, f"README is missing gate matrix link: {target}"
    assert len(matching_destinations) == 1, (
        f"README has duplicate gate matrix link: {target}"
    )

    relative_path, fragment = target.split("#", 1)
    linked_document = project_root / relative_path
    assert linked_document.is_file(), (
        f"Gate matrix document does not exist: {relative_path}"
    )

    expected_heading = f"## {fragment.replace('-', ' ').capitalize()}"
    matching_headings = [
        line
        for line in linked_document.read_text(encoding="utf-8").splitlines()
        if line == expected_heading
    ]
    assert len(matching_headings) <= 1, (
        f"Gate matrix document has duplicate heading: {expected_heading}"
    )
    assert matching_headings, f"Gate matrix fragment does not exist: {target}"


class VerifyCommandTest(unittest.TestCase):
    def test_documented_gate_matrix_covers_contract_categories(self) -> None:
        documentation = (PROJECT_ROOT / "docs" / "VERIFICATION.md").read_text(
            encoding="utf-8"
        )
        validate_documented_gate_matrix(documentation, PROJECT_ROOT / "docs")

    def test_documented_gate_matrix_reports_missing_ast_symbol(self) -> None:
        documentation = (PROJECT_ROOT / "docs" / "VERIFICATION.md").read_text(
            encoding="utf-8"
        )
        valid_fragment = "(../scripts/validate_site.py#PortfolioParser)"
        missing_fragment = (
            "(../scripts/validate_site.py"
            "#PortfolioParser.symbol_that_does_not_exist)"
        )
        altered_documentation = documentation.replace(
            valid_fragment, missing_fragment, 1
        )
        self.assertNotEqual(documentation, altered_documentation)

        with self.assertRaises(AssertionError) as raised:
            validate_documented_gate_matrix(
                altered_documentation, PROJECT_ROOT / "docs"
            )

        self.assertEqual(
            "Structure proof symbol does not exist: "
            "PortfolioParser.symbol_that_does_not_exist",
            str(raised.exception),
        )

    def test_documented_visual_gates_separate_validation_from_regeneration(
        self,
    ) -> None:
        documentation = (PROJECT_ROOT / "docs" / "VERIFICATION.md").read_text(
            encoding="utf-8"
        )
        matrix = documentation.split("## Gate matrix", 1)[1]
        visual_rows = {
            line.split("|", 2)[1].strip().strip("*"): line
            for line in matrix.splitlines()
            if line.startswith("| **Visual")
        }

        validation = visual_rows["Visual validation"]
        self.assertIn("offline/CI gate", validation)
        self.assertIn("three versioned", validation)
        self.assertIn("without launching a browser", validation)
        self.assertIn("scripts/validate_site.py#png_dimensions", validation)

        regeneration = visual_rows["Visual regeneration"]
        self.assertIn("Optional local regeneration", regeneration)
        self.assertIn("Firefox", regeneration)
        self.assertIn("separate from the offline/CI gate", regeneration)
        self.assertIn(
            "scripts/capture_visual_evidence.py#capture_evidence", regeneration
        )

    def test_documented_http_gate_contract_matches_verification(self) -> None:
        documentation = (PROJECT_ROOT / "docs" / "VERIFICATION.md").read_text(
            encoding="utf-8"
        )

        self.assertIn("python3 scripts/verify.py", documentation)
        self.assertIn("`tests/test_http_smoke.py`", documentation)
        self.assertIn("missing local asset", documentation)
        self.assertIn("HTTP 404", documentation)
        self.assertIn(
            (sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"),
            verify.REQUIRED_COMMANDS,
        )
        self.assertTrue(
            hasattr(
                http_smoke.PortfolioHttpSmokeTest,
                "test_checkout_assets_and_internal_navigation_over_http",
            )
        )
        self.assertTrue(
            hasattr(
                http_smoke.PortfolioHttpSmokeTest,
                "test_http_gate_reports_missing_local_stylesheet",
            )
        )

    def test_readme_promises_offline_versioned_png_validation(self) -> None:
        readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        verification = readme.split("## Verification", 1)[1].split(
            "## Publication gate", 1
        )[0]
        normalized = " ".join(verification.split())

        self.assertIn("python3 scripts/verify.py", normalized)
        self.assertIn("entirely offline", normalized)
        self.assertIn("without launching a browser", normalized)
        self.assertIn("all three versioned PNGs exist", normalized)
        expected_evidence = {
            "public/evidence/portfolio-desktop.png": "1440x900",
            "public/evidence/portfolio-mobile.png": "390x844",
            "public/evidence/portfolio-projects.png": "1440x4000",
        }
        for filename, dimensions in expected_evidence.items():
            self.assertRegex(
                normalized,
                rf"{re.escape(filename)}`? \({dimensions}\)",
            )

    def test_readme_verification_links_to_gate_matrix_once(self) -> None:
        readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        validate_readme_gate_matrix_link(readme, PROJECT_ROOT)

    def test_readme_gate_matrix_link_reports_missing_reference(self) -> None:
        readme = "[Verification guide](docs/VERIFICATION.md)"

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(AssertionError) as raised:
                validate_readme_gate_matrix_link(readme, Path(directory))

        self.assertEqual(
            "README is missing gate matrix link: "
            "docs/VERIFICATION.md#gate-matrix",
            str(raised.exception),
        )

    def test_readme_gate_matrix_link_reports_duplicate_reference(self) -> None:
        target = "docs/VERIFICATION.md#gate-matrix"
        readme = f"[First]({target})\n[Second]({target})"

        with self.assertRaises(AssertionError) as raised:
            validate_readme_gate_matrix_link(readme, Path("unused"))

        self.assertEqual(
            "README has duplicate gate matrix link: "
            "docs/VERIFICATION.md#gate-matrix",
            str(raised.exception),
        )

    def test_readme_gate_matrix_link_reports_missing_document(self) -> None:
        readme = "[Verification matrix](docs/VERIFICATION.md#gate-matrix)"

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(AssertionError) as raised:
                validate_readme_gate_matrix_link(readme, Path(directory))

        self.assertEqual(
            "Gate matrix document does not exist: docs/VERIFICATION.md",
            str(raised.exception),
        )

    def test_readme_gate_matrix_link_reports_missing_fragment(self) -> None:
        readme = "[Verification matrix](docs/VERIFICATION.md#gate-matrix)"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            docs = root / "docs"
            docs.mkdir()
            (docs / "VERIFICATION.md").write_text(
                "# Verification\n\nNo gate matrix heading.\n",
                encoding="utf-8",
            )

            with self.assertRaises(AssertionError) as raised:
                validate_readme_gate_matrix_link(readme, root)

        self.assertEqual(
            "Gate matrix fragment does not exist: "
            "docs/VERIFICATION.md#gate-matrix",
            str(raised.exception),
        )

    def test_readme_gate_matrix_link_reports_duplicate_heading(self) -> None:
        readme = "[Verification matrix](docs/VERIFICATION.md#gate-matrix)"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            docs = root / "docs"
            docs.mkdir()
            (docs / "VERIFICATION.md").write_text(
                "## Gate matrix\n\n## Gate matrix\n",
                encoding="utf-8",
            )

            with self.assertRaises(AssertionError) as raised:
                validate_readme_gate_matrix_link(readme, root)

        self.assertEqual(
            "Gate matrix document has duplicate heading: ## Gate matrix",
            str(raised.exception),
        )

    @patch.object(verify.subprocess, "run")
    def test_runs_all_checks_in_required_order_without_metrics_write(self, run) -> None:
        run.return_value.returncode = 0

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "portfolio"
            root.mkdir()
            for sibling in ("enterprise-rag-agent", "bao-agent-demo", "mcp-release-monitor"):
                (root.parent / sibling).mkdir()
            with patch.object(verify, "ROOT", root):
                result = verify.main()

        self.assertEqual(0, result)
        self.assertEqual(
            [
                call(
                    (verify.sys.executable, "scripts/sync_project_metrics.py"),
                    cwd=root,
                    check=False,
                ),
                call(
                    (
                        verify.sys.executable,
                        "scripts/sync_project_metrics.py",
                        "--source",
                        "../bao-agent-demo",
                        "--metrics",
                        "data/bao-agent-metrics.v1.json",
                        "--project",
                        "bao-agent-demo",
                        "--framework",
                        "pytest",
                    ),
                    cwd=root,
                    check=False,
                ),
                call(
                    (
                        verify.sys.executable,
                        "scripts/sync_project_metrics.py",
                        "--source",
                        "../mcp-release-monitor",
                        "--metrics",
                        "data/mcp-release-monitor-metrics.v1.json",
                        "--project",
                        "mcp-release-monitor",
                    ),
                    cwd=root,
                    check=False,
                ),
                call(
                    (verify.sys.executable, "scripts/validate_site.py"),
                    cwd=root,
                    check=False,
                ),
                call(
                    (
                        verify.sys.executable,
                        "-m",
                        "unittest",
                        "discover",
                        "-s",
                        "tests",
                        "-v",
                    ),
                    cwd=root,
                    check=False,
                ),
            ],
            run.call_args_list,
        )
        for command in verify.COMMANDS:
            self.assertNotIn("--write", command)

    @patch.object(verify.subprocess, "run")
    def test_stops_at_first_failure_and_propagates_exit_code(self, run) -> None:
        first = unittest.mock.Mock(returncode=0)
        failure = unittest.mock.Mock(returncode=6)
        run.side_effect = [first, failure]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "portfolio"
            root.mkdir()
            for sibling in ("enterprise-rag-agent", "bao-agent-demo", "mcp-release-monitor"):
                (root.parent / sibling).mkdir()
            with patch.object(verify, "ROOT", root):
                result = verify.main()

        self.assertEqual(6, result)
        self.assertEqual(2, run.call_count)

    def test_isolated_checkout_skips_sources_and_runs_required_checks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "portfolio"
            scripts = root / "scripts"
            scripts.mkdir(parents=True)
            tests = root / "tests"
            tests.mkdir()
            shutil.copy2(VERIFY_PATH, scripts / "verify.py")
            shutil.copy2(
                PROJECT_ROOT / "scripts" / "sync_project_metrics.py",
                scripts / "sync_project_metrics.py",
            )
            shutil.copytree(PROJECT_ROOT / "data", root / "data")
            (scripts / "validate_site.py").write_text(
                "print('PASS: isolated versioned data validation')\n", encoding="utf-8"
            )
            (tests / "test_smoke.py").write_text(
                "import unittest\n\n"
                "class SmokeTest(unittest.TestCase):\n"
                "    def test_checkout_is_valid(self):\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )

            result = subprocess.run(
                [sys.executable, "scripts/verify.py"],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(3, result.stdout.count("SKIP: source verification"))
        self.assertEqual(
            3, result.stdout.count("PASS: standalone metrics provenance is valid")
        )
        self.assertIn("PASS: isolated versioned data validation", result.stdout)
        for project in ("enterprise-rag-agent", "bao-agent-demo", "mcp-release-monitor"):
            self.assertIn(project, result.stdout)

    def test_isolated_checkout_rejects_swapped_unittest_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "portfolio"
            scripts = root / "scripts"
            scripts.mkdir(parents=True)
            tests = root / "tests"
            tests.mkdir()
            shutil.copy2(VERIFY_PATH, scripts / "verify.py")
            shutil.copy2(
                PROJECT_ROOT / "scripts" / "sync_project_metrics.py",
                scripts / "sync_project_metrics.py",
            )
            shutil.copytree(PROJECT_ROOT / "data", root / "data")
            (scripts / "validate_site.py").write_text(
                "raise AssertionError('verification must stop at swapped metrics')\n",
                encoding="utf-8",
            )
            (tests / "test_smoke.py").write_text(
                "raise AssertionError('tests must not run after swapped metrics')\n",
                encoding="utf-8",
            )
            enterprise_metrics = root / "data" / "project-metrics.v1.json"
            mcp_metrics = root / "data" / "mcp-release-monitor-metrics.v1.json"
            enterprise_contents = enterprise_metrics.read_bytes()
            mcp_contents = mcp_metrics.read_bytes()
            enterprise_metrics.write_bytes(mcp_contents)
            mcp_metrics.write_bytes(enterprise_contents)

            result = subprocess.run(
                ["python3", "scripts/verify.py"],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(2, result.returncode)
        self.assertIn("invalid metrics provenance", result.stderr)
        self.assertIn("project must be enterprise-rag-agent", result.stderr)
        self.assertNotIn("standalone versioned data validation", result.stdout)


if __name__ == "__main__":
    unittest.main()
