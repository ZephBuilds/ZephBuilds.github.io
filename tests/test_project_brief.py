import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_BRIEF = PROJECT_ROOT / "docs" / "PROJECT_BRIEF.md"
INDEX = PROJECT_ROOT / "index.html"
CANONICAL_PROJECT_TITLES = (
    "Enterprise RAG Agent",
    "Secure Task Extraction Agent",
    "MCP Release Monitor",
)


class ProjectBriefContractTest(unittest.TestCase):
    def test_declares_three_canonical_projects_exactly_once(self) -> None:
        brief = PROJECT_BRIEF.read_text(encoding="utf-8")

        self.assertNotRegex(
            brief, re.compile(r"\btwo\s+(?:projects|case studies)\b", re.IGNORECASE)
        )
        self.assertIn("The three projects demonstrate", brief)
        for title in CANONICAL_PROJECT_TITLES:
            self.assertEqual(1, brief.count(title), f"expected one mention of {title}")

    def test_each_project_declares_business_problem_and_verifiable_control(self) -> None:
        brief = PROJECT_BRIEF.read_text(encoding="utf-8")

        for title in CANONICAL_PROJECT_TITLES:
            project = re.search(
                rf"(?ms)^- \*\*{re.escape(title)}\*\*\s*$\n"
                rf"(?P<body>.*?)(?=^- \*\*|^## |\Z)",
                brief,
            )
            self.assertIsNotNone(project, f"missing structured entry for {title}")
            body = project.group("body")
            for field in ("Business problem", "Verifiable control"):
                self.assertRegex(
                    body,
                    rf"(?m)^  - \*\*{field}:\*\* \S.+$",
                    f"{title} must declare a non-empty {field.lower()}",
                )

    def test_each_brief_business_problem_is_visible_in_its_project_card(self) -> None:
        brief = PROJECT_BRIEF.read_text(encoding="utf-8")
        html = INDEX.read_text(encoding="utf-8")

        project_cards = re.findall(
            r'(?ms)<article class="project[^"]*">.*?</article>', html
        )

        for title in CANONICAL_PROJECT_TITLES:
            project = re.search(
                rf"(?ms)^- \*\*{re.escape(title)}\*\*\s*$\n"
                rf"(?P<body>.*?)(?=^- \*\*|^## |\Z)",
                brief,
            )
            self.assertIsNotNone(project, f"missing structured entry for {title}")
            problem = re.search(
                r"(?ms)^  - \*\*Business problem:\*\* (?P<text>.*?)(?=^  - \*\*|\Z)",
                project.group("body"),
            )
            self.assertIsNotNone(problem, f"missing business problem for {title}")
            canonical_problem = " ".join(problem.group("text").split())

            matching_cards = [
                card for card in project_cards if f"<h3>{title}</h3>" in card
            ]
            self.assertEqual(
                1,
                len(matching_cards),
                f"expected exactly one project card for {title}",
            )
            card_text = " ".join(
                re.sub(r"<[^>]+>", " ", matching_cards[0]).split()
            )

            self.assertIn(f"Business problem: {canonical_problem}", card_text)

    def test_each_project_has_a_reviewer_case_study(self) -> None:
        html = INDEX.read_text(encoding="utf-8")

        self.assertEqual(3, html.count("Reviewer case study"))
        for project_id in ("rag", "bao", "mcp"):
            self.assertEqual(
                1,
                html.count(f'id="{project_id}-case-study-title"'),
                f"expected one reviewer case study for {project_id}",
            )

    def test_role_fit_is_visible_and_matches_brief(self) -> None:
        brief = PROJECT_BRIEF.read_text(encoding="utf-8")
        html = INDEX.read_text(encoding="utf-8")

        self.assertIn("## Role fit", brief)
        self.assertIn('id="fit"', html)
        for capability in (
            "AI agent engineering",
            "RAG and evaluation",
            "Python automation",
        ):
            self.assertIn(capability, brief)
            self.assertIn(capability, html)

    def test_reviewer_path_is_visible_and_documented(self) -> None:
        brief = PROJECT_BRIEF.read_text(encoding="utf-8")
        html = INDEX.read_text(encoding="utf-8")

        self.assertIn("## Reviewer path", brief)
        self.assertIn('id="review"', html)
        self.assertIn("Verify the portfolio in three minutes.", html)
        self.assertEqual(1, html.count("python3 scripts/verify.py"))
        for step in ("Inspect", "Reproduce", "Challenge"):
            self.assertIn(step, html)


if __name__ == "__main__":
    unittest.main()
