import contextlib
import importlib.util
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = PROJECT_ROOT / "scripts" / "validate_site.py"
METRICS_PATH = PROJECT_ROOT / "data" / "project-metrics.v1.json"
MCP_METRICS_PATH = PROJECT_ROOT / "data" / "mcp-release-monitor-metrics.v1.json"
BAO_METRICS_PATH = PROJECT_ROOT / "data" / "bao-agent-metrics.v1.json"

SPEC = importlib.util.spec_from_file_location("validate_site", VALIDATOR_PATH)
assert SPEC is not None and SPEC.loader is not None
validate_site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validate_site)


class EvidenceImageContractTest(unittest.TestCase):
    def run_with_evidence(
        self, evidence: dict[Path, tuple[int, int]]
    ) -> tuple[int, str]:
        output = io.StringIO()
        with (
            patch.object(validate_site, "REQUIRED_EVIDENCE", evidence),
            contextlib.redirect_stdout(output),
        ):
            result = validate_site.main()
        return result, output.getvalue()

    def test_validator_rejects_missing_evidence_image(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            missing = Path(temporary_directory) / "portfolio-desktop.png"
            result, output = self.run_with_evidence({missing: (1440, 900)})

        self.assertEqual(1, result)
        self.assertIn("missing evidence image", output)
        self.assertIn("portfolio-desktop.png", output)

    def test_validator_rejects_incorrect_evidence_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            image = Path(temporary_directory) / "portfolio-mobile.png"
            image.write_bytes(
                b"\x89PNG\r\n\x1a\n"
                + struct.pack(">I", 13)
                + b"IHDR"
                + struct.pack(">II", 391, 844)
            )
            result, output = self.run_with_evidence({image: (390, 844)})

        self.assertEqual(1, result)
        self.assertIn("must be 390x844, found 391x844", output)

    def test_validator_accepts_current_evidence_images(self) -> None:
        result, output = self.run_with_evidence(validate_site.REQUIRED_EVIDENCE)

        self.assertEqual(0, result)
        self.assertIn("PASS:", output)


class PortfolioMetricsContractTest(unittest.TestCase):
    def test_validator_rejects_missing_published_repository_link(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        repository_url = "https://github.com/ZephBuilds/enterprise-rag-agent"
        self.assertEqual(1, html.count(repository_url))

        result, output = self.run_with_index(
            html.replace(repository_url, "https://example.com/unpublished")
        )

        self.assertEqual(1, result)
        self.assertIn("missing published repository links", output)

    def test_validator_rejects_html_that_diverges_from_metrics(self) -> None:
        metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        declared_total = metrics["test_total"]
        declared_proof = f"{declared_total}/{declared_total}"
        divergent_proof = f"{declared_total + 1}/{declared_total + 1}"

        with tempfile.TemporaryDirectory() as temporary_directory:
            divergent_index = Path(temporary_directory) / "index.html"
            html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
            self.assertEqual(1, html.count(declared_proof))
            divergent_index.write_text(
                html.replace(declared_proof, divergent_proof), encoding="utf-8"
            )

            output = io.StringIO()
            with patch.object(validate_site, "INDEX", divergent_index):
                with contextlib.redirect_stdout(output):
                    result = validate_site.main()

        self.assertEqual(1, result)
        self.assertIn(f"must show exactly {declared_proof} tests", output.getvalue())

    def test_validator_rejects_aggregate_total_drift(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        expected_total = sum(
            json.loads(path.read_text(encoding="utf-8"))["test_total"]
            for path in (METRICS_PATH, BAO_METRICS_PATH, MCP_METRICS_PATH)
        )
        expected_signal = f"<strong>{expected_total}</strong><span>passing tests</span>"
        self.assertEqual(1, html.count(expected_signal))

        result, output = self.run_with_index(
            html.replace(
                expected_signal,
                f"<strong>{expected_total + 1}</strong><span>passing tests</span>",
            )
        )

        self.assertEqual(1, result)
        self.assertIn(
            f"exactly one aggregate of {expected_total} passing tests derived from canonical metrics",
            output,
        )

    def test_validator_rejects_duplicate_aggregate_total(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        expected_total = sum(
            json.loads(path.read_text(encoding="utf-8"))["test_total"]
            for path in (METRICS_PATH, BAO_METRICS_PATH, MCP_METRICS_PATH)
        )
        expected_signal = f"<strong>{expected_total}</strong><span>passing tests</span>"
        self.assertEqual(1, html.count(expected_signal))

        result, output = self.run_with_index(
            html.replace(
                f"<li>{expected_signal}</li>",
                f"<li>{expected_signal}</li><li>{expected_signal}</li>",
            )
        )

        self.assertEqual(1, result)
        self.assertIn(
            f"exactly one aggregate of {expected_total} passing tests derived from canonical metrics",
            output,
        )

    def test_validator_rejects_case_study_total_drift(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        expected_total = len(validate_site.CANONICAL_PROJECT_TITLES)
        expected_signal = (
            f"<strong>{expected_total}</strong>"
            "<span>portfolio case studies</span>"
        )
        self.assertEqual(1, html.count(expected_signal))

        result, output = self.run_with_index(
            html.replace(
                expected_signal,
                f"<strong>{expected_total + 1}</strong>"
                "<span>portfolio case studies</span>",
            )
        )

        self.assertEqual(1, result)
        self.assertIn(
            f"exactly one aggregate of {expected_total} portfolio case studies "
            "derived from canonical project titles",
            output,
        )

    def test_validator_rejects_duplicate_case_study_total(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        expected_total = len(validate_site.CANONICAL_PROJECT_TITLES)
        expected_signal = (
            f"<strong>{expected_total}</strong>"
            "<span>portfolio case studies</span>"
        )
        self.assertEqual(1, html.count(expected_signal))

        result, output = self.run_with_index(
            html.replace(
                f"<li>{expected_signal}</li>",
                f"<li>{expected_signal}</li><li>{expected_signal}</li>",
            )
        )

        self.assertEqual(1, result)
        self.assertIn(
            f"exactly one aggregate of {expected_total} portfolio case studies "
            "derived from canonical project titles",
            output,
        )

    def run_with_index(self, html: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as temporary_directory:
            index = Path(temporary_directory) / "index.html"
            index.write_text(html, encoding="utf-8")
            output = io.StringIO()
            with patch.object(validate_site, "INDEX", index):
                with contextlib.redirect_stdout(output):
                    result = validate_site.main()
        return result, output.getvalue()

    def test_validator_rejects_mcp_release_proof_that_diverges_from_metrics(self) -> None:
        metrics = json.loads(MCP_METRICS_PATH.read_text(encoding="utf-8"))
        declared_total = metrics["test_total"]
        declared_proof = f"{declared_total}/{declared_total}"
        divergent_proof = f"{declared_total + 1}/{declared_total + 1}"
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(1, html.count(declared_proof))

        result, output = self.run_with_index(
            html.replace(declared_proof, divergent_proof)
        )

        self.assertEqual(1, result)
        self.assertIn(
            f"MCP Release Monitor must show exactly {declared_proof} tests", output
        )

    def test_validator_rejects_duplicate_mcp_release_card(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(1, html.count("<h3>MCP Release Monitor</h3>"))
        self.assertEqual(1, html.count("<h3>Secure Task Extraction Agent</h3>"))

        result, output = self.run_with_index(
            html.replace("<h3>Secure Task Extraction Agent</h3>", "<h3>MCP Release Monitor</h3>")
        )

        self.assertEqual(1, result)
        self.assertIn("expected exactly one MCP Release Monitor project card, found 2", output)

    def test_validator_rejects_bao_proof_that_diverges_from_metrics(self) -> None:
        metrics = json.loads(BAO_METRICS_PATH.read_text(encoding="utf-8"))
        declared_total = metrics["test_total"]
        declared_proof = f"{declared_total}/{declared_total}"
        divergent_proof = f"{declared_total + 1}/{declared_total + 1}"
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(1, html.count(declared_proof))

        result, output = self.run_with_index(
            html.replace(declared_proof, divergent_proof)
        )

        self.assertEqual(1, result)
        self.assertIn(
            f"Secure Task Extraction Agent must show exactly {declared_proof} tests", output
        )

    def test_validator_rejects_duplicate_bao_card(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(1, html.count("<h3>Secure Task Extraction Agent</h3>"))
        self.assertEqual(1, html.count("<h3>MCP Release Monitor</h3>"))

        result, output = self.run_with_index(
            html.replace("<h3>MCP Release Monitor</h3>", "<h3>Secure Task Extraction Agent</h3>")
        )

        self.assertEqual(1, result)
        self.assertIn("expected exactly one Secure Task Extraction Agent project card, found 2", output)


class AccessibilityContractTest(unittest.TestCase):
    def run_validator(self, html: str, css: str | None = None) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            index = root / "index.html"
            index.write_text(html, encoding="utf-8")
            (root / "styles.css").write_text(
                css
                if css is not None
                else (PROJECT_ROOT / "styles.css").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            output = io.StringIO()
            with (
                patch.object(validate_site, "INDEX", index),
                patch.object(validate_site, "ROOT", root),
                contextlib.redirect_stdout(output),
            ):
                result = validate_site.main()

        return result, output.getvalue()

    def test_rejects_missing_document_language(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")

        result, output = self.run_validator(html.replace('<html lang="en">', "<html>"))

        self.assertEqual(1, result)
        self.assertIn("document language must be en", output)

    def test_rejects_missing_viewport_meta(self) -> None:
        source = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        viewport = (
            '    <meta name="viewport" '
            'content="width=device-width, initial-scale=1" />\n'
        )
        self.assertEqual(1, source.count(viewport))

        result, output = self.run_validator(source.replace(viewport, ""))

        self.assertEqual(1, result)
        self.assertIn("exactly one canonical viewport meta", output)

    def test_rejects_noncanonical_viewport_content(self) -> None:
        source = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        corrupted = source.replace(
            'content="width=device-width, initial-scale=1"',
            'content="width=980, initial-scale=1"',
        )
        self.assertNotEqual(source, corrupted)

        result, output = self.run_validator(corrupted)

        self.assertEqual(1, result)
        self.assertIn("width=device-width, initial-scale=1", output)

    def test_rejects_missing_primary_landmarks(self) -> None:
        source = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        mutations = {
            "header": source.replace("<header class=", "<div class=").replace(
                "</header>", "</div>"
            ),
            "nav": source.replace('<nav aria-label="Primary navigation">', "<div>").replace(
                "</nav>", "</div>"
            ),
            "main": source.replace('<main id="top">', '<div id="top">').replace(
                "</main>", "</div>"
            ),
            "footer": source.replace("<footer>", "<div>").replace("</footer>", "</div>"),
        }

        for landmark, html in mutations.items():
            with self.subTest(landmark=landmark):
                result, output = self.run_validator(html)
                self.assertEqual(1, result)
                self.assertIn(landmark, output)

    def test_rejects_skip_link_that_does_not_target_main(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8").replace(
            'class="skip-link" href="#top"', 'class="skip-link" href="#work"'
        )

        result, output = self.run_validator(html)

        self.assertEqual(1, result)
        self.assertIn("skip link must target the main landmark", output)

    def test_stylesheet_wraps_mobile_navigation(self) -> None:
        css = (PROJECT_ROOT / "styles.css").read_text(encoding="utf-8")

        self.assertTrue(validate_site.has_mobile_navigation_wrap(css))
        self.assertFalse(
            validate_site.has_mobile_navigation_wrap(
                css.replace("flex-wrap: wrap;", "flex-wrap: nowrap;")
            )
        )

    def test_rejects_stylesheet_without_visible_focus_outline(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        css = (PROJECT_ROOT / "styles.css").read_text(encoding="utf-8").replace(
            ":focus-visible { outline: 2px solid var(--lime); outline-offset: 4px; }",
            ":focus-visible { outline: none; }",
        )

        result, output = self.run_validator(html, css)

        self.assertEqual(1, result)
        self.assertIn("visible :focus-visible outline", output)

    def test_rejects_reduced_motion_without_auto_scroll_behavior(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        css = (PROJECT_ROOT / "styles.css").read_text(encoding="utf-8").replace(
            "html { scroll-behavior: auto; }",
            "html { scroll-behavior: smooth; }",
        )

        result, output = self.run_validator(html, css)

        self.assertEqual(1, result)
        self.assertIn("html scroll-behavior to auto", output)

    def test_rejects_reduced_motion_without_disabled_transitions(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        css = (PROJECT_ROOT / "styles.css").read_text(encoding="utf-8").replace(
            "transition: none !important;",
            "transition: all 0.2s;",
        )

        result, output = self.run_validator(html, css)

        self.assertEqual(1, result)
        self.assertIn("universal transitions with none !important", output)

    def test_rejects_reduced_motion_without_disabled_animations(self) -> None:
        html = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
        css = (PROJECT_ROOT / "styles.css").read_text(encoding="utf-8").replace(
            "animation: none !important;",
            "animation: initial;",
        )

        result, output = self.run_validator(html, css)

        self.assertEqual(1, result)
        self.assertIn("universal animations with none !important", output)


if __name__ == "__main__":
    unittest.main()
