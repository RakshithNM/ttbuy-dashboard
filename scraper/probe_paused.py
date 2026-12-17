"""Check whether paused banks answer again.

A paused bank is in scraper/banks REGISTRY but not in the scheduled BANKS
list in .github/workflows/scrape.yml (its site blocked our scraper). This
fetches and parses each one's live page once, and writes nothing to data/.

    python3 -m scraper.probe_paused            # every paused bank
    PROBE=idfcfirst python3 -m scraper.probe_paused

Writes the slugs that answered again, comma-separated, to RECOVERED_PATH
(if set) so the workflow can open an issue. Always exits 0: a bank that is
still blocked is the expected result, not a failure.
"""
import os
import re

from .banks import REGISTRY
from .pipeline import fetch_content

SCRAPE_WORKFLOW = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "scrape.yml")


def scheduled_slugs(workflow_text):
    match = re.search(r"^\s*BANKS:\s*(\S+)\s*$", workflow_text, re.MULTILINE)
    if not match:
        raise ValueError("No BANKS line in scrape.yml")
    return {slug.strip() for slug in match.group(1).split(",") if slug.strip()}


def paused_slugs(workflow_text, registry=REGISTRY):
    scheduled = scheduled_slugs(workflow_text)
    return sorted(slug for slug in registry if slug not in scheduled)


def probe(plugin, fetch=fetch_content):
    """Return {"result": "ok", "currencies": [...]} or {"result": "error", "error": ...}."""
    try:
        content = fetch(plugin, plugin.live_url)
        parsed = plugin.parse(content, plugin.live_url) if content else None
    except Exception as e:
        return {"result": "error", "error": str(e)[:200]}
    if not parsed:
        return {"result": "error", "error": "No TT Buy rate found on the page"}
    return {"result": "ok", "currencies": sorted(parsed)}


def main():
    override = os.environ.get("PROBE", "")
    if override.strip():
        slugs = [s.strip().lower() for s in override.split(",") if s.strip()]
    else:
        with open(SCRAPE_WORKFLOW, encoding="utf-8") as f:
            slugs = paused_slugs(f.read())

    recovered = []
    lines = ["| Bank | Result |", "|---|---|"]
    for slug in slugs:
        plugin = REGISTRY.get(slug)
        if not plugin:
            print(f"Unknown bank slug: {slug}")
            continue
        print(f"Probing {plugin.name} ({plugin.live_url})...")
        outcome = probe(plugin)
        if outcome["result"] == "ok":
            recovered.append(slug)
            text = f"answers again: {', '.join(outcome['currencies'])}"
        else:
            text = f"still blocked: {outcome['error']}"
        print(f"  {text}")
        lines.append(f"| {plugin.name} | {text} |")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Paused banks\n\n" + "\n".join(lines) + "\n")

    recovered_path = os.environ.get("RECOVERED_PATH")
    if recovered_path:
        with open(recovered_path, "w", encoding="utf-8") as f:
            f.write(",".join(recovered))
    print(f"\nRecovered: {', '.join(recovered) or 'none'}")


if __name__ == "__main__":
    main()
