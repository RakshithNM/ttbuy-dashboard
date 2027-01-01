# TTBuy Dashboard

**Live site: [ttbuyrates.rakshithnettar.com](https://ttbuyrates.rakshithnettar.com)**

> **You do not need to run this project to get the rates.**
>
> - See today's rates and the full history on the **[live site](https://ttbuyrates.rakshithnettar.com)**.
> - Follow the best rate each day with the **[Atom feed](https://ttbuyrates.rakshithnettar.com/feed.xml)** ([how to subscribe](https://ttbuyrates.rakshithnettar.com/feed)).
>
> The code is here so you can read how the rates are collected, check the
> parsers, and send fixes. The rate history is not in this repo: a clone
> starts with no data. Please do not run your own copy of the daily scraper.
> More scrapers hitting the same bank pages make it more likely that the
> banks block all of them, this one too.

![TT Buy rate by Indian banks](site/public/og-image.png)

## Why this exists

When someone abroad sends you money, your bank converts it to rupees at its
own **TT Buy rate** — and that rate is different at every bank, often by a
meaningful amount. Nothing tells you upfront which bank pays you more for
the same transfer. Each bank only publishes its own rate, on its own page, in
its own format, with no history — so there's no single place to check "who's
paying the most today" or "how has this bank's rate moved over time."

This project scrapes that rate directly from ~22 major Indian banks' public
forex pages every day (plus two remittance platforms, Skydo and Remitly, for
comparison), keeps the history, and puts it all in one place so
anyone receiving foreign money can quickly see who pays the best rate — today
and over time.

## What the dashboard does

### Best value today

The first thing you see is a ranked table of every bank's current TT Buy rate for the selected currency.

- **Ranked by net receive, not raw rate** — banks are sorted by what you'd actually receive after each bank's own inward remittance fee (where known). A bank with a slightly lower rate but zero fee can rank above one with a higher rate but a large flat fee.
- **Amount calculator** — type how much you're receiving (e.g. $1,000) and every row updates instantly: you see the exact rupees credited at each bank and how much less you'd get vs. the best option.
- **Day-over-day change** (▲/▼) — shows how each bank's rate moved since yesterday. Only shown when there's an actual previous-day reading to compare against.
- **Fee info** — a small ⓘ next to a bank's name expands a tooltip showing that bank's published inward remittance fee schedule (flat fee, or tiered by amount). Banks whose fee schedule isn't publicly reachable are marked "≈" — that number is gross conversion only, not guaranteed net.
- **Insight badges** — below the table, the dashboard surfaces data-driven signals:
  - *Best rate most often* — which bank led the most days in the current period.
  - *Today's rate vs recent average* — whether today's best rate is above, near, or below the 7-day average, and which direction rates are trending.
  - *Most stable bank* — among the top-5 banks by average rate, which had the narrowest rate range (useful if you're timing a transfer and want predictability).
  - *Best day of the week* — if the data shows a statistically meaningful day-of-week pattern (requires ~2 weeks of history), it surfaces it.

### Currency optimizer

Covers all four currencies (USD, GBP, EUR, AED) at once on one screen.

- **Forward mode** — enter amounts for each currency (e.g. $1,000, £800) and see the single best bank for each one: TT Buy rate, fee deducted, and net rupees received.
- **Reverse mode** — flip to "Foreign → ₹" and enter a target INR amount (e.g. ₹1,50,000). The optimizer finds the bank that minimises how much foreign currency you need to send to clear that target after fees.

### Bank head-to-head

Pick any two banks and see how they stack up across all four currencies in one table.

- Each row is a currency; columns show each bank's TT Buy rate and the net rupees you'd receive at the default transfer amount.
- The **Advantage** column shows which bank wins that currency and by how much (e.g. "+₹1,525"), colored with that bank's brand color.
- A one-line **verdict** at the bottom summarises who wins overall: "IOB wins USD and GBP. PNB wins EUR and AED."
- A **swap button** between the two selectors reverses the comparison without re-selecting.

### Mid-market benchmark

A grey dashed **Mid-market** line appears on the historical chart and as a reference row in the "Best value today" table. It shows the interbank/wholesale rate for that day — the rate at which banks trade between themselves, with no retail markup added.

- For USD, GBP, and EUR the mid-market rate comes from the **[Frankfurter API](https://frankfurter.app/)** (ECB-sourced, daily, no API key required). AED/INR is not covered by Frankfurter, so no mid-market line is shown for AED.
- A **FBIL reference rate** (published by the Financial Benchmarks India Ltd, the RBI-mandated benchmark-setter) is also fetched daily from [fbil.org.in](https://www.fbil.org.in/) for all four currencies. This is the official onshore interbank fixing and covers AED.
- Both are updated as part of the same daily cron that scrapes bank rates. The mid-market rate is **not** a rate any retail customer can transact at — it is a reference floor that shows how much of a spread each bank is adding on top of the true interbank price.
- The Mid-market entry is excluded from bank rankings and the "My Bank" selector — it is a context line only, not a real remittance option.

### Historical chart and table

- Plots every bank's TT Buy rate over time on a single chart, color-coded by bank.
- **Spike annotations** — dates where any bank's rate moved by more than ₹0.40 in a single day are marked with a filled circle on the chart. Hover a spike to see the exact move in the tooltip (e.g. "▲ ₹0.46").
- **Compare mode** — click "Compare" to enter a multi-select picker. Choose up to 4 banks to overlay; all other banks drop off the chart so the comparison stays readable.
- **Date range filters** — Last 7 days / 30 days / 90 days / 1 year / All time.
- **Toggle between chart and table** — the table view shows the same data as rows and columns, useful for exact figures.
- **CSV export** — downloads the currently visible data (selected currency, date range, banks) as a spreadsheet.
- **Search** — type a bank name or abbreviation (e.g. "SBI" finds "State Bank of India") to filter the bank list.

### Best bank per day calendar

A compact calendar heatmap where each day is colored by which bank had the highest TT Buy rate that day. Useful for spotting patterns — whether a particular bank consistently led on certain days, or whether there's a clear seasonal or weekly rhythm in who comes out on top.

### Shareable links and persistence

- **The URL always reflects your current view** — currency, date range, chart/table toggle, and calculator amount are all kept in the query string. Copy the URL from the address bar at any time to share the exact view you're looking at.
- **"Copy link" / "Share" button** — one click copies the URL to the clipboard (or triggers the native share sheet on mobile).
- **Remembers your last view** — the currency, date range, and toggle state are saved in `localStorage` so the next visit picks up where you left off. A shared link overrides saved state, so the recipient sees what you sent them, not their own saved settings.
- **Light / dark mode** — toggle at the top right. Preference is saved and applied before the first paint so there's no flash.

### Data freshness

The scraper runs automatically every day at 11 AM IST (with a 16:00 IST retry). The "Data last updated" line at the top of the page shows the most recent date present in the data.

## Layout

- `scraper/` — Python package. Each bank is a plugin in `scraper/banks/` (a
  `live_url`, optional `wayback_urls` for historical backfill, a `parse(content,
  source_url)` function, and a `kind`: `"html"` (default, decoded text),
  `"pdf"` (raw bytes, parsed with pdfplumber), `"browser"` (Playwright-
  rendered HTML, for pages whose rate table is populated by client-side JS),
  or `"pdf_discover"` (for a rate PDF whose filename rotates — `live_url` is a
  stable landing page, and `resolve_url(html)` extracts the current PDF link
  from it before fetching). Each `parse()` returns one row per currency found
  (`scraper/core.py`'s `TARGET_CURRENCIES`). `scraper/pipeline.py` handles
  fetching, Wayback Machine backfill, and CSV I/O; `scraper/main.py` is the
  CLI entrypoint. `scraper/fees/` mirrors this structure for inward
  remittance fee schedules (one plugin per bank, `scraper/fees_main.py` is
  the entrypoint) — a much less standardized set of documents than the daily
  rate pages, so each plugin returns a flexible `{rules, note}` shape rather
  than forcing every bank into the same fee-category axis.
- `scraper/benchmarks.py` — fetches mid-market and FBIL reference rates.
  `fetch_mid_market_rates()` calls the Frankfurter API
  (`https://api.frankfurter.app/{start}..{end}?from={currency}&to=INR`) for
  up to 365 days of ECB-sourced daily rates for USD, GBP, EUR (AED/INR is not
  available on Frankfurter and is skipped). Results are written to
  `data/midmarket_history.csv` and the latest per-currency rate goes into
  `data/benchmarks.json`. `fetch_rbi_reference_rates()` uses Playwright to
  render `fbil.org.in` (JS-rendered) and parses the FBIL fixing table for all
  four currencies; its output also lands in `benchmarks.json` under
  `rbiReference`. Both are run daily in `scrape.yml` immediately after the
  bank scrapes. The site loads `benchmarks.json` at startup and inserts a
  `category: "benchmark"` series into the chart.
- `data/` — **not in this repo.** It is a local clone of the private
  `ttbuy-dashboard-data` repo, which holds the history. It contains per-bank CSV outputs, a combined `forex_TTBuy.csv`, the
  `rates.json` the site consumes (nested by currency, then bank),
  `fees.json` (inward remittance fee info, nested by bank),
  `benchmarks.json` (mid-market and FBIL reference rates by currency), and
  `midmarket_history.csv` (daily mid-market history for the chart).
- `site/` — the dashboard (Vite + Vue 3 + TypeScript + SCSS).
- `.github/workflows/scrape.yml` — daily cron (11:00 IST, plus a 16:00 IST
  retry — harmless no-op for banks that already got today's rate, since
  `add_live_row` dedups per date) that re-scrapes live bank rates, fetches
  benchmark rates (`scraper/benchmarks.py`), regenerates `rates.json` and
  `benchmarks.json`, commits the update to the private data repo, and calls
  a Cloudflare Workers Builds deploy hook. The Cloudflare build runs
  `site/scripts/fetch-data.mjs`, which downloads the data files from the
  data repo into `site/public/data/` (secrets: `DATA_REPO_TOKEN` and
  `CF_DEPLOY_HOOK` in GitHub, `DATA_REPO_TOKEN` in the Cloudflare build
  variables).
- `.github/workflows/autofix-scraper.yml` — after a failed scrape, debugs
  each stale bank with Claude Code and opens a PR or an issue (see
  [Autofix for stale banks](#autofix-for-stale-banks)).
- `.github/workflows/scrape-fees.yml` — monthly cron (1st of the month) that
  re-scrapes fee schedules. Separate from the daily rate cron since fee
  schedules barely ever change, unlike rates.
- `site/public/_headers` — Cloudflare Workers static-asset cache headers.

## Running the scraper

The scraper writes to `data/`. For the owner, `data/` is a clone of the
private data repo. In any other clone it starts empty, with no history.

One-time setup:

```bash
cd ttbuy-dashboard
python3 -m venv .venv && .venv/bin/pip install -r scraper/requirements.txt
# Kotak/DCB/IDFC FIRST/DBS need a headless browser once:
.venv/bin/playwright install chromium
```

Day-to-day: fetch today's live rate for every bank and platform, plus the
benchmark rates, and refresh the site's data (the same steps the daily cron
runs):

```bash
./scrape.sh
```

Env vars: `BANKS` (comma-separated slugs), `START_DATE`/`END_DATE` (Wayback
range, `YYYYMMDD`, default `20250530`–`20260530`), `MAX_SNAPSHOTS` (`0` =
skip Wayback backfill and only fetch today's live rate), `INCLUDE_LIVE`
(`0` to skip fetching today's rate, e.g. when only backfilling history).

Backfilling full Wayback history (all currencies, all snapshots in range) —
resumable and idempotent, so it's safe to re-run or Ctrl-C: it skips any
snapshot that already has all four currencies on file, and only fetches what's
missing (useful after adding a new currency, or if a run got interrupted or
hit a Wayback API outage partway through):

```bash
BANKS=iob,bob,icici,sbi,hdfc,kotak,idbi,bandhan,hsbc,citibank,ujjivan,rbl,unionbank \
  INCLUDE_LIVE=0 .venv/bin/python3 -m scraper.main
.venv/bin/python3 -m scraper.export_json
cp data/rates.json site/public/data/rates.json
```

This walks ~14 months of history per bank against the Wayback CDX API, so it
takes a while and can hit transient timeouts — that's normal, just re-run the
same command again afterward to pick up whatever got skipped.

## Testing the parsers

`scraper/tests/fixtures/` holds one saved (gzipped) page or PDF per plugin,
and `expected.json` the rates each `parse()` read from it. The test runs every
parser on its saved page, offline:

```bash
.venv/bin/python3 -m unittest discover -s scraper/tests -t .
```

The fixtures are frozen, so this catches a code change that breaks a parser,
not a bank changing its live page (the stale check in the daily cron catches
that). After you fix a parser for a new page format, save a fresh copy and
check the printed rates against the bank's page before committing:

```bash
.venv/bin/python3 -m scraper.tests.save_fixtures sbi
```

## Autofix for stale banks

When the daily scrape fails, `.github/workflows/autofix-scraper.yml` runs
Claude Code once for each stale bank. The instructions are in
`.github/autofix/prompt.md`. The agent finds the cause and sorts it into one
of four results: FIXED, BLOCKED (bot wall), NOT_PUBLISHED or UNKNOWN.

- **FIXED**: `scraper/autofix_verify.py` checks the change without AI. It
  checks that only the bank's files changed, that the tests pass, and that
  the live page parses to rates close to the bank's history. Then the workflow
  opens a PR on `autofix/<slug>`. You review and merge it.
- **Anything else**: the workflow opens an issue titled `[autofix:<slug>]`.
  The agent skips that bank while the issue is open.

The agent cannot push: the checkout keeps no credentials, and its tools are
limited to reading, editing, Python and curl. It never tries to get past bot
protection. Each run has a $5 cost limit.

Setup: add one of these repository secrets:

- `ANTHROPIC_API_KEY`: use a dedicated key with a low spend limit.
- `CLAUDE_CODE_OAUTH_TOKEN`: from `claude setup-token`.

The workflow does not run the PR's checks, because a PR opened with
`GITHUB_TOKEN` does not start other workflows. The verify step runs the same
parser tests.

## Running the fee scraper

Fee schedules change far less often than daily rates (this is what the
monthly `scrape-fees.yml` cron runs), so there's no backfill/history to
manage here — just re-fetch and overwrite:

```bash
.venv/bin/python3 -m scraper.fees_main
cp data/fees.json site/public/data/fees.json
```

## Running the site

```bash
cd site
npm install
npm run dev
```

`npm run dev` and `npm run build` first run `scripts/fetch-data.mjs`. If
`data/` (the data repo clone) exists, it copies the files from there, so the
local site shows your local data. If not, and `site/public/data/` has no data
files, it downloads the ones the live site serves, so you can work on the site
without the data repo.

## Name and logo

The Apache 2.0 license covers the code. It gives no rights to the
"TTBuy Rates" name, the logo, or the `ttbuyrates.rakshithnettar.com` domain
(see section 6 of the license). If you fork this project, use a different
name and logo, and do not present your copy as this site.

## Banks

13 banks and 2 remittance platforms scraped:

| Bank | Status |
|---|---|
| IOB, Bank of Baroda, ICICI Bank, IDBI Bank, Bandhan Bank, HSBC | Scraped — plain HTML |
| SBI, HDFC Bank, Citibank, Union Bank of India | Scraped — stable daily PDF, parsed with pdfplumber |
| Ujjivan Small Finance Bank | Scraped — PDF filename rotates behind an opaque hash; a stable landing page (`/forex-rates`) always links to the current one, so this is a two-step fetch (`kind="pdf_discover"`) |
| RBL Bank | Scraped — `/fxadmin_getfx` endpoint returns the current PDF filename; a second fetch retrieves the PDF from the CDN. `kind="pdf_discover"` |
| Kotak Mahindra Bank | Scraped — rates load via client-side JS, rendered with Playwright. No Wayback backfill (archived HTML wouldn't contain the rendered data), so history only starts accumulating from whenever the daily cron first ran. |
| Skydo, Remitly (platforms, not banks) | Scraped — plain HTML (`category="platform"`). Skydo's rate comes from the page's `__NEXT_DATA__` JSON; Remitly's is the "as low as" effective rate on each corridor page (USD, GBP, EUR; no AED corridor). The sender pays the platform fee, so nothing is deducted from the credited amount. No Wayback backfill; history starts 2026-08-01. |
| Central Bank of India, Bank of Maharashtra | Rate is on a PDF whose URL/filename changes daily behind an opaque token or dated path, with no stable landing page found linking to it during research — needs a human to click through the site and find the current link |
| Karnataka Bank | PDF-only; the landing page also has a hidden decoy HTML table with fake data — do not scrape that table if this gets implemented |
| Federal Bank, Indian Bank, Dhanlaxmi Bank, Tamilnad Mercantile Bank | PDF-only or no accessible rate page found |
| City Union Bank | Paused. Since 2026-12-19 the site times out on connections from GitHub Actions runners (it still loads from an Indian home connection). It did the same from 2026-11-17, answered again on 2026-12-17, and was resumed for two days. History up to 2026-12-18 stays on the site; the search shows a note. The fees scrape skips it too and carries over its last fee entry (`RETIRED` in `scraper/fees/__init__.py`). The plugin stays in `scraper/banks/cityunion.py` for manual runs. |
| Jammu & Kashmir Bank | Paused. Since 2026-12-23 eapp.jkb.bank.in times out on connections from GitHub Actions runners (it still loads from an Indian home connection). History up to 2026-12-22 stays on the site; the search shows a note. The fees scrape skips it too (`RETIRED` in `scraper/fees/__init__.py`); its fee PDF on www.jkbank.com also timed out in the October, November and December 2026 runs. The plugin stays in `scraper/banks/jkbank.py` for manual runs. |
| Canara Bank | Paused. Since 2026-12-25 AWS WAF answers GitHub Actions runners with a bot challenge (HTTP 202, empty body) instead of the rate page. The newest rate is from 2026-12-24; the history stays on the site and the search shows a note. The fees scrape skips it too and carries over its last fee entry (`RETIRED` in `scraper/fees/__init__.py`). The plugin stays in `scraper/banks/canara.py` for manual runs. |
| Punjab National Bank | Paused. Since 2026-12-26 pnb.bank.in times out on connections from GitHub Actions runners (it still loads from an Indian home connection). The newest rate is from 2026-12-24; the history stays on the site and the search shows a note. The fees scrape skips it too (`RETIRED` in `scraper/fees/__init__.py`); its fee PDF is on the same host and timed out in the December 2026 run. The plugin stays in `scraper/banks/pnb.py` for manual runs. |
| DCB Bank | Paused. Since 2026-12-28 DCB's firewall refuses the request that loads the rate table (HTTP 403), so the page renders without it. A headless browser on an Indian home connection gets the same 403. The newest rate is from 2026-12-24; the history stays on the site and the search shows a note. Its fee page is not behind that request (it loaded in the December 2026 run), so the fees scrape continues. The plugin stays in `scraper/banks/dcb.py` for manual runs. |
| Axis Bank | Paused. Since 2026-12-29 application.axis.bank.in is unreachable from GitHub Actions runners (it still loads from an Indian home connection). History up to 2026-12-28 stays on the site; the search shows a note. Its fee PDF is on a different host, so the fees scrape continues. The plugin stays in `scraper/banks/axis.py` for manual runs. |
| DBS Bank India | Paused. Since 2026-12-30 Cloudflare answers GitHub Actions runners with a block page (HTTP 403) instead of the rate page (it still loads from an Indian home connection). History up to 2026-12-29 stays on the site; the search shows a note. The fees scrape skips it too (`RETIRED` in `scraper/fees/__init__.py`); its fee page got the same 403 in the January 2027 run. The plugin stays in `scraper/banks/dbs.py` for manual runs. |
| Karur Vysya Bank | No longer scraped. Since 2026-12-09 kvb.bank.in answers with an Imperva bot check (HTTP 403) instead of the rate PDF. History up to 2026-12-08 stays on the site; the search shows a note. The fees scrape skips it too and carries over its last fee entry (`RETIRED` in `scraper/fees/__init__.py`). The plugin stays in `scraper/banks/kvb.py` for manual runs. |
| IDFC FIRST Bank | Paused. Since 2026-12-15 IDFC's firewall (Akamai) refuses the request that loads the rate table, so the rendered page has an empty table. History up to 2026-12-14 stays on the site; the search shows a note. The fees scrape skips it too and carries over its last fee entry (`RETIRED` in `scraper/fees/__init__.py`). The plugin stays in `scraper/banks/idfcfirst.py` for manual runs. |
| South Indian Bank, Bank of India, Equitas Small Finance Bank, ESAF Small Finance Bank | Blocked by Cloudflare/Akamai bot-challenge on plain HTTP GET |
| IndusInd Bank | JS/AJAX-rendered; the widget doesn't appear to expose a public rate without a booking flow |
| AU Small Finance Bank | JS-rendered widget returns "Authentication failed" without a browser session/token we don't have |
| CSB Bank | Rate page is an image (JPG), no extractable text — would need OCR |
| UCO Bank | Rate is an Excel (.xlsx) download, not HTML/PDF |
| Nainital Bank, Jana Small Finance Bank | No retail forex/NRI presence found |
| Utkarsh Small Finance Bank | Only stale, outward-remittance-only PDFs found — no current inward TT Buy rate |
| Standard Chartered India | PDF exists but TT and Bills rates are merged into one ambiguous column — can't isolate TT Buy reliably |
| Yes Bank, Punjab & Sind Bank | Unresolved — site access was inconclusive during research (mid-domain-migration / DNS failure respectively); worth a retry |
