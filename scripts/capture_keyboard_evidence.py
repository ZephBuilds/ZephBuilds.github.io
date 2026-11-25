#!/usr/bin/env python3
"""Capture reproducible keyboard-focus evidence with Firefox WebDriver."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import capture_visual_evidence as visual


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "public" / "evidence" / "portfolio-keyboard-focus.png"
TAB = "\ue004"


def available_port() -> int:
    """Reserve and release a loopback port for the short-lived driver."""

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def request_json(
    endpoint: str, method: str = "GET", payload: object | None = None
) -> dict[str, object]:
    """Send one WebDriver request and return its JSON response."""

    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        endpoint,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            document = json.load(response)
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"WebDriver HTTP {error.code} from {endpoint}: {detail}"
        ) from error
    if not isinstance(document, dict):
        raise RuntimeError(f"invalid WebDriver response from {endpoint}")
    return document


def wait_for_driver(origin: str, process: subprocess.Popen[str]) -> None:
    """Wait briefly for geckodriver or report its startup failure."""

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = process.stderr.read().strip() if process.stderr else ""
            raise RuntimeError(
                f"geckodriver exited with {process.returncode}"
                + (f": {detail}" if detail else "")
            )
        try:
            status = request_json(f"{origin}/status")
        except (OSError, URLError):
            time.sleep(0.1)
            continue
        if status.get("value"):
            return
    raise RuntimeError("geckodriver did not become ready within 10 seconds")


def capture(
    firefox: str | None, geckodriver: str, output: Path
) -> dict[str, object]:
    """Tab to the skip link, verify its focus style, and save a screenshot."""

    port = available_port()
    driver_origin = f"http://127.0.0.1:{port}"
    driver = subprocess.Popen(
        (geckodriver, "--host", "127.0.0.1", "--port", str(port)),
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    session_id = None
    try:
        wait_for_driver(driver_origin, driver)
        firefox_options: dict[str, object] = {"args": ["-headless"]}
        if firefox:
            firefox_options["binary"] = firefox
        session = request_json(
            f"{driver_origin}/session",
            "POST",
            {
                "capabilities": {
                    "alwaysMatch": {
                        "browserName": "firefox",
                        "moz:firefoxOptions": firefox_options,
                    }
                }
            },
        )
        value = session.get("value")
        if not isinstance(value, dict) or not isinstance(value.get("sessionId"), str):
            raise RuntimeError("geckodriver did not return a session id")
        session_id = value["sessionId"]
        session_origin = f"{driver_origin}/session/{session_id}"

        request_json(
            f"{session_origin}/window/rect",
            "POST",
            {"width": 1440, "height": 900},
        )
        with visual.serve_checkout() as address:
            request_json(
                f"{session_origin}/url",
                "POST",
                {"url": f"http://{address[0]}:{address[1]}/"},
            )
            request_json(
                f"{session_origin}/actions",
                "POST",
                {
                    "actions": [
                        {
                            "type": "key",
                            "id": "keyboard",
                            "actions": [
                                {"type": "keyDown", "value": TAB},
                                {"type": "keyUp", "value": TAB},
                            ],
                        }
                    ]
                },
            )
            script = """
const element = document.activeElement;
const style = getComputedStyle(element);
const rect = element.getBoundingClientRect();
return {
  tag: element.tagName,
  className: element.className,
  text: element.textContent.trim(),
  href: element.getAttribute('href'),
  outlineStyle: style.outlineStyle,
  outlineWidth: style.outlineWidth,
  visible: rect.width > 0 && rect.height > 0 && rect.bottom > 0
};
"""
            focus_response = request_json(
                f"{session_origin}/execute/sync",
                "POST",
                {"script": script, "args": []},
            )
            focus = focus_response.get("value")
            if not isinstance(focus, dict):
                raise RuntimeError("WebDriver returned invalid focus evidence")
            expected = {
                "tag": "A",
                "className": "skip-link",
                "text": "Skip to main content",
                "href": "#top",
                "outlineStyle": "solid",
                "outlineWidth": "2px",
                "visible": True,
            }
            if focus != expected:
                raise RuntimeError(
                    "first Tab did not expose the expected skip-link focus: "
                    + json.dumps(focus, sort_keys=True)
                )
            screenshot = request_json(f"{session_origin}/screenshot")
            encoded = screenshot.get("value")
            if not isinstance(encoded, str):
                raise RuntimeError("WebDriver did not return a PNG screenshot")
            image = base64.b64decode(encoded, validate=True)
            if len(image) < visual.MIN_PNG_BYTES or not image.startswith(
                visual.PNG_SIGNATURE
            ):
                raise RuntimeError("WebDriver returned malformed PNG evidence")
            output.parent.mkdir(parents=True, exist_ok=True)
            pending = output.with_name(f".{output.name}.pending")
            pending.write_bytes(image)
            pending.replace(output)
            return focus
    finally:
        if session_id is not None:
            try:
                request_json(f"{driver_origin}/session/{session_id}", "DELETE", {})
            except (OSError, RuntimeError, URLError):
                pass
        driver.terminate()
        try:
            driver.wait(timeout=5)
        except subprocess.TimeoutExpired:
            driver.kill()
            driver.wait(timeout=5)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Capture a sanitized screenshot of real keyboard focus."
    )
    parser.add_argument(
        "--firefox",
        default=None,
        help="Firefox ELF binary (default: let geckodriver select its browser)",
    )
    parser.add_argument("--geckodriver", default=shutil.which("geckodriver"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    if not args.geckodriver:
        parser.error("geckodriver is required")
    try:
        focus = capture(args.firefox, args.geckodriver, args.output.resolve())
    except (OSError, RuntimeError, URLError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    relative = (
        args.output.resolve().relative_to(ROOT)
        if args.output.resolve().is_relative_to(ROOT)
        else args.output.resolve()
    )
    print(
        f"PASS: first Tab focuses visible {focus['text']!r} with "
        f"{focus['outlineWidth']} {focus['outlineStyle']} outline"
    )
    print(f"PASS: {relative} is sanitized keyboard-focus evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
