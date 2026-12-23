#!/usr/bin/env python3
"""Offline structural checks for the JSFG portfolio site."""

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import struct
import sys


ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
PROJECT_METRICS = ROOT / "data" / "project-metrics.v1.json"
MCP_RELEASE_METRICS = ROOT / "data" / "mcp-release-monitor-metrics.v1.json"
BAO_AGENT_METRICS = ROOT / "data" / "bao-agent-metrics.v1.json"
REQUIRED_EVIDENCE = {
    ROOT / "public" / "evidence" / "portfolio-desktop.png": (1440, 900),
    ROOT / "public" / "evidence" / "portfolio-mobile.png": (390, 844),
    ROOT / "public" / "evidence" / "portfolio-projects.png": (1440, 4000),
}
REQUIRED_SECTIONS = {"work", "method", "fit", "contact"}
CANONICAL_PROJECT_TITLES = (
    "Secure Task Extraction Agent",
    "Enterprise RAG Agent",
    "MCP Release Monitor",
)
PUBLISHED_REPOSITORY_URLS = {
    "https://github.com/ZephBuilds/enterprise-rag-agent",
    "https://github.com/ZephBuilds/bao-agent-demo",
    "https://github.com/ZephBuilds/mcp-release-monitor",
}
PRIVATE_MARKERS = (
    "/home/",
    "workspace-",
    "telegram bot",
    "discord server",
)


def css_blocks(css: str, header_pattern: str) -> list[str]:
    """Return balanced block bodies whose header matches ``header_pattern``."""
    blocks: list[str] = []
    for match in re.finditer(header_pattern, css, flags=re.I):
        opening_brace = css.find("{", match.end())
        if opening_brace == -1:
            continue
        depth = 1
        position = opening_brace + 1
        while position < len(css) and depth:
            if css[position] == "{":
                depth += 1
            elif css[position] == "}":
                depth -= 1
            position += 1
        if depth == 0:
            blocks.append(css[opening_brace + 1 : position - 1])
    return blocks


def declarations_by_selector(css: str) -> list[tuple[set[str], dict[str, str]]]:
    rules: list[tuple[set[str], dict[str, str]]] = []
    for selectors_text, declarations_text in re.findall(
        r"([^{}]+)\{([^{}]*)\}", css
    ):
        selectors = {selector.strip().casefold() for selector in selectors_text.split(",")}
        declarations = {
            name.strip().casefold(): re.sub(r"\s+", " ", value.strip().casefold())
            for name, value in re.findall(
                r"(?:^|;)\s*([\w-]+)\s*:\s*([^;]+)", declarations_text
            )
        }
        rules.append((selectors, declarations))
    return rules


class PortfolioParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.internal_links: list[str] = []
        self.stylesheets: list[str] = []
        self.viewport_contents: list[str | None] = []
        self.document_language: str | None = None
        self.landmarks = {tag: 0 for tag in ("header", "nav", "main", "footer")}
        self.element_tags_by_id: dict[str, str] = {}
        self.skip_link_targets: list[str] = []
        self.project_articles = 0
        self.disabled_controls = 0
        self.published_repository_links: set[str] = set()
        self.project_cards: list[dict[str, object]] = []
        self.current_project: dict[str, object] | None = None
        self.in_project_title = False
        self.project_proof_depth = 0
        self.current_proof: dict[str, list[str]] | None = None
        self.in_proof_value = False
        self.signal_list_depth = 0
        self.signal_list_count = 0
        self.current_signal: dict[str, list[str]] | None = None
        self.in_signal_value = False
        self.signals: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        element_id = values.get("id")
        if element_id:
            self.ids.add(element_id)
            self.element_tags_by_id[element_id] = tag
        if tag == "html":
            self.document_language = values.get("lang")
        if tag == "meta" and (values.get("name") or "").casefold() == "viewport":
            self.viewport_contents.append(values.get("content"))
        if tag in self.landmarks:
            self.landmarks[tag] += 1
        if tag == "a":
            href = values.get("href") or ""
            if href in PUBLISHED_REPOSITORY_URLS:
                self.published_repository_links.add(href)
            if href.startswith("#"):
                self.internal_links.append(href[1:])
            if "skip-link" in (values.get("class") or "").split():
                self.skip_link_targets.append(href[1:] if href.startswith("#") else "")
        if tag == "button" and "disabled" in values:
            self.disabled_controls += 1
        if tag == "link" and values.get("rel") == "stylesheet":
            href = values.get("href")
            if href:
                self.stylesheets.append(href)
        if tag == "ul" and "signal-list" in (values.get("class") or "").split():
            self.signal_list_depth = 1
            self.signal_list_count += 1
        elif self.signal_list_depth:
            self.signal_list_depth += 1
        if self.signal_list_depth and tag == "li":
            self.current_signal = {"value": [], "label": []}
        if self.current_signal is not None and tag == "strong":
            self.in_signal_value = True
        if tag == "article" and "project" in (values.get("class") or "").split():
            self.project_articles += 1
            self.current_project = {"title": [], "proofs": []}
        if self.current_project is not None and tag == "h3":
            self.in_project_title = True
        if self.current_project is not None and tag == "div":
            if "project-proof" in (values.get("class") or "").split():
                self.project_proof_depth = 1
            elif self.project_proof_depth:
                self.project_proof_depth += 1
        if self.project_proof_depth and tag == "span":
            self.current_proof = {"value": [], "label": []}
        if self.current_proof is not None and tag == "strong":
            self.in_proof_value = True

    def handle_data(self, data: str) -> None:
        if self.current_project is not None and self.in_project_title:
            title = self.current_project["title"]
            assert isinstance(title, list)
            title.append(data)
        if self.current_proof is not None:
            key = "value" if self.in_proof_value else "label"
            self.current_proof[key].append(data)
        if self.current_signal is not None:
            key = "value" if self.in_signal_value else "label"
            self.current_signal[key].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "strong":
            self.in_proof_value = False
            self.in_signal_value = False
        if tag == "li" and self.current_signal is not None:
            self.signals.append(
                (
                    " ".join("".join(self.current_signal["value"]).split()),
                    " ".join("".join(self.current_signal["label"]).split()),
                )
            )
            self.current_signal = None
        if tag == "span" and self.current_proof is not None:
            assert self.current_project is not None
            proofs = self.current_project["proofs"]
            assert isinstance(proofs, list)
            proofs.append(
                (
                    " ".join("".join(self.current_proof["value"]).split()),
                    " ".join("".join(self.current_proof["label"]).split()),
                )
            )
            self.current_proof = None
        if tag == "h3":
            self.in_project_title = False
        if tag == "div" and self.project_proof_depth:
            self.project_proof_depth -= 1
        if tag == "article" and self.current_project is not None:
            title = self.current_project["title"]
            assert isinstance(title, list)
            self.current_project["title"] = " ".join("".join(title).split())
            self.project_cards.append(self.current_project)
            self.current_project = None
        if self.signal_list_depth:
            self.signal_list_depth -= 1


def is_canonical_viewport(content: str | None) -> bool:
    """Return whether viewport directives equal the mobile baseline contract."""
    if content is None:
        return False
    directives: dict[str, str] = {}
    parts = content.split(",")
    for part in parts:
        name, separator, value = part.partition("=")
        if not separator:
            return False
        normalized_name = name.strip().casefold()
        if not normalized_name or normalized_name in directives:
            return False
        directives[normalized_name] = value.strip().casefold()
    initial_scale = directives.get("initial-scale", "")
    return (
        len(parts) == 2
        and directives.get("width") == "device-width"
        and re.fullmatch(r"1(?:\.0+)?", initial_scale) is not None
    )


def png_dimensions(path: Path) -> tuple[int, int]:
    """Read dimensions from a PNG IHDR header without external dependencies."""
    with path.open("rb") as image:
        header = image.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError("invalid PNG header")
    return struct.unpack(">II", header[16:24])


