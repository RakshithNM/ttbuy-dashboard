import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scraper import fees_main
from scraper.fees import pipeline


def entry(fee, checked_at):
    return {"fee_inr": fee, "checked_at": checked_at}


class FeesMainTest(unittest.TestCase):
    def run_main(self, saved, scraped):
        """Run main() on a temporary fees.json and return the file it writes."""
        registry = {"a": SimpleNamespace(name="Bank A"), "b": SimpleNamespace(name="Bank B")}
        retired = {"r": SimpleNamespace(name="Retired Bank")}
        with tempfile.TemporaryDirectory() as data_dir:
            path = os.path.join(data_dir, "fees.json")
            if saved is not None:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(saved, f)
            with (
                patch.object(fees_main, "DATA_DIR", data_dir),
                patch.object(pipeline, "DATA_DIR", data_dir),
                patch.object(fees_main, "REGISTRY", registry),
                patch.object(fees_main, "RETIRED", retired),
                patch.object(fees_main, "scrape_all_fees", return_value=scraped),
            ):
                fees_main.main()
            with open(path, encoding="utf-8") as f:
                return json.load(f)

    def test_failed_bank_keeps_its_saved_entry(self):
        old_a, old_b, new_b = entry(10, "2026-12-01"), entry(20, "2026-12-01"), entry(25, "2027-01-01")
        result = self.run_main({"Bank A": old_a, "Bank B": old_b}, {"Bank B": new_b})
        self.assertEqual(result, {"Bank A": old_a, "Bank B": new_b})

    def test_retired_bank_is_kept_and_unknown_bank_is_dropped(self):
        old = entry(5, "2026-11-01")
        result = self.run_main({"Retired Bank": old, "Removed Bank": old}, {})
        self.assertEqual(result, {"Retired Bank": old})

    def test_no_saved_file(self):
        new = entry(10, "2027-01-01")
        self.assertEqual(self.run_main(None, {"Bank A": new}), {"Bank A": new})


if __name__ == "__main__":
    unittest.main()
