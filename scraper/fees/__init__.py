from . import (
    axis,
    bandhan,
    bob,
    canara,
    citibank,
    cityunion,
    dbs,
    dcb,
    hdfc,
    hsbc,
    icici,
    idbi,
    idfcfirst,
    jkbank,
    kotak,
    kvb,
    iob,
    pnb,
    rbl,
    sbi,
    ujjivan,
    unionbank,
)

REGISTRY = {
    axis.PLUGIN.slug: axis.PLUGIN,
    iob.PLUGIN.slug: iob.PLUGIN,
    bob.PLUGIN.slug: bob.PLUGIN,
    sbi.PLUGIN.slug: sbi.PLUGIN,
    hdfc.PLUGIN.slug: hdfc.PLUGIN,
    kotak.PLUGIN.slug: kotak.PLUGIN,
    idbi.PLUGIN.slug: idbi.PLUGIN,
    hsbc.PLUGIN.slug: hsbc.PLUGIN,
    ujjivan.PLUGIN.slug: ujjivan.PLUGIN,
    citibank.PLUGIN.slug: citibank.PLUGIN,
    icici.PLUGIN.slug: icici.PLUGIN,
    bandhan.PLUGIN.slug: bandhan.PLUGIN,
    dcb.PLUGIN.slug: dcb.PLUGIN,
    rbl.PLUGIN.slug: rbl.PLUGIN,
    unionbank.PLUGIN.slug: unionbank.PLUGIN,
}

# Banks no longer scraped (their site blocks GitHub Actions runners). Their
# last fee entry in fees.json is carried over so the site keeps showing it
# next to their historical rates. Axis and DCB rates are paused too, but their
# fee pages are separate and loaded in the 2026-12-01 run, so they stay in
# REGISTRY.
RETIRED = {
    kvb.PLUGIN.slug: kvb.PLUGIN,  # blocked since 2026-12-09
    idfcfirst.PLUGIN.slug: idfcfirst.PLUGIN,  # blocked since 2026-12-15
    cityunion.PLUGIN.slug: cityunion.PLUGIN,  # blocked since 2026-12-19
    jkbank.PLUGIN.slug: jkbank.PLUGIN,  # blocked since 2026-12-23
    canara.PLUGIN.slug: canara.PLUGIN,  # blocked since 2026-12-25
    pnb.PLUGIN.slug: pnb.PLUGIN,  # blocked since 2026-12-26
    dbs.PLUGIN.slug: dbs.PLUGIN,  # blocked since 2026-12-30
}
