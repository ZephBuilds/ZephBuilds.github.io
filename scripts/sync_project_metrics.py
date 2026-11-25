#!/usr/bin/env python3
"""Check or update portfolio metrics from a local Python test project."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT.parent / "enterprise-rag-agent"
DEFAULT_METRICS = ROOT / "data" / "project-metrics.v1.json"
PROVENANCE_BY_FRAMEWORK = {
    "unittest": {
        "strategy": "unittest-discovery",
        "command": "PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -p test*.py",
    },
    "pytest": {
        "strategy": "pytest-collection",
        "command": "PYTHONDONTWRITEBYTECODE=1 python -m pytest --collect-only -q -p no:cacheprovider",
    },
}
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def _unittest_ids(suite: unittest.TestSuite) -> list[str]:
    identifiers: list[str] = []
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            identifiers.extend(_unittest_ids(test))
        else:
            identifiers.append(test.id())
    return identifiers


def discover_test_inventory(source: Path) -> list[str]:
    """Return stable IDs for tests discoverable by unittest in ``source``."""
    source = source.resolve()
    tests_directory = source / "tests"
    source_directory = source / "src"
    if not tests_directory.is_dir():
        raise ValueError(f"tests directory not found: {tests_directory}")

    original_path = sys.path.copy()
    original_bytecode_setting = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(source_directory))
        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=str(tests_directory),
            pattern="test*.py",
            top_level_dir=str(tests_directory),
        )
    finally:
        sys.path[:] = original_path
        sys.dont_write_bytecode = original_bytecode_setting

    if loader.errors:
        raise ValueError("unittest discovery failed:\n" + "\n".join(loader.errors))
    identifiers = _unittest_ids(suite)
    if not identifiers:
        raise ValueError(f"no unittest tests discovered in: {tests_directory}")
    return identifiers


def discover_pytest_inventory(source: Path) -> list[str]:
    """Return stable node IDs collected by the source project's pytest."""
    source = source.resolve()
    tests_directory = source / "tests"
    if not tests_directory.is_dir():
        raise ValueError(f"tests directory not found: {tests_directory}")

    collector = """
import json
import pytest

class Collector:
    def pytest_collection_finish(self, session):
        node_ids = [item.nodeid.replace(chr(92), \"/\") for item in session.items]
        print(\"PORTFOLIO_TEST_INVENTORY=\" + json.dumps(node_ids))

raise SystemExit(pytest.main([\"--collect-only\", \"-q\", \"-p\", \"no:cacheprovider\"], plugins=[Collector()]))
"""
    python_path = [source, source / "src", source / ".deps"]
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONPATH"] = os.pathsep.join(
        str(path) for path in python_path if path.is_dir()
    )
    result = subprocess.run(
        (sys.executable, "-c", collector),
        cwd=source,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    marker = "PORTFOLIO_TEST_INVENTORY="
    inventories = [
        line.removeprefix(marker)
        for line in result.stdout.splitlines()
        if line.startswith(marker)
    ]
    if result.returncode != 0 or len(inventories) != 1:
        details = (result.stderr or result.stdout).strip()
        raise ValueError(f"pytest collection failed:\n{details}")
    try:
        identifiers = json.loads(inventories[0])
    except json.JSONDecodeError as error:
        raise ValueError("invalid pytest collection inventory") from error
    if not isinstance(identifiers, list) or not all(
        isinstance(identifier, str) and identifier for identifier in identifiers
    ):
        raise ValueError("invalid pytest collection inventory")
    if not identifiers:
        raise ValueError(f"no pytest tests collected in: {tests_directory}")
    return identifiers


def inventory_sha256(identifiers: list[str]) -> str:
    """Hash a deterministic, path-independent test inventory."""
    payload = "\n".join(sorted(identifiers)) + "\n"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def expected_metrics(
    project: str, framework: str, identifiers: list[str]
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "project": project,
        "test_total": len(identifiers),
        "provenance": {
            **PROVENANCE_BY_FRAMEWORK[framework],
            "test_inventory_sha256": inventory_sha256(identifiers),
        },
    }


def validate_artifact(
    metrics: object, expected_project: str, expected_framework: str
) -> str | None:
    """Return an error for malformed standalone metrics, otherwise ``None``."""
    if not isinstance(metrics, dict):
        return "metrics must be a JSON object"
    if set(metrics) != {"schema_version", "project", "test_total", "provenance"}:
        return "metrics fields do not match the v1 provenance contract"
    if metrics["schema_version"] != 1:
        return "schema_version must be 1"
    if not isinstance(metrics["project"], str) or not metrics["project"]:
        return "project must be a non-empty string"
    if metrics["project"] != expected_project:
        return f"project must be {expected_project}"
    if (
        not isinstance(metrics["test_total"], int)
        or isinstance(metrics["test_total"], bool)
        or metrics["test_total"] < 1
    ):
        return "test_total must be a positive integer"
    provenance = metrics["provenance"]
    if not isinstance(provenance, dict) or set(provenance) != {
        "strategy",
        "command",
        "test_inventory_sha256",
    }:
        return "provenance fields do not match the v1 contract"
    matching_contracts = [
        contract
        for contract in PROVENANCE_BY_FRAMEWORK.values()
        if provenance.get("strategy") == contract["strategy"]
    ]
    if len(matching_contracts) != 1:
        return "provenance strategy is not supported"
    if matching_contracts[0] != PROVENANCE_BY_FRAMEWORK[expected_framework]:
        return f"provenance strategy must match {expected_framework}"
    if provenance.get("command") != matching_contracts[0]["command"]:
        return "provenance command does not match its strategy"
    digest = provenance.get("test_inventory_sha256")
    if not isinstance(digest, str) or SHA256_PATTERN.fullmatch(digest) is None:
        return "test_inventory_sha256 must be a lowercase SHA-256 digest"
    return None


def serialized_metrics(metrics: dict[str, object]) -> str:
    return json.dumps(metrics, indent=2, ensure_ascii=False) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check or update a portfolio project's discovered test metric."
    )
    parser.add_argument(
        "--framework",
        choices=("unittest", "pytest"),
        default="unittest",
        help="test collector used by the source project",
    )
    parser.add_argument(
        "--project",
        default="enterprise-rag-agent",
        help="stable project identifier recorded in the metrics file",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
        help="source project containing tests/ and optionally src/",
    )
    parser.add_argument(
        "--metrics",
        type=Path,
        default=DEFAULT_METRICS,
        help="portfolio metrics JSON path",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="replace the metrics file with deterministic discovered values",
    )
    parser.add_argument(
        "--artifact-only",
        action="store_true",
        help="validate versioned metrics provenance without a source checkout",
    )
    return parser


