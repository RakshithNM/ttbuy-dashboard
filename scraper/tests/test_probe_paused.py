import unittest
from types import SimpleNamespace

from scraper.probe_paused import SCRAPE_WORKFLOW, paused_slugs, probe


def fake_plugin(parse):
    return SimpleNamespace(name="Fake Bank", live_url="https://example.invalid", parse=parse)


class PausedSlugsTest(unittest.TestCase):
    def test_paused_is_registry_minus_scheduled(self):
        workflow = "env:\n      BANKS: axis,sbi\n"
        registry = {"axis": None, "sbi": None, "kvb": None, "idfcfirst": None}
        self.assertEqual(paused_slugs(workflow, registry), ["idfcfirst", "kvb"])

    def test_real_workflow_pauses_the_blocked_banks(self):
        with open(SCRAPE_WORKFLOW, encoding="utf-8") as f:
            paused = paused_slugs(f.read())
        self.assertEqual(paused, ["axis", "canara", "cityunion", "dbs", "dcb", "idfcfirst", "jkbank", "kvb", "pnb"])

    def test_missing_banks_line_raises(self):
        with self.assertRaises(ValueError):
            paused_slugs("env: {}\n", {})


class ProbeTest(unittest.TestCase):
    def test_rates_found_is_ok(self):
        plugin = fake_plugin(lambda content, url: {"USD": {}, "EUR": {}})
        self.assertEqual(probe(plugin, fetch=lambda p, u: "<html>"), {"result": "ok", "currencies": ["EUR", "USD"]})

    def test_empty_parse_is_error(self):
        plugin = fake_plugin(lambda content, url: {})
        self.assertEqual(probe(plugin, fetch=lambda p, u: "<html>")["result"], "error")

    def test_fetch_exception_is_error(self):
        def boom(p, u):
            raise RuntimeError("HTTP 403")
        outcome = probe(fake_plugin(lambda c, u: {"USD": {}}), fetch=boom)
        self.assertEqual(outcome, {"result": "error", "error": "HTTP 403"})


if __name__ == "__main__":
    unittest.main()
