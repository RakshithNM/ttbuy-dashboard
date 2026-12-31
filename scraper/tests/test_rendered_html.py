import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests

from scraper.core import fetch_rendered_html

URL = "https://example.invalid/rates"


def fake_playwright(statuses, title="Rates", iframe_status=None):
    """A sync_playwright() stand-in whose page load gets these HTTP statuses."""
    page = MagicMock()
    page.content.return_value = "<html></html>"
    page.title.return_value = title
    handlers = {}
    page.on.side_effect = lambda event, handler: handlers.update({event: handler})

    def respond(status, frame):
        request = SimpleNamespace(is_navigation_request=lambda: True, frame=frame)
        handlers["response"](SimpleNamespace(status=status, request=request))

    def goto(url, **kwargs):
        for status in statuses:
            respond(status, page.main_frame)
        if iframe_status:
            respond(iframe_status, object())

    page.goto.side_effect = goto
    manager = MagicMock()
    manager.__enter__.return_value.chromium.launch.return_value.new_page.return_value = page
    return patch("playwright.sync_api.sync_playwright", return_value=manager)


class FetchRenderedHtmlTest(unittest.TestCase):
    def test_ok_page_is_returned(self):
        with fake_playwright([200]):
            self.assertEqual(fetch_rendered_html(URL), "<html></html>")

    def test_block_page_raises_with_status_and_title(self):
        with fake_playwright([403], title="Attention Required! | Cloudflare"):
            with self.assertRaisesRegex(requests.HTTPError, r"HTTP 403 page 'Attention Required! \| Cloudflare'"):
                fetch_rendered_html(URL)

    def test_only_the_last_page_load_counts(self):
        with fake_playwright([403, 200]):
            self.assertEqual(fetch_rendered_html(URL), "<html></html>")

    def test_iframe_error_is_ignored(self):
        with fake_playwright([200], iframe_status=404):
            self.assertEqual(fetch_rendered_html(URL), "<html></html>")


if __name__ == "__main__":
    unittest.main()
