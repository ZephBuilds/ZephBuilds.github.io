#!/usr/bin/env python3
"""Run the complete offline portfolio verification, stopping on first failure."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE_CHECKS = (
    (
        "enterprise-rag-agent",
        "../enterprise-rag-agent",
        (sys.executable, "scripts/sync_project_metrics.py"),
    ),
    (
        "bao-agent-demo",
        "../bao-agent-demo",
        (
            sys.executable,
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
    ),
    (
        "mcp-release-monitor",
        "../mcp-release-monitor",
        (
            sys.executable,
            "scripts/sync_project_metrics.py",
            "--source",
            "../mcp-release-monitor",
            "--metrics",
            "data/mcp-release-monitor-metrics.v1.json",
            "--project",
            "mcp-release-monitor",
        ),
    ),
)
REQUIRED_COMMANDS = (
    (sys.executable, "scripts/validate_site.py"),
    (sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"),
)
# Flat inventory retained for tests that enforce read-only verification.
COMMANDS = tuple(check[2] for check in SOURCE_CHECKS) + REQUIRED_COMMANDS


def available_commands():
    """Yield source-backed or standalone checks for every metrics artifact."""
    for project, source, command in SOURCE_CHECKS:
        source_path = (ROOT / source).resolve()
        if not source_path.is_dir():
            print(
                f"SKIP: source verification for {project}; checkout not found at "
                f"{source_path} (versioned metrics remain validated)",
                flush=True,
            )
            yield command + ("--artifact-only",)
        else:
            yield command
    yield from REQUIRED_COMMANDS


def main() -> int:
    for command in available_commands():
        try:
            result = subprocess.run(command, cwd=ROOT, check=False)
        except OSError as error:
            print(f"ERROR: cannot run {command[0]}: {error}", file=sys.stderr)
            return 127
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