def has_mobile_navigation_wrap(css: str) -> bool:
    """Return whether narrow layouts place navigation on its own wrapped row."""
    mobile_blocks = css_blocks(css, r"@media\s*\(\s*max-width\s*:\s*560px\s*\)")
    for block in mobile_blocks:
        header_wrap = False
        navigation_row = False
        for selectors, declarations in declarations_by_selector(block):
            if ".site-header" in selectors:
                header_wrap = declarations.get("flex-wrap") == "wrap"
            if "nav" in selectors:
                navigation_row = declarations.get("flex-basis") == "100%"
        if header_wrap and navigation_row:
            return True
    return False


def main() -> int:
    errors: list[str] = []
    reduced_motion_scroll = False
    reduced_motion_transition = False
    reduced_motion_animation = False
    mobile_navigation_wrap = False
    enterprise_rag_test_total: int | None = None
    mcp_release_test_total: int | None = None
    bao_agent_test_total: int | None = None
    for evidence_path, expected_dimensions in REQUIRED_EVIDENCE.items():
        try:
            evidence_label = evidence_path.relative_to(ROOT)
        except ValueError:
            evidence_label = evidence_path
        try:
            actual_dimensions = png_dimensions(evidence_path)
        except OSError as error:
            errors.append(f"missing evidence image {evidence_label}: {error}")
        except ValueError as error:
            errors.append(f"invalid evidence image {evidence_label}: {error}")
        else:
            if actual_dimensions != expected_dimensions:
                errors.append(
                    f"evidence image {evidence_label} must be "
                    f"{expected_dimensions[0]}x{expected_dimensions[1]}, found "
                    f"{actual_dimensions[0]}x{actual_dimensions[1]}"
                )
    try:
        metrics = json.loads(PROJECT_METRICS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        errors.append(f"invalid project metrics: {error}")
    else:
        if not isinstance(metrics, dict):
            errors.append("project metrics must be a JSON object")
        else:
            if metrics.get("schema_version") != 1:
                errors.append("project metrics schema_version must be 1")
            if metrics.get("project") != "enterprise-rag-agent":
                errors.append("project metrics must describe enterprise-rag-agent")
            test_total = metrics.get("test_total")
            if (
                isinstance(test_total, bool)
                or not isinstance(test_total, int)
                or test_total < 1
            ):
                errors.append("project metrics test_total must be a positive integer")
            else:
                enterprise_rag_test_total = test_total

    try:
        mcp_metrics = json.loads(MCP_RELEASE_METRICS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        errors.append(f"invalid MCP Release Monitor metrics: {error}")
    else:
        if not isinstance(mcp_metrics, dict):
            errors.append("MCP Release Monitor metrics must be a JSON object")
        else:
            if mcp_metrics.get("schema_version") != 1:
                errors.append("MCP Release Monitor metrics schema_version must be 1")
            if mcp_metrics.get("project") != "mcp-release-monitor":
                errors.append("MCP Release Monitor metrics must describe mcp-release-monitor")
            test_total = mcp_metrics.get("test_total")
            if (
                isinstance(test_total, bool)
                or not isinstance(test_total, int)
                or test_total < 1
            ):
                errors.append("MCP Release Monitor metrics test_total must be a positive integer")
            else:
                mcp_release_test_total = test_total

    try:
        bao_metrics = json.loads(BAO_AGENT_METRICS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        errors.append(f"invalid Secure Task Extraction Agent metrics: {error}")
    else:
        if not isinstance(bao_metrics, dict):
            errors.append("Secure Task Extraction Agent metrics must be a JSON object")
        else:
            if bao_metrics.get("schema_version") != 1:
                errors.append("Secure Task Extraction Agent metrics schema_version must be 1")
            if bao_metrics.get("project") != "bao-agent-demo":
                errors.append("Secure Task Extraction Agent metrics must describe bao-agent-demo")
            test_total = bao_metrics.get("test_total")
            if (
                isinstance(test_total, bool)
                or not isinstance(test_total, int)
                or test_total < 1
            ):
                errors.append("Secure Task Extraction Agent metrics test_total must be a positive integer")
            else:
                bao_agent_test_total = test_total

    html = INDEX.read_text(encoding="utf-8")
    parser = PortfolioParser()
    parser.feed(html)

    if parser.document_language != "en":
        errors.append("document language must be en")
    if len(parser.viewport_contents) != 1 or not is_canonical_viewport(
        parser.viewport_contents[0] if parser.viewport_contents else None
    ):
        errors.append(
            "expected exactly one canonical viewport meta with "
            "width=device-width, initial-scale=1"
        )
    for landmark in ("header", "main", "footer"):
        if parser.landmarks[landmark] != 1:
            errors.append(
                f"expected exactly one {landmark} landmark, "
                f"found {parser.landmarks[landmark]}"
            )
    if parser.landmarks["nav"] < 1:
        errors.append("expected at least one nav landmark")
    if len(parser.skip_link_targets) != 1:
        errors.append(
            f"expected exactly one skip link, found {len(parser.skip_link_targets)}"
        )
    elif parser.element_tags_by_id.get(parser.skip_link_targets[0]) != "main":
        errors.append("skip link must target the main landmark")

    missing_sections = REQUIRED_SECTIONS - parser.ids
    if missing_sections:
        errors.append(f"missing sections: {', '.join(sorted(missing_sections))}")
    broken_anchors = sorted(set(parser.internal_links) - parser.ids)
    if broken_anchors:
        errors.append(f"broken internal anchors: {', '.join(broken_anchors)}")
    for stylesheet in parser.stylesheets:
        stylesheet_path = ROOT / stylesheet
        if not stylesheet_path.is_file():
            errors.append(f"missing stylesheet: {stylesheet}")
            continue
        css = re.sub(
            r"/\*.*?\*/", "", stylesheet_path.read_text(encoding="utf-8"), flags=re.S
        )
        focus_rules = re.findall(r"([^{}]*:focus-visible[^{}]*)\{([^{}]*)\}", css)
        if not any(
            any(
                value.strip().casefold() not in {"none", "0", "unset"}
                for value in re.findall(
                    r"(?:^|;)\s*outline\s*:\s*([^;]+)", declarations
                )
            )
            for _, declarations in focus_rules
        ):
            errors.append("stylesheets must define a visible :focus-visible outline")
        if has_mobile_navigation_wrap(css):
            mobile_navigation_wrap = True
        reduced_motion_blocks = css_blocks(
            css, r"@media\s*\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)"
        )
        for block in reduced_motion_blocks:
            for selectors, declarations in declarations_by_selector(block):
                if "html" in selectors and declarations.get("scroll-behavior") == "auto":
                    reduced_motion_scroll = True
                if {"*", "*::before", "*::after"}.issubset(selectors):
                    if declarations.get("transition") == "none !important":
                        reduced_motion_transition = True
                    if declarations.get("animation") == "none !important":
                        reduced_motion_animation = True
    if not reduced_motion_scroll:
        errors.append(
            "reduced-motion styles must set html scroll-behavior to auto"
        )
    if not reduced_motion_transition:
        errors.append(
            "reduced-motion styles must disable universal transitions with none !important"
        )
    if not reduced_motion_animation:
        errors.append(
            "reduced-motion styles must disable universal animations with none !important"
        )
    if not mobile_navigation_wrap:
        errors.append("mobile styles must wrap primary navigation onto its own row")
    expected_case_study_total = len(CANONICAL_PROJECT_TITLES)
    if parser.project_articles != expected_case_study_total:
        errors.append(
            f"expected {expected_case_study_total} project cards, "
            f"found {parser.project_articles}"
        )
    missing_repository_links = (
        PUBLISHED_REPOSITORY_URLS - parser.published_repository_links
    )
    if missing_repository_links:
        errors.append(
            "missing published repository links: "
            + ", ".join(sorted(missing_repository_links))
        )
    expected_disabled_controls = (
        expected_case_study_total - len(PUBLISHED_REPOSITORY_URLS)
    )
    if parser.disabled_controls != expected_disabled_controls:
        errors.append(
            f"expected {expected_disabled_controls} publication-gated controls, "
            f"found {parser.disabled_controls}"
        )
    canonical_test_totals = (
        enterprise_rag_test_total,
        bao_agent_test_total,
        mcp_release_test_total,
    )
    if all(total is not None for total in canonical_test_totals):
        aggregate_test_total = sum(
            total for total in canonical_test_totals if total is not None
        )
        passing_test_signals = [
            signal for signal in parser.signals if signal[1] == "passing tests"
        ]
        expected_signal = (str(aggregate_test_total), "passing tests")
        if parser.signal_list_count != 1 or passing_test_signals != [expected_signal]:
            errors.append(
                "engineering signals must show exactly one aggregate of "
                f"{aggregate_test_total} passing tests derived from canonical metrics"
            )
    case_study_signals = [
        signal for signal in parser.signals if signal[1] == "portfolio case studies"
    ]
    expected_case_study_signal = (
        str(expected_case_study_total),
        "portfolio case studies",
    )
    if case_study_signals != [expected_case_study_signal]:
        errors.append(
            "engineering signals must show exactly one aggregate of "
            f"{expected_case_study_total} portfolio case studies derived from "
            "canonical project titles"
        )
    enterprise_rag_cards = [
        card for card in parser.project_cards if card["title"] == "Enterprise RAG Agent"
    ]
    if len(enterprise_rag_cards) != 1:
        errors.append(
            "expected exactly one Enterprise RAG Agent project card, "
            f"found {len(enterprise_rag_cards)}"
        )
    elif enterprise_rag_test_total is not None:
        expected_test_proof = (
            f"{enterprise_rag_test_total}/{enterprise_rag_test_total}",
            "tests",
        )
        test_proofs = [
            proof
            for proof in enterprise_rag_cards[0]["proofs"]
            if proof[1] == "tests"
        ]
        if test_proofs != [expected_test_proof]:
            errors.append(
                "Enterprise RAG Agent must show exactly "
                f"{expected_test_proof[0]} tests in project proof"
            )
    mcp_release_cards = [
        card for card in parser.project_cards if card["title"] == "MCP Release Monitor"
    ]
    if len(mcp_release_cards) != 1:
        errors.append(
            "expected exactly one MCP Release Monitor project card, "
            f"found {len(mcp_release_cards)}"
        )
    elif mcp_release_test_total is not None:
        expected_test_proof = (
            f"{mcp_release_test_total}/{mcp_release_test_total}",
            "tests",
        )
        test_proofs = [
            proof for proof in mcp_release_cards[0]["proofs"] if proof[1] == "tests"
        ]
        if test_proofs != [expected_test_proof]:
            errors.append(
                "MCP Release Monitor must show exactly "
                f"{expected_test_proof[0]} tests in project proof"
            )
    bao_agent_cards = [
        card for card in parser.project_cards if card["title"] == "Secure Task Extraction Agent"
    ]
    if len(bao_agent_cards) != 1:
        errors.append(
            "expected exactly one Secure Task Extraction Agent project card, "
            f"found {len(bao_agent_cards)}"
        )
    elif bao_agent_test_total is not None:
        expected_test_proof = (
            f"{bao_agent_test_total}/{bao_agent_test_total}",
            "tests",
        )
        test_proofs = [
            proof for proof in bao_agent_cards[0]["proofs"] if proof[1] == "tests"
        ]
        if test_proofs != [expected_test_proof]:
            errors.append(
                "Secure Task Extraction Agent must show exactly "
                f"{expected_test_proof[0]} tests in project proof"
            )
    for marker in PRIVATE_MARKERS:
        if marker.casefold() in html.casefold():
            errors.append(f"private marker present: {marker}")

    if errors:
        for message in errors:
            print(f"FAIL: {message}")
        return 1
    print(
        "PASS: structure, viewport, accessibility, anchors, assets, project cards, "
        "derived aggregate test total, Enterprise RAG, Secure Task Extraction Agent, and MCP Release Monitor "
        "test proofs, publication gates, "
        "reduced motion, privacy"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
