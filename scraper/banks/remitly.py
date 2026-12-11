import re
from datetime import datetime

import requests

from ..core import TARGET_CURRENCIES
from .base import BankPlugin

# Each Remitly corridor has its own page — USD is the primary (fetched by the
# pipeline via live_url); GBP and EUR are fetched inside parse itself.
#
# In Dec 2026 Remitly moved the old /{cc}/en/india pages (301) to
# /{cc}/en/money-transfer/send-money-to-india and rebuilt them. The new pages
# no longer embed the "effectiveRateAsLowAs" JSON; the rate is only in a
# server-rendered card: "<span data-ssr-fallback-rate-text>1 USD = 92.93 INR".
_CURRENCY_URLS = {
    "USD": "https://www.remitly.com/us/en/money-transfer/send-money-to-india",
    "GBP": "https://www.remitly.com/gb/en/money-transfer/send-money-to-india",
    "EUR": "https://www.remitly.com/de/en/money-transfer/send-money-to-india",
    # AED is not a Remitly corridor — no UAE → India page exists.
}

# Current markup. The German (EUR) page uses a decimal comma: "101,14".
_SSR_RATE_RE = re.compile(
    r"data-ssr-fallback-rate-text[^>]*>\s*1\s+([A-Z]{3})\s*=\s*(\d+(?:[.,]\d+)?)\s*INR"
)
# Older markup, kept so archived pages still parse.
_LEGACY_RATE_RE = re.compile(r'"effectiveRateAsLowAs":"(\d+\.\d+)"')
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}


def _find_rate(html, ccy):
    for m in _SSR_RATE_RE.finditer(html):
        if m.group(1) == ccy:
            return m.group(2).replace(",", ".")
    m = _LEGACY_RATE_RE.search(html)
    return m.group(1) if m else None


def _parse_one(html, ccy):
    rate = _find_rate(html, ccy)
    if not rate:
        return None
    today = datetime.now().strftime("%Y-%m-%d")
    return {
        "Rate_Date": today,
        "Published_At": datetime.now().strftime("%H:%M"),
        "TT_Buy": rate,
        "Raw_Data_Row": {"currency": ccy, "effectiveRateAsLowAs": rate},
    }


def parse(html, source_url):
    results = {}

    # USD — pipeline already fetched this page
    row = _parse_one(html, "USD")
    if row:
        results["USD"] = row

    # GBP and EUR each live on their own page
    for ccy in ("GBP", "EUR"):
        if ccy not in TARGET_CURRENCIES:
            continue
        try:
            r = requests.get(_CURRENCY_URLS[ccy], headers=_HEADERS, timeout=20)
            if r.ok:
                row = _parse_one(r.text, ccy)
                if row:
                    results[ccy] = row
        except Exception:
            pass

    return results or None


PLUGIN = BankPlugin(
    name="Remitly",
    slug="remitly",
    live_url=_CURRENCY_URLS["USD"],
    wayback_urls=[],
    parse=parse,
    kind="html",
    category="platform",
)
