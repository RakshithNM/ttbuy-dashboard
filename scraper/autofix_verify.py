"""Check an autofix agent's change to one bank before it becomes a pull request.

The agent's own report is not trusted. This script checks, without AI:

1. Only the bank's own files changed: its plugin, its fixtures, and its key
   in expected.json.
2. Every parser test passes.
3. The live page parses now, with every currency the old fixture had.
4. Each new rate is close to a known good rate: within MAX_DRIFT of the
   bank's newest rate in its history CSV, or, with no history, within
   FIXTURE_DRIFT of the old fixture. A dated rate is no older than MAX_AGE_DAYS.

    python3 -m scraper.autofix_verify <slug>

Exit 0 when all checks pass. Prints one line per check.
"""
import json
import os
import subprocess
import sys
from datetime import date, datetime

import pandas as pd

from .banks import REGISTRY
from .pipeline import DATA_DIR, fetch_content
from .tests.save_fixtures import EXPECTED_PATH, UNDATED, expected_rows

EXPECTED_PATH_REL = "scraper/tests/expected.json"
MAX_DRIFT = 0.05
# The fixture can be months old, so rates may have moved further since.
FIXTURE_DRIFT = 0.15
MAX_AGE_DAYS = 7


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def changed_files():
    tracked = git("diff", "--name-only", "HEAD").split()
    untracked = git("ls-files", "--others", "--exclude-standard").split()
    return sorted(set(tracked + untracked))


def allowed(path, slug):
    return (
        path == f"scraper/banks/{slug}.py"
        or path == "scraper/tests/expected.json"
        or (path.startswith(f"scraper/tests/fixtures/{slug}") and path.endswith(".gz"))
    )


def check_scope(slug):
    files = changed_files()
    if not files:
        return False, "no files changed"
    outside = [path for path in files if not allowed(path, slug)]
    if outside:
        return False, f"changed files outside {slug}'s scope: {', '.join(outside)}"
    return True, f"changed only {slug}'s files: {', '.join(files)}"


def check_expected_keys(slug):
    old = json.loads(git("show", f"HEAD:{EXPECTED_PATH_REL}"))
    with open(EXPECTED_PATH) as f:
        new = json.load(f)
    touched = sorted(key for key in set(old) | set(new) if old.get(key) != new.get(key))
    if touched not in ([], [slug]):
        return False, f"expected.json changed for other banks: {', '.join(touched)}"
    return True, "expected.json changed only for this bank" if touched else "expected.json unchanged"


def check_tests():
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "scraper/tests", "-t", "."],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return False, "parser tests failed:\n" + result.stderr[-2000:]
    return True, "parser tests pass"


def newest_history_rates(slug):
    """Return {currency: newest TT Buy rate} from the bank's history CSV."""
    path = os.path.join(DATA_DIR, f"{slug}_TTBuy.csv")
    if not os.path.exists(path):
        return {}
    df = pd.read_csv(path, dtype=str)
    if "Currency" not in df.columns:
        df["Currency"] = "USD"
    df["Currency"] = df["Currency"].fillna("USD").replace("", "USD")
    df["TT_Buy"] = pd.to_numeric(df["TT_Buy"], errors="coerce")
    df = df.dropna(subset=["Date", "TT_Buy"]).sort_values("Date")
    return {currency: float(group["TT_Buy"].iloc[-1]) for currency, group in df.groupby("Currency")}


def check_live(slug):
    plugin = REGISTRY[slug]
    old = json.loads(git("show", f"HEAD:{EXPECTED_PATH_REL}")).get(slug, {})

    content = fetch_content(plugin, plugin.live_url)
    if not content:
        return False, "live fetch returned nothing"
    parsed = plugin.parse(content, plugin.live_url)
    if not parsed:
        return False, "live page parsed to no rates"
    live = expected_rows(plugin, parsed)
    history = newest_history_rates(slug)

    problems = []
    missing = sorted(set(old) - set(live))
    if missing:
        problems.append(f"currencies missing now: {', '.join(missing)}")

    for currency, row in sorted(live.items()):
        try:
            rate = float(row["TT_Buy"])
        except (TypeError, ValueError):
            problems.append(f"{currency}: rate {row['TT_Buy']!r} is not a number")
            continue
        if currency in history:
            before, limit, source = history[currency], MAX_DRIFT, "newest rate in history"
        elif currency in old:
            before, limit, source = float(old[currency]["TT_Buy"]), FIXTURE_DRIFT, "old fixture"
        else:
            before = None
        if before:
            drift = abs(rate - before) / before
            if drift > limit:
                problems.append(f"{currency}: {rate} is {drift:.1%} from the {source} {before}")
        if slug not in UNDATED:
            try:
                age = (date.today() - datetime.strptime(row["Rate_Date"], "%Y-%m-%d").date()).days
            except (TypeError, ValueError):
                problems.append(f"{currency}: rate date {row['Rate_Date']!r} is not YYYY-MM-DD")
                continue
            if age > MAX_AGE_DAYS:
                problems.append(f"{currency}: rate date {row['Rate_Date']} is {age} days old")

    summary = ", ".join(f"{c} {r['TT_Buy']} ({r['Rate_Date'] or 'undated'})" for c, r in sorted(live.items()))
    if problems:
        return False, f"live rates: {summary}; problems: {'; '.join(problems)}"
    return True, f"live rates: {summary}"


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in REGISTRY:
        sys.exit(f"usage: python3 -m scraper.autofix_verify <slug>  (known: {', '.join(REGISTRY)})")
    slug = sys.argv[1]

    ok = True
    for name, check in (
        ("scope", lambda: check_scope(slug)),
        ("expected.json", lambda: check_expected_keys(slug)),
        ("tests", check_tests),
        ("live", lambda: check_live(slug)),
    ):
        try:
            passed, detail = check()
        except Exception as e:  # a crash in one check fails it, not the script
            passed, detail = False, f"{type(e).__name__}: {e}"
        ok &= passed
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}")

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
