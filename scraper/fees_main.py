import json
import os

from .fees import REGISTRY, RETIRED
from .fees.pipeline import DATA_DIR, scrape_all_fees, write_fees


def load_saved_fees():
    """Return the last saved fee entry for each bank we know, retired or not."""
    path = os.path.join(DATA_DIR, "fees.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        saved = json.load(f)
    names = {plugin.name for plugin in (REGISTRY | RETIRED).values()}
    return {name: entry for name, entry in saved.items() if name in names}


def merge_fees(saved, scraped):
    """Use each scraped entry. Where a bank has none, keep its last saved entry,
    so one failed fetch does not remove a bank's fees from the site. A kept
    entry keeps its old checked_at date."""
    for name in saved:
        if name not in scraped:
            print(f"Kept the saved fees for {name} (checked {saved[name].get('checked_at')})")
    return saved | scraped


def main():
    write_fees(merge_fees(load_saved_fees(), scrape_all_fees(REGISTRY)))


if __name__ == "__main__":
    main()
