import contextlib
import http.client
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from urllib.parse import unquote, urljoin, urlsplit


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class _QuietStaticHandler(SimpleHTTPRequestHandler):
    """Serve the checkout without writing request logs to the test output."""

    def log_message(self, format: str, *args: object) -> None:
        pass


class _PageLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.navigation_links: list[str] = []
        self.stylesheets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        element_id = values.get("id")
        if element_id:
            self.ids.add(element_id)
        if tag == "a" and values.get("href"):
            self.navigation_links.append(values["href"])
        if tag == "link" and "stylesheet" in (values.get("rel") or "").split():
            href = values.get("href")
            if href:
                self.stylesheets.append(href)


@contextlib.contextmanager
def _serve_checkout(directory: Path = PROJECT_ROOT):
    handler = lambda *args, **kwargs: _QuietStaticHandler(  # noqa: E731
        *args, directory=str(directory), **kwargs
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, name="portfolio-http-smoke")
    started = False
    try:
        thread.start()
        started = True
        yield server.server_address
    finally:
        try:
            if started:
                server.shutdown()
        finally:
            server.server_close()
            if started:
                thread.join(timeout=5)
                if thread.is_alive():
                    raise RuntimeError("portfolio HTTP smoke server did not stop")


def _get(address: tuple[str, int], target: str) -> tuple[int, str, bytes]:
    connection = http.client.HTTPConnection(*address, timeout=3)
    try:
        connection.request("GET", target)
        response = connection.getresponse()
        return response.status, response.getheader("Content-Type", ""), response.read()
    finally:
        connection.close()


class PortfolioHttpSmokeTest(unittest.TestCase):
    def _assert_http_gate(self, address: tuple[str, int]) -> None:
        status, content_type, homepage = _get(address, "/")
        self.assertEqual(200, status, f"/ returned HTTP {status}")
        self.assertIn("text/html", content_type)
        self.assertTrue(homepage)

        page = _PageLinks()
        page.feed(homepage.decode("utf-8"))
        self.assertIn("styles.css", page.stylesheets)

        status, content_type, stylesheet = _get(address, "/styles.css")
        self.assertEqual(200, status, f"/styles.css returned HTTP {status}")
        self.assertIn("text/css", content_type)
        self.assertTrue(stylesheet.strip())

        checked_links = 0
        for href in page.navigation_links:
            resolved = urlsplit(urljoin("/", href))
            if resolved.scheme or resolved.netloc:
                continue

            target = resolved.path or "/"
            if resolved.query:
                target += f"?{resolved.query}"
            with self.subTest(href=href):
                status, linked_content_type, linked_body = _get(address, target)
                self.assertEqual(200, status)
                self.assertTrue(linked_body)
                if resolved.fragment:
                    self.assertIn("text/html", linked_content_type)
                    linked_page = _PageLinks()
                    linked_page.feed(linked_body.decode("utf-8"))
                    self.assertIn(unquote(resolved.fragment), linked_page.ids)
            checked_links += 1

        self.assertGreater(checked_links, 0, "expected internal navigation links")

    def test_checkout_assets_and_internal_navigation_over_http(self) -> None:
        with _serve_checkout() as address:
            self._assert_http_gate(address)

    def test_http_gate_reports_missing_local_stylesheet(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            incomplete_checkout = Path(temporary_directory)
            shutil.copy2(PROJECT_ROOT / "index.html", incomplete_checkout / "index.html")

            with _serve_checkout(incomplete_checkout) as address:
                with self.assertRaisesRegex(
                    AssertionError, r"/styles\.css returned HTTP 404"
                ):
                    self._assert_http_gate(address)


if __name__ == "__main__":
    unittest.main()
