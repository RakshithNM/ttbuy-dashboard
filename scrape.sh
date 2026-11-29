#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

# data/ is a clone of the private data repo. Without it the scraper starts a
# new, empty history. To see the real data, use the site or its feed.
if [ ! -d data/.git ]; then
  echo "note: data/ is not a clone of the data repo; starting with no history." >&2
fi

BANKS="${BANKS:-axis,iob,bob,canara,icici,sbi,hdfc,kotak,idbi,bandhan,hsbc,jkbank,kvb,citibank,ujjivan,dcb,idfcfirst,dbs,pnb,rbl,unionbank,skydo,remitly}"

BANKS="$BANKS" \
MAX_SNAPSHOTS=0 \
INCLUDE_LIVE=1 \
.venv/bin/python3 -m scraper.main

.venv/bin/python3 -m scraper.benchmarks
.venv/bin/python3 -m scraper.export_json
cp data/rates.json site/public/data/rates.json
cp data/benchmarks.json site/public/data/benchmarks.json
cp data/status.json site/public/data/status.json
