#!/usr/bin/env python3
"""Capture deterministic full-page and projects evidence from the local portfolio."""

from __future__ import annotations

import argparse
import contextlib
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs, urlsplit
import zlib


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "public" / "evidence"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MIN_PNG_BYTES = 1024
VIEWS = (
    ("desktop", 1440, 900, "/"),
    ("mobile", 390, 844, "/"),
    ("projects", 1440, 4000, "/?evidence=projects#work"),
)

PROJECTS_CAPTURE_STYLE = b"""<style data-visual-evidence="projects">
header, .hero, .method, .contact, footer { display: none !important; }
.work { padding-top: 2rem !important; padding-bottom: 2rem !important; }
</style>"""


def runtime_parent(firefox: str) -> Path:
    """Return a temporary base visible to the selected Firefox package."""

    executable = Path(shutil.which(firefox) or firefox)
    try:
        launcher = executable.read_text(encoding="utf-8", errors="ignore")
    except (OSError, UnicodeError):
        launcher = ""
    is_snap = str(executable).startswith("/snap/") or "/snap/bin/firefox" in launcher
    if is_snap:
        snap_common = Path.home() / "snap" / "firefox" / "common"
        if not snap_common.is_dir():
            raise RuntimeError(
                "Snap Firefox runtime directory is unavailable: " f"{snap_common}"
            )
        return snap_common
    return ROOT