def main(arguments: list[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    if options.write and options.artifact_only:
        print("ERROR: --write and --artifact-only cannot be combined", file=sys.stderr)
        return 2

    if options.artifact_only:
        try:
            actual = json.loads(options.metrics.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            print(f"ERROR: invalid metrics file: {error}", file=sys.stderr)
            return 2
        artifact_error = validate_artifact(
            actual, options.project, options.framework
        )
        if artifact_error:
            print(f"ERROR: invalid metrics provenance: {artifact_error}", file=sys.stderr)
            return 2
        print(f"PASS: standalone metrics provenance is valid ({options.metrics})")
        return 0

    try:
        identifiers = (
            discover_pytest_inventory(options.source)
            if options.framework == "pytest"
            else discover_test_inventory(options.source)
        )
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    expected = expected_metrics(options.project, options.framework, identifiers)
    total = len(identifiers)
    if options.write:
        try:
            options.metrics.parent.mkdir(parents=True, exist_ok=True)
            options.metrics.write_text(serialized_metrics(expected), encoding="utf-8")
        except OSError as error:
            print(f"ERROR: cannot write metrics: {error}", file=sys.stderr)
            return 2
        print(f"UPDATED: {options.metrics} (test_total={total})")
        return 0

    try:
        actual = json.loads(options.metrics.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        print(f"ERROR: invalid metrics file: {error}", file=sys.stderr)
        return 2
    if actual != expected:
        print(
            f"MISMATCH: {options.metrics} does not match discovered test_total={total}",
            file=sys.stderr,
        )
        return 1

    print(f"PASS: metrics match {total} discovered tests ({options.framework})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
