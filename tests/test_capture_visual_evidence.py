import contextlib
import importlib.util
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "capture_visual_evidence.py"
SPEC = importlib.util.spec_from_file_location("capture_visual_evidence", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
capture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


def _chunk(kind: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", checksum)


def _test_png(width: int, height: int) -> bytes:
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    padding = b"x" * capture.MIN_PNG_BYTES
    return capture.PNG_SIGNATURE + _chunk(b"IHDR", header) + _chunk(b"IDAT", padding) + _chunk(b"IEND", b"")


class VisualEvidenceTest(unittest.TestCase):
    def test_main_reports_error_notes_in_order(self) -> None:
        error = OSError("simulated publication failure")
        error.add_note("first recovery detail")
        error.add_note("second recovery detail")
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            patch.object(capture, "capture_evidence", side_effect=error),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = capture.main(["--firefox", "firefox"])

        self.assertEqual(1, result)
        self.assertEqual("", stdout.getvalue())
        self.assertEqual(
            "ERROR: simulated publication failure\n"
            "NOTE: first recovery detail\n"
            "NOTE: second recovery detail\n",
            stderr.getvalue(),
        )

    def test_main_prefixes_each_line_of_multiline_error_note(self) -> None:
        error = OSError("simulated publication failure")
        error.add_note("first recovery line\nsecond recovery line")
        error.add_note("final recovery detail")
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            patch.object(capture, "capture_evidence", side_effect=error),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = capture.main(["--firefox", "firefox"])

        self.assertEqual(1, result)
        self.assertEqual("", stdout.getvalue())
        self.assertEqual(
            "ERROR: simulated publication failure\n"
            "NOTE: first recovery line\n"
            "NOTE: second recovery line\n"
            "NOTE: final recovery detail\n",
            stderr.getvalue(),
        )

    def test_main_preserves_blank_line_in_multiline_error_note(self) -> None:
        error = OSError("simulated publication failure")
        error.add_note("first line\n\nthird line")
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            patch.object(capture, "capture_evidence", side_effect=error),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = capture.main(["--firefox", "firefox"])

        self.assertEqual(1, result)
        self.assertEqual("", stdout.getvalue())
        self.assertEqual(
            "ERROR: simulated publication failure\n"
            "NOTE: first line\n"
            "NOTE: \n"
            "NOTE: third line\n",
            stderr.getvalue(),
        )

    def test_main_preserves_terminal_blank_line_in_error_note(self) -> None:
        error = OSError("simulated publication failure")
        error.add_note("detail\n")
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            patch.object(capture, "capture_evidence", side_effect=error),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = capture.main(["--firefox", "firefox"])

        self.assertEqual(1, result)
        self.assertEqual("", stdout.getvalue())
        self.assertEqual(
            "ERROR: simulated publication failure\n"
            "NOTE: detail\n"
            "NOTE: \n",
            stderr.getvalue(),
        )

    def test_public_evidence_contract_includes_focused_projects_view(self) -> None:
        self.assertEqual(PROJECT_ROOT / "public" / "evidence", capture.DEFAULT_OUTPUT)
        self.assertEqual(
            (
                ("desktop", 1440, 900, "/"),
                ("mobile", 390, 844, "/"),
                ("projects", 1440, 2500, "/?evidence=projects#work"),
            ),
            capture.VIEWS,
        )

    def test_capture_evidence_uses_work_anchor_for_projects_view(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            captured = []

            def record_capture(
                _firefox, url, staged_output, width, height, _profile
            ):
                captured.append((staged_output.name, url, width, height))
                staged_output.write_bytes(_test_png(width, height))

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=record_capture),
            ):
                outputs = capture.capture_evidence("firefox", output)

            self.assertEqual(
                (
                    "portfolio-projects.png",
                    "http://127.0.0.1:43123/?evidence=projects#work",
                    1440,
                    2500,
                ),
                captured[-1],
            )
            self.assertEqual(output / "portfolio-projects.png", outputs[-1])
            capture.validate_png(outputs[-1], 1440, 2500)

    def test_validate_png_accepts_expected_dimensions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            screenshot = Path(directory) / "evidence.png"
            screenshot.write_bytes(_test_png(390, 844))

            capture.validate_png(screenshot, 390, 844)

    def test_validate_png_rejects_wrong_viewport(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            screenshot = Path(directory) / "evidence.png"
            screenshot.write_bytes(_test_png(1440, 900))

            with self.assertRaisesRegex(ValueError, "expected 390x844"):
                capture.validate_png(screenshot, 390, 844)

    def test_capture_view_uses_loopback_url_and_isolated_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "desktop.png"
            profile = root / "profile"
            profile.mkdir()

            def fake_run(command, **kwargs):
                output.write_bytes(_test_png(1440, 900))
                self.assertIn("http://127.0.0.1:43123/", command)
                self.assertIn(str(profile), command)
                self.assertIn("1440,900", command)
                self.assertIn("--new-instance", command)
                self.assertTrue(kwargs["capture_output"])
                return unittest.mock.Mock(returncode=0, stdout="", stderr="")

            with patch.object(capture.subprocess, "run", side_effect=fake_run):
                capture.capture_view(
                    "firefox",
                    "http://127.0.0.1:43123/",
                    output,
                    1440,
                    900,
                    profile,
                )

    def test_server_binds_only_to_loopback_with_ephemeral_port(self) -> None:
        with capture.serve_checkout() as address:
            self.assertEqual("127.0.0.1", address[0])
            self.assertGreater(address[1], 0)

    def test_second_capture_failure_preserves_existing_evidence_pair(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            original_desktop = b"existing desktop evidence"
            original_mobile = b"existing mobile evidence"
            desktop.write_bytes(original_desktop)
            mobile.write_bytes(original_mobile)

            captures = 0

            def fail_second_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                nonlocal captures
                captures += 1
                if captures == 2:
                    raise RuntimeError("simulated mobile capture failure")
                staged_output.write_bytes(_test_png(width, height))

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=fail_second_capture),
                self.assertRaisesRegex(RuntimeError, "simulated mobile capture failure"),
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(2, captures)
            self.assertEqual(original_desktop, desktop.read_bytes())
            self.assertEqual(original_mobile, mobile.read_bytes())

    def test_second_destination_replace_failure_preserves_existing_evidence_pair(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            original_desktop = b"existing desktop evidence"
            original_mobile = b"existing mobile evidence"
            desktop.write_bytes(original_desktop)
            mobile.write_bytes(original_mobile)

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            destination_replacements = 0
            real_replace = capture.os.replace

            def fail_second_destination_replace(source, destination):
                nonlocal destination_replacements
                if Path(destination) in (desktop, mobile):
                    destination_replacements += 1
                    if destination_replacements == 2:
                        raise OSError("simulated second destination replace failure")
                return real_replace(source, destination)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(
                    capture.os, "replace", side_effect=fail_second_destination_replace
                ),
                self.assertRaisesRegex(
                    OSError, "simulated second destination replace failure"
                ),
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(original_desktop, desktop.read_bytes())
            self.assertEqual(original_mobile, mobile.read_bytes())

    def test_publication_error_keeps_restore_failure_as_note(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            desktop.write_bytes(b"existing desktop evidence")
            mobile.write_bytes(b"existing mobile evidence")

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            real_replace = capture.os.replace

            def fail_publication_and_desktop_restore(source, destination):
                source = Path(source)
                destination = Path(destination)
                if source == output / ".portfolio-mobile.png.pending":
                    raise OSError("simulated second destination replace failure")
                if source == output / ".portfolio-desktop.png.backup":
                    raise OSError("simulated desktop restore failure")
                return real_replace(source, destination)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(
                    capture.os,
                    "replace",
                    side_effect=fail_publication_and_desktop_restore,
                ),
                self.assertRaises(OSError) as raised,
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(
                "simulated second destination replace failure", str(raised.exception)
            )
            self.assertEqual(
                [f"failed to restore {desktop}: simulated desktop restore failure"],
                raised.exception.__notes__,
            )

    def test_publication_error_keeps_cleanup_failure_as_note(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            desktop.write_bytes(b"existing desktop evidence")
            mobile.write_bytes(b"existing mobile evidence")

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            pending_mobile = output / ".portfolio-mobile.png.pending"
            real_replace = capture.os.replace
            real_unlink = capture.Path.unlink

            def fail_second_publication(source, destination):
                if Path(source) == pending_mobile:
                    raise OSError("simulated second destination replace failure")
                return real_replace(source, destination)

            def fail_pending_cleanup(path, missing_ok=False):
                if path == pending_mobile:
                    raise OSError("simulated pending cleanup failure")
                return real_unlink(path, missing_ok=missing_ok)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(capture.os, "replace", side_effect=fail_second_publication),
                patch.object(capture.Path, "unlink", new=fail_pending_cleanup),
                self.assertRaises(OSError) as raised,
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(
                "simulated second destination replace failure", str(raised.exception)
            )
            self.assertEqual(
                [
                    f"failed to remove {pending_mobile}: "
                    "simulated pending cleanup failure"
                ],
                raised.exception.__notes__,
            )

    def test_publication_error_keeps_two_cleanup_failures_as_ordered_notes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            original_desktop = b"existing desktop evidence"
            original_mobile = b"existing mobile evidence"
            desktop.write_bytes(original_desktop)
            mobile.write_bytes(original_mobile)

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            pending_desktop = output / ".portfolio-desktop.png.pending"
            backup_desktop = output / ".portfolio-desktop.png.backup"
            pending_mobile = output / ".portfolio-mobile.png.pending"
            backup_mobile = output / ".portfolio-mobile.png.backup"
            pending_projects = output / ".portfolio-projects.png.pending"
            backup_projects = output / ".portfolio-projects.png.backup"
            cleanup_attempts = []
            publication_failed = False
            real_replace = capture.os.replace
            real_unlink = capture.Path.unlink

            def fail_second_publication(source, destination):
                nonlocal publication_failed
                if Path(source) == pending_mobile:
                    publication_failed = True
                    raise OSError("simulated second destination replace failure")
                return real_replace(source, destination)

            def fail_two_cleanups(path, missing_ok=False):
                if publication_failed:
                    cleanup_attempts.append(path)
                    if path == pending_desktop:
                        raise OSError("simulated desktop pending cleanup failure")
                    if path == backup_mobile:
                        raise OSError("simulated mobile backup cleanup failure")
                return real_unlink(path, missing_ok=missing_ok)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(capture.os, "replace", side_effect=fail_second_publication),
                patch.object(capture.Path, "unlink", new=fail_two_cleanups),
                self.assertRaises(OSError) as raised,
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(
                "simulated second destination replace failure", str(raised.exception)
            )
            self.assertEqual(
                [
                    f"failed to remove {pending_desktop}: "
                    "simulated desktop pending cleanup failure",
                    f"failed to remove {backup_mobile}: "
                    "simulated mobile backup cleanup failure",
                ],
                raised.exception.__notes__,
            )
            self.assertEqual(
                [
                    pending_desktop,
                    backup_desktop,
                    pending_mobile,
                    backup_mobile,
                    pending_projects,
                    backup_projects,
                ],
                cleanup_attempts,
            )
            self.assertEqual(original_desktop, desktop.read_bytes())
            self.assertEqual(original_mobile, mobile.read_bytes())

    def test_successful_publication_preserves_outputs_when_backup_cleanup_fails(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            desktop.write_bytes(b"existing desktop evidence")
            mobile.write_bytes(b"existing mobile evidence")

            expected_desktop = _test_png(1440, 900)
            expected_mobile = _test_png(390, 844)
            expected_projects = _test_png(1440, 2500)

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            desktop_backup = output / ".portfolio-desktop.png.backup"
            mobile_backup = output / ".portfolio-mobile.png.backup"
            pending_desktop = output / ".portfolio-desktop.png.pending"
            pending_mobile = output / ".portfolio-mobile.png.pending"
            projects_backup = output / ".portfolio-projects.png.backup"
            pending_projects = output / ".portfolio-projects.png.pending"
            cleanup_attempts = []
            desktop_backup_unlinks = 0
            real_unlink = capture.Path.unlink

            def fail_published_desktop_backup_cleanup(path, missing_ok=False):
                nonlocal desktop_backup_unlinks
                cleanup_attempts.append(path)
                if path == desktop_backup:
                    desktop_backup_unlinks += 1
                    if desktop_backup_unlinks == 2:
                        raise OSError("simulated desktop backup cleanup failure")
                return real_unlink(path, missing_ok=missing_ok)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(
                    capture.Path,
                    "unlink",
                    new=fail_published_desktop_backup_cleanup,
                ),
                self.assertRaises(OSError) as raised,
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(
                "simulated desktop backup cleanup failure", str(raised.exception)
            )
            self.assertEqual(expected_desktop, desktop.read_bytes())
            self.assertEqual(expected_mobile, mobile.read_bytes())
            self.assertEqual(
                expected_projects, (output / "portfolio-projects.png").read_bytes()
            )
            self.assertEqual(
                [
                    pending_desktop,
                    desktop_backup,
                    pending_mobile,
                    mobile_backup,
                    pending_projects,
                    projects_backup,
                ],
                cleanup_attempts[-6:],
            )
            self.assertEqual([desktop_backup], list(output.glob(".*.backup")))
            self.assertEqual([], list(output.glob(".*.pending")))

    def test_successful_publication_keeps_second_cleanup_failure_as_note(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"
            desktop.write_bytes(b"existing desktop evidence")
            mobile.write_bytes(b"existing mobile evidence")

            expected_desktop = _test_png(1440, 900)
            expected_mobile = _test_png(390, 844)
            expected_projects = _test_png(1440, 2500)

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            desktop_backup = output / ".portfolio-desktop.png.backup"
            mobile_backup = output / ".portfolio-mobile.png.backup"
            pending_desktop = output / ".portfolio-desktop.png.pending"
            pending_mobile = output / ".portfolio-mobile.png.pending"
            projects_backup = output / ".portfolio-projects.png.backup"
            pending_projects = output / ".portfolio-projects.png.pending"
            cleanup_attempts = []
            backup_unlinks = {desktop_backup: 0, mobile_backup: 0}
            real_unlink = capture.Path.unlink

            def fail_both_published_backup_cleanups(path, missing_ok=False):
                cleanup_attempts.append(path)
                if path in backup_unlinks:
                    backup_unlinks[path] += 1
                    if backup_unlinks[path] == 2:
                        raise OSError(f"simulated {path.name} cleanup failure")
                return real_unlink(path, missing_ok=missing_ok)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(
                    capture.Path,
                    "unlink",
                    new=fail_both_published_backup_cleanups,
                ),
                self.assertRaises(OSError) as raised,
            ):
                capture.capture_evidence("firefox", output)

            self.assertEqual(
                "simulated .portfolio-desktop.png.backup cleanup failure",
                str(raised.exception),
            )
            self.assertEqual(
                [
                    f"failed to remove {mobile_backup}: "
                    "simulated .portfolio-mobile.png.backup cleanup failure"
                ],
                raised.exception.__notes__,
            )
            self.assertEqual(expected_desktop, desktop.read_bytes())
            self.assertEqual(expected_mobile, mobile.read_bytes())
            self.assertEqual(
                expected_projects, (output / "portfolio-projects.png").read_bytes()
            )
            self.assertEqual(
                [
                    pending_desktop,
                    desktop_backup,
                    pending_mobile,
                    mobile_backup,
                    pending_projects,
                    projects_backup,
                ],
                cleanup_attempts[-6:],
            )
            self.assertEqual(
                [desktop_backup, mobile_backup],
                sorted(output.glob(".*.backup")),
            )
            self.assertEqual([], list(output.glob(".*.pending")))

    def test_second_destination_replace_failure_removes_first_publication_pair(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "evidence"
            output.mkdir()
            desktop = output / "portfolio-desktop.png"
            mobile = output / "portfolio-mobile.png"

            def successful_capture(
                _firefox, _url, staged_output, width, height, _profile
            ):
                staged_output.write_bytes(_test_png(width, height))

            destination_replacements = 0
            real_replace = capture.os.replace

            def fail_second_destination_replace(source, destination):
                nonlocal destination_replacements
                if Path(destination) in (desktop, mobile):
                    destination_replacements += 1
                    if destination_replacements == 2:
                        raise OSError("simulated second destination replace failure")
                return real_replace(source, destination)

            local_address = contextlib.nullcontext(("127.0.0.1", 43123))
            with (
                patch.object(capture, "runtime_parent", return_value=root),
                patch.object(capture, "serve_checkout", return_value=local_address),
                patch.object(capture, "capture_view", side_effect=successful_capture),
                patch.object(
                    capture.os, "replace", side_effect=fail_second_destination_replace
                ),
                self.assertRaisesRegex(
                    OSError, "simulated second destination replace failure"
                ),
            ):
                capture.capture_evidence("firefox", output)

            self.assertFalse(desktop.exists())
            self.assertFalse(mobile.exists())
            self.assertEqual([], list(output.glob(".*.pending")))
            self.assertEqual([], list(output.glob(".*.backup")))


if __name__ == "__main__":
    unittest.main()