class _QuietStaticHandler(SimpleHTTPRequestHandler):
    """Serve only the project checkout without logging local requests."""

    def do_GET(self) -> None:
        """Serve a capture-only, focal rendering without changing the site."""

        request = urlsplit(self.path)
        if request.path == "/" and parse_qs(request.query).get("evidence") == [
            "projects"
        ]:
            document = (Path(self.directory) / "index.html").read_bytes()
            document = document.replace(b"</head>", PROJECTS_CAPTURE_STYLE + b"</head>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(document)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(document)
            return
        super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        pass


@contextlib.contextmanager
def serve_checkout(root: Path = ROOT):
    """Serve ``root`` on loopback using an OS-assigned ephemeral port."""

    handler = partial(_QuietStaticHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(
        target=server.serve_forever,
        name="portfolio-visual-evidence",
        daemon=True,
    )
    thread.start()
    try:
        yield server.server_address
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        if thread.is_alive():
            raise RuntimeError("local screenshot server did not stop")


def validate_png(path: Path, expected_width: int, expected_height: int) -> None:
    """Reject empty, malformed, truncated, or wrongly sized PNG evidence."""

    data = path.read_bytes()
    if len(data) < MIN_PNG_BYTES:
        raise ValueError(f"PNG is unexpectedly small ({len(data)} bytes): {path}")
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError(f"file is not a PNG: {path}")

    offset = len(PNG_SIGNATURE)
    dimensions: tuple[int, int] | None = None
    saw_end = False
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError(f"PNG contains a truncated chunk: {path}")
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        chunk_end = offset + 12 + length
        if chunk_end > len(data):
            raise ValueError(f"PNG contains a truncated chunk: {path}")
        payload = data[offset + 8 : offset + 8 + length]
        recorded_crc = struct.unpack(">I", data[offset + 8 + length : chunk_end])[0]
        calculated_crc = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
        if recorded_crc != calculated_crc:
            raise ValueError(f"PNG contains a corrupt chunk: {path}")
        if chunk_type == b"IHDR":
            if length != 13 or dimensions is not None:
                raise ValueError(f"PNG has an invalid IHDR chunk: {path}")
            dimensions = struct.unpack(">II", payload[:8])
        if chunk_type == b"IEND":
            saw_end = True
            if chunk_end != len(data):
                raise ValueError(f"PNG contains data after IEND: {path}")
        offset = chunk_end

    if not saw_end or dimensions is None:
        raise ValueError(f"PNG is missing required chunks: {path}")
    expected = (expected_width, expected_height)
    if dimensions != expected:
        raise ValueError(
            f"PNG dimensions are {dimensions[0]}x{dimensions[1]}, "
            f"expected {expected_width}x{expected_height}: {path}"
        )


def capture_view(
    firefox: str,
    url: str,
    output: Path,
    width: int,
    height: int,
    profile: Path,
) -> None:
    """Capture one viewport with an isolated Firefox profile."""

    command = (
        firefox,
        "--headless",
        "--new-instance",
        "--profile",
        str(profile),
        "--window-size",
        f"{width},{height}",
        "--screenshot",
        str(output),
        url,
    )
    result = subprocess.run(
        command,
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=45,
        env={**os.environ, "MOZ_HEADLESS": "1"},
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(
            f"Firefox capture failed with exit {result.returncode}"
            + (f": {detail}" if detail else "")
        )
    if not output.is_file():
        raise RuntimeError(f"Firefox did not create screenshot: {output}")
    validate_png(output, width, height)


def capture_evidence(firefox: str, output_directory: Path) -> tuple[Path, ...]:
    """Capture and validate all views before replacing public evidence."""

    output_directory.mkdir(parents=True, exist_ok=True)
    # Snap cannot read hidden ~/.openclaw paths or the host's private /tmp.
    # Conventional Firefox uses the checkout, while Snap stages in its own
    # automatically confined user-data directory. Both locations are removed.
    with tempfile.TemporaryDirectory(
        prefix="portfolio-evidence-", dir=runtime_parent(firefox)
    ) as temporary:
        temporary_root = Path(temporary)
        staged = temporary_root / "screenshots"
        staged.mkdir()
        with serve_checkout() as address:
            origin = f"http://{address[0]}:{address[1]}"
            for name, width, height, path in VIEWS:
                profile = temporary_root / f"profile-{name}"
                profile.mkdir()
                capture_view(
                    firefox,
                    f"{origin}{path}",
                    staged / f"portfolio-{name}.png",
                    width,
                    height,
                    profile,
                )

        publications = []
        for name, _width, _height, _path in VIEWS:
            destination = output_directory / f"portfolio-{name}.png"
            pending = output_directory / f".{destination.name}.pending"
            backup = output_directory / f".{destination.name}.backup"
            shutil.copyfile(staged / destination.name, pending)
            backup.unlink(missing_ok=True)
            if destination.exists():
                shutil.copyfile(destination, backup)
            publications.append((pending, destination, backup))

        replaced = []
        try:
            for pending, destination, _backup in publications:
                os.replace(pending, destination)
                replaced.append(destination)
        except OSError as publish_error:
            for _pending, destination, backup in publications:
                try:
                    if backup.exists():
                        os.replace(backup, destination)
                    elif destination in replaced:
                        destination.unlink(missing_ok=True)
                except OSError as rollback_error:
                    publish_error.add_note(
                        f"failed to restore {destination}: {rollback_error}"
                    )
            raise
        finally:
            active_error = sys.exception()
            cleanup_error = None
            for pending, _destination, backup in publications:
                for temporary_path in (pending, backup):
                    try:
                        temporary_path.unlink(missing_ok=True)
                    except OSError as error:
                        note = f"failed to remove {temporary_path}: {error}"
                        if active_error is not None:
                            active_error.add_note(note)
                        elif cleanup_error is None:
                            cleanup_error = error
                        else:
                            cleanup_error.add_note(note)
            if cleanup_error is not None:
                raise cleanup_error
    return tuple(destination for _pending, destination, _backup in publications)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Capture sanitized local portfolio and projects evidence."
    )
    parser.add_argument(
        "--firefox",
        default=shutil.which("firefox"),
        help="Firefox executable (default: resolve firefox from PATH)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="evidence directory (default: public/evidence)",
    )
    args = parser.parse_args(argv)
    if not args.firefox:
        parser.error("Firefox was not found on PATH; pass --firefox PATH")

    try:
        outputs = capture_evidence(args.firefox, args.output.resolve())
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            lines = note.splitlines()
            if note.endswith(("\n", "\r")):
                lines.append("")
            for line in lines:
                print(f"NOTE: {line}", file=sys.stderr)
        return 1

    for output in outputs:
        relative = output.relative_to(ROOT) if output.is_relative_to(ROOT) else output
        print(f"PASS: {relative} is a validated PNG")
    return 0


if __name__ == "__main__":
    sys.exit(main())
