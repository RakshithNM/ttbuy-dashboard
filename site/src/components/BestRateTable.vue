<script setup lang="ts">
import { track } from "../analytics";
import { computed, ref } from "vue";
import type { BankSeries, FeesByBank, FeeSlab, BenchmarksByCurrency } from "../types";
import type { CreditTimesByBank, CreditCategory } from "../creditTime";
import { shortName, sourceUrl } from "../bankPalette";
import { currencySymbol } from "../currencies";
import { useDelayedHide } from "../useDelayedHide";
import { isWaiting, lastRunTime, staleReason } from "../scrapeStatus";

const props = defineProps<{
  series: BankSeries[];
  currency: string;
  fees: FeesByBank;
  benchmarks?: BenchmarksByCurrency;
  creditTimes: CreditTimesByBank;
  consistency: { bank: string; count: number; total: number; since: string | null } | null;
  dowInsight: { day: string; diffPaise: number } | null;
  weekInsight: { week: 1 | 2 | 3 | 4; diffPaise: number } | null;
  range: string;
  todaySignal: {
    todayBest: number;
    avgBest: number;
    daysCount: number;
    direction: "above" | "below" | "near";
    trend: "up" | "down" | "flat";
  } | null;
  stableBank: {
    bank: string;
    color: string;
    variation: number;
    runner: { bank: string; variation: number } | null;
    topN: number;
  } | null;
}>();

const statPrefix = computed(() => {
  const map: Record<string, string> = {
    "7d": "7D", "30d": "30D", "90d": "90D", "1y": "1Y", "all": "All-time",
  };
  return map[props.range] ?? "Period";
});

const currentBenchmarks = computed(() => props.benchmarks?.[props.currency]);

const MONTHS_SHORT = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const sinceLabel = computed(() => {
  const since = props.consistency?.since;
  if (!since) return null;
  const [, m, d] = since.split("-").map(Number);
  return `${MONTHS_SHORT[m - 1]} ${d}`;
});

const amount = defineModel<number>("amount", { default: 1000 });
const safeAmount = computed(() => {
  const n = Number(amount.value);
  return Number.isFinite(n) && n > 0 ? n : 0;
});

// Flat amount the sending bank and SWIFT intermediaries take before the money
// reaches India, in the selected currency. No public fee chart exists, so the
// user enters what their FIRC or SWIFT tracker shows (or picks a typical one).
const deduction = defineModel<number>("deduction", { default: 0 });
const safeDeduction = computed(() => {
  const n = Number(deduction.value);
  return Number.isFinite(n) && n > 0 ? n : 0;
});
const DEDUCTION_PRESETS = [0, 15, 25];
const hasInvalidDeduction = computed(() =>
  safeAmount.value > 0 && safeDeduction.value >= safeAmount.value
);

// The secondary insights (trend, best weekday, most-often-best, volatility,
// split, time-of-credit) render as a compact chip row; clicking expands the
// full sentences. Keeps the ranked table near the top of the page.
const showInsights = ref(false);

interface InsightChip { key: string; label: string; tone: "good" | "bad" | "neutral" }

const insightChips = computed<InsightChip[]>(() => {
  const out: InsightChip[] = [];
  const t = props.todaySignal;
  if (t) {
    const label = t.direction === "above" ? `↑ Above ${t.daysCount}-day avg`
      : t.direction === "below" ? `↓ Below ${t.daysCount}-day avg`
      : `Near ${t.daysCount}-day avg`;
    out.push({ key: "today", label, tone: t.direction === "above" ? "good" : t.direction === "below" ? "bad" : "neutral" });
  }
  if (props.dowInsight) out.push({ key: "dow", label: `Peaks on ${props.dowInsight.day}s`, tone: "neutral" });
  if (props.weekInsight) {
    const wk = ["1st", "2nd", "3rd", "last"][props.weekInsight.week - 1];
    out.push({ key: "week", label: `Peaks in ${wk} week`, tone: "neutral" });
  }
  if (props.consistency) {
    const c = props.consistency;
    out.push({ key: "consistency", label: `${shortName(c.bank)} best ${c.count}/${c.total} days`, tone: "neutral" });
  }
  if (props.stableBank) out.push({ key: "stable", label: `${shortName(props.stableBank.bank)} most stable`, tone: "neutral" });
  if (splitSuggestion.value) out.push({ key: "split", label: `Split saves ₹${formatInr(splitSuggestion.value.savings)}`, tone: "good" });
  out.push({ key: "credit", label: "Rate set at time of credit", tone: "neutral" });
  return out;
});
// What reaches an Indian bank after the deduction. Platforms skip the SWIFT
// chain, so they convert the full safeAmount.
const bankAmount = computed(() =>
  safeAmount.value > 0 ? Math.max(0, safeAmount.value - safeDeduction.value) : 0
);

interface DataRow {
  bank: string;
  color: string;
  wrapped: boolean;
  category: "bank" | "platform" | "benchmark";
  hasData: true;
  ttbuy: number;
  date: string;
  publishedAt: string | null;
  // Straight rate × amount conversion, before any fee.
  grossReceive: number;
  // Approximate flat fee for the standard/individual case, in rupees — 0
  // when confirmed free or when unknown (see feeUnknown).
  feeInr: number;
  // True when we don't have a confirmed fee for this bank — netReceive is
  // then just grossReceive (best case, not a guarantee), and the UI marks
  // it as approximate rather than silently treating "unknown" as "free".
  feeUnknown: boolean;
  netReceive: number;
  // Change vs the previous calendar day's rate; null when the previous
  // scraped point isn't from the day right before (a bank missed a day, or
  // this is the first point on record) — showing a delta across a gap would
  // misrepresent it as a single day's move.
  delta: number | null;
  // Rupees you'd net less than the best bank, at the chosen amount — 0 for
  // the best bank itself. Based on netReceive, not the raw TT Buy rate, so
  // a better rate can still lose to a lower-fee bank here.
  gapToBest: number;
  // % below the mid-market (interbank) rate; null when no benchmark is available.
  markupPct: number | null;
  // 5-day linear-regression trend direction — null when fewer than 3 points available.
  momentum: "up" | "down" | "flat" | null;
}

interface EmptyRow {
  bank: string;
  color: string;
  wrapped: boolean;
  category: "bank" | "platform" | "benchmark";
  hasData: false;
}

type Row = DataRow | EmptyRow;

function formatDate(iso: string): string {
  const [, month, day] = iso.split("-").map(Number);
  const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  return `${MONTHS[month - 1]} ${day}`;
}

const hasInvalidAmount = computed(() => {
  const n = Number(amount.value);
  return !Number.isFinite(n) || n <= 0;
});

function feeFromSlabs(slabs: FeeSlab[], grossInr: number): number {
  for (const s of slabs) {
    if (s.up_to === null || grossInr <= s.up_to) return s.fee_inr;
  }
  return 0;
}

function computeMomentum(points: { ttbuy: number }[]): "up" | "down" | "flat" | null {
  const last = points.slice(-5);
  if (last.length < 3) return null;
  const n = last.length;
  let sumX = 0, sumY = 0, sumXY = 0, sumXX = 0;
  for (let i = 0; i < n; i++) {
    sumX += i; sumY += last[i].ttbuy;
    sumXY += i * last[i].ttbuy; sumXX += i * i;
  }
  const slope = (n * sumXY - sumX * sumY) / (n * sumXX - sumX * sumX);
  const totalChange = slope * (n - 1);
  if (totalChange > 0.05) return "up";
  if (totalChange < -0.05) return "down";
  return "flat";
}

// markupPct is "% below mid-market": positive = worse than mid, negative =
// better than mid (platforms sometimes beat it). Round first so a tiny value
// never renders as "−0.0%".
function formatMarkup(pct: number): string {
  const r = Math.round(pct * 10) / 10;
  if (r === 0) return "0.0%";
  return r > 0 ? `−${r.toFixed(1)}%` : `+${Math.abs(r).toFixed(1)}%`;
}

function isPreviousCalendarDay(earlierDate: string, laterDate: string): boolean {
  const earlier = new Date(`${earlierDate}T00:00:00Z`);
  const later = new Date(`${laterDate}T00:00:00Z`);
  const diffDays = (later.getTime() - earlier.getTime()) / 86_400_000;
  return diffDays === 1;
}

const rows = computed<Row[]>(() => {
  const bankDataRows: Omit<DataRow, "gapToBest">[] = [];
  const bankEmptyRows: EmptyRow[] = [];
  const platformDataRows: Omit<DataRow, "gapToBest">[] = [];
  const platformEmptyRows: EmptyRow[] = [];

  for (const s of props.series) {
    if (s.category === "benchmark") continue;
    const isPlatformRow = s.category === "platform";
    const last = s.points[s.points.length - 1];
    if (!last) {
      const emptyRow: EmptyRow = { bank: s.name, color: s.color, wrapped: s.wrapped, category: s.category, hasData: false };
      if (isPlatformRow) platformEmptyRows.push(emptyRow);
      else bankEmptyRows.push(emptyRow);
      continue;
    }
    const prev = s.points.length >= 2 ? s.points[s.points.length - 2] : null;
    const showDelta = prev !== null && isPreviousCalendarDay(prev.date, last.date);
    // Platforms credit the full converted amount to the recipient (sender pays
    // the platform fee on their side), so feeInr=0 and feeUnknown=false, and
    // no intermediary deduction applies.
    const fee = isPlatformRow ? null : props.fees[s.name];
    const grossReceive = last.ttbuy * (isPlatformRow ? safeAmount.value : bankAmount.value);
    const feeUnknown = isPlatformRow ? false : (!fee?.fee_slabs && fee?.fee_inr == null);
    const feeInr = isPlatformRow ? 0 : (
      fee?.fee_slabs ? feeFromSlabs(fee.fee_slabs, grossReceive) : (fee?.fee_inr ?? 0)
    );
    const benchmark = currentBenchmarks.value?.midMarket ?? currentBenchmarks.value?.rbiReference ?? null;
    const row: Omit<DataRow, "gapToBest"> = {
      bank: s.name,
      color: s.color,
      wrapped: s.wrapped,
      category: s.category,
      hasData: true,
      ttbuy: last.ttbuy,
      date: last.date,
      publishedAt: last.publishedAt ?? null,
      grossReceive,
      feeInr,
      feeUnknown,
      netReceive: Math.max(0, grossReceive - feeInr),
      delta: showDelta ? last.ttbuy - prev!.ttbuy : null,
      markupPct: benchmark ? (benchmark - last.ttbuy) / benchmark * 100 : null,
      momentum: computeMomentum(s.points),
    };
    if (isPlatformRow) platformDataRows.push(row);
    else bankDataRows.push(row);
  }

  // Banks: ranked by what you'd actually walk away with (rate minus fee).
  // Stale banks (last date behind the freshest bank) go after every fresh
  // bank, newest date first, so an old rate never ranks as "best".
  // Banks with no data sort after every bank that has a rate to show.
  bankDataRows.sort((a, b) => b.date.localeCompare(a.date) || b.netReceive - a.netReceive);
  const bestBankNet = bankDataRows[0]?.netReceive ?? 0;
  const banksWithGap = bankDataRows.map((r) => ({ ...r, gapToBest: bestBankNet - r.netReceive }));

  // Platforms: sorted by netReceive just like banks; gapToBest is vs the best
  // bank so users can see how each platform compares to the bank leader.
  platformDataRows.sort((a, b) => b.netReceive - a.netReceive);
  const platformsWithGap = platformDataRows.map((r) => ({ ...r, gapToBest: bestBankNet - r.netReceive }));

  return [...banksWithGap, ...bankEmptyRows, ...platformsWithGap, ...platformEmptyRows];
});

const bestBank = computed(() => rows.value.find((r) => r.hasData && r.category === "bank")?.bank ?? null);
const bestPlatform = computed(() => rows.value.find((r) => r.hasData && r.category === "platform")?.bank ?? null);

// Stale = bank's last date is behind the freshest date seen across all banks.
// This fires only when some banks are behind others, not when the whole
// scraper hasn't run yet (in which case every bank shows the same old date).
const latestDate = computed(() => {
  const dates = rows.value.filter(r => r.hasData && r.category === "bank").map(r => (r as DataRow).date);
  return dates.length ? [...dates].sort().at(-1)! : null;
});

const shareText = computed<string | null>(() => {
  const best = rows.value.find((r): r is DataRow => r.hasData && r.category === "bank");
  if (!best) return null;
  const lines: string[] = [
    `Best ${props.currency} rate today: ${shortName(best.bank)} at ₹${best.ttbuy.toFixed(2)}/${props.currency}`,
  ];
  if (rateSpread.value?.receiveGap != null) {
    lines.push(`₹${formatInr(rateSpread.value.receiveGap)} more than the worst bank on ${currencySymbol(props.currency)}${formatInr(safeAmount.value)}`);
  }
  lines.push("https://ttbuyrates.rakshithnettar.com");
  return lines.join("\n");
});

function shareViaWhatsApp() {
  if (!shareText.value) return;
  track("share", { method: "whatsapp", content_type: "rates" });
  window.open(`https://wa.me/?text=${encodeURIComponent(shareText.value)}`, "_blank", "noopener");
}

const staleBanks = computed<DataRow[]>(() => {
  if (!latestDate.value) return [];
  return rows.value.filter((r): r is DataRow => r.hasData && r.category === "bank" && r.date < latestDate.value!);
});

const rateSpread = computed(() => {
  const bankDataRows = rows.value.filter((r): r is DataRow => r.hasData && r.category === "bank" && r.date === latestDate.value);
  if (bankDataRows.length < 2) return null;
  const best = bankDataRows[0];
  const worst = bankDataRows[bankDataRows.length - 1];
  const rateGap = best.ttbuy - worst.ttbuy;
  if (rateGap <= 0.004) return null;
  // Always express the gap at the full safeAmount so the spread message stays
  // stable regardless of the deduction (it applies equally to all banks and
  // cancels out in the difference, apart from rate-gap × deduction — add
  // that back).
  const receiveGap = safeAmount.value > 0
    ? (best.netReceive - worst.netReceive) + safeDeduction.value * rateGap
    : null;
  return { rateGap, receiveGap };
});

// "No newer rate at the 11:05 AM check" once in the "Older rates" header,
// when at least one stale bank's page was read but still showed an old rate.
const staleSectionNote = computed(() => {
  if (!latestDate.value) return "";
  const time = lastRunTime();
  const check = time && staleBanks.value.some((r) => isWaiting(r.bank)) ? ` No newer rate at the ${time} check.` : "";
  return `Not updated on ${formatDate(latestDate.value)}.${check} Ranked by date, then amount.`;
});

const firstPlatformIndex = computed(() => rows.value.findIndex((r) => r.category === "platform"));
const firstStaleIndex = computed(() =>
  latestDate.value ? rows.value.findIndex((r) => r.hasData && r.category === "bank" && r.date < latestDate.value!) : -1,
);

function formatInr(value: number): string {
  return value.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

function deltaDirection(delta: number): "up" | "down" | "flat" {
  if (delta > 0.004) return "up";
  if (delta < -0.004) return "down";
  return "flat";
}

// Fee tooltip is positioned via getBoundingClientRect + position:fixed rather
// than a plain CSS :hover reveal, so it isn't clipped by .table-wrap's
// overflow:auto (needed for horizontal scroll on narrow screens) — same
// approach LineChart.vue uses for its own tooltip for the same reason.
const feeTooltip = useDelayedHide<string>(100);
const activeFeeBank = feeTooltip.current;
const feeTooltipPos = ref({ top: 0, left: 0 });
const cancelHideFeeTooltip = feeTooltip.cancelHide;
const scheduleHideFeeTooltip = feeTooltip.scheduleHide;

// open_fee_info is sent once per bank per page load, whether hover or tap
// opened it, so moving the mouse across the icons does not flood GA.
const feeInfoTracked = new Set<string>();

function showFeeTooltip(bank: string, evt: Event) {
  if (!feeInfoTracked.has(bank)) {
    feeInfoTracked.add(bank);
    track("open_fee_info", { panel: "today", bank });
  }
  const target = evt.currentTarget as HTMLElement;
  const rect = target.getBoundingClientRect();
  const tooltipWidth = 280;
  const left = Math.min(rect.left, window.innerWidth - tooltipWidth - 12);
  feeTooltipPos.value = { top: rect.bottom + 6, left: Math.max(12, left) };
  feeTooltip.show(bank);
}

// Click/tap needs its own toggle rather than relying on :focus — clicking a
// <button> doesn't reliably move keyboard focus to it (WebKit in particular
// never does), so a focus-only "open" handler leaves click/tap silently
// doing nothing. Native buttons already fire "click" on Enter/Space, so this
// alone covers keyboard activation too — no separate @focus handler needed
// (which previously caused a double-toggle: click also focusing the button
// in browsers that do focus on click, opening then immediately re-closing).
function toggleFeeTooltip(bank: string, evt: Event) {
  if (activeFeeBank.value === bank) {
    feeTooltip.hide();
  } else {
    showFeeTooltip(bank, evt);
  }
}

const feeTooltipStyle = computed(() => ({
  top: `${feeTooltipPos.value.top}px`,
  left: `${feeTooltipPos.value.left}px`,
}));

const activeFee = computed(() => (activeFeeBank.value ? props.fees[activeFeeBank.value] ?? null : null));

const expandedBank = ref<string | null>(null);

function toggleExpand(bank: string, evt: Event) {
  // Don't toggle if clicking the fee-info button itself (it has its own hover/click logic)
  const target = evt.target as HTMLElement;
  if (target.closest('.fee-info') || target.closest('a')) return;
  expandedBank.value = expandedBank.value === bank ? null : bank;
  if (expandedBank.value) track("expand_bank_row", { panel: "today", bank });
}

interface BankStats {
  avg: number | null;
  best: number | null;
  worst: number | null;
  sparkline: string;
}

const bankStats = computed(() => {
  const map = new Map<string, BankStats>();
  for (const s of props.series) {
    if (s.points.length === 0) continue;
    let sum = 0, min = Infinity, max = -Infinity;
    for (const p of s.points) {
      sum += p.ttbuy;
      if (p.ttbuy < min) min = p.ttbuy;
      if (p.ttbuy > max) max = p.ttbuy;
    }
    const avg = sum / s.points.length;

    const w = 120, h = 44, pad = 2;
    let sparkline = "";
    if (s.points.length > 1) {
      const yRange = max > min ? (max - min) : 1;
      const pts = s.points.map((p, i) => {
        const x = pad + (i / (s.points.length - 1)) * (w - pad * 2);
        const y = pad + (1 - (p.ttbuy - min) / yRange) * (h - pad * 2);
        return `${x},${y}`;
      });
      sparkline = `M ${pts.join(" L ")}`;
    }

    map.set(s.name, { avg, best: max, worst: min, sparkline });
  }
  return map;
});

const sparklines7d = computed(() => {
  const map = new Map<string, string>();
  for (const s of props.series) {
    const pts = s.points.slice(-7);
    if (pts.length < 2) continue;
    const W = 48, H = 18, PAD = 1;
    const rates = pts.map(p => p.ttbuy);
    const min = Math.min(...rates);
    const max = Math.max(...rates);
    const yRange = max > min ? max - min : 1;
    const coords = pts.map((p, i) => {
      const x = PAD + (i / (pts.length - 1)) * (W - PAD * 2);
      const y = PAD + (1 - (p.ttbuy - min) / yRange) * (H - PAD * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    map.set(s.name, `M ${coords.join(" L ")}`);
  }
  return map;
});

function creditLabel(category: CreditCategory): string {
  if (category === "same-day") return "Same day";
  if (category === "1-2-days") return "1–2 days";
  if (category === "2-3-days") return "2–3 days";
  return "Not published";
}

function creditClass(category: CreditCategory): string {
  const map: Record<CreditCategory, string> = {
    "same-day": "same-day",
    "1-2-days": "one-two-days",
    "2-3-days": "two-three-days",
    "not-published": "not-published",
  };
  return map[category];
}

interface SplitSuggestion {
  bankA: string;
  bankB: string;
  amtA: number;
  amtB: number;
  savings: number;
}

// Try every ordered pair of different banks and every fee-slab boundary as
// a candidate split point. The only splits worth surfacing are those where
// gross INR to one bank sits just under a slab threshold — that's where
// the fee drops enough to beat the best single-bank option.
const splitSuggestion = computed<SplitSuggestion | null>(() => {
  if (!safeAmount.value) return null;
  const bankRows = rows.value.filter((r): r is DataRow => r.hasData && r.category === "bank");
  if (bankRows.length < 2) return null;

  const bestSingleNet = bankRows[0].netReceive;

  // Each half of a split is its own wire, so each pays the deduction.
  function netInr(rate: number, bank: string, fxAmt: number): number {
    const gross = rate * Math.max(0, fxAmt - safeDeduction.value);
    const fee = props.fees[bank];
    const feeInr = fee?.fee_slabs ? feeFromSlabs(fee.fee_slabs, gross) : (fee?.fee_inr ?? 0);
    return gross - feeInr;
  }

  let bestNet = bestSingleNet;
  let best: Omit<SplitSuggestion, "savings"> | null = null;

  for (let i = 0; i < bankRows.length; i++) {
    for (let j = 0; j < bankRows.length; j++) {
      if (i === j) continue;
      const rowA = bankRows[i];
      const rowB = bankRows[j];
      const feeA = props.fees[rowA.bank];
      const feeB = props.fees[rowB.bank];

      const candidates: number[] = [];

      if (feeA?.fee_slabs) {
        for (const slab of feeA.fee_slabs) {
          if (slab.up_to !== null) {
            const fxA = slab.up_to / rowA.ttbuy;
            if (fxA > 0 && fxA < safeAmount.value) candidates.push(fxA);
          }
        }
      }
      if (feeB?.fee_slabs) {
        for (const slab of feeB.fee_slabs) {
          if (slab.up_to !== null) {
            const fxB = slab.up_to / rowB.ttbuy;
            const fxA = safeAmount.value - fxB;
            if (fxA > 0 && fxA < safeAmount.value) candidates.push(fxA);
          }
        }
      }

      for (const amtA of candidates) {
        const amtB = safeAmount.value - amtA;
        if (amtA <= 0 || amtB <= 0) continue;
        const totalNet = netInr(rowA.ttbuy, rowA.bank, amtA) + netInr(rowB.ttbuy, rowB.bank, amtB);
        if (totalNet > bestNet) {
          bestNet = totalNet;
          best = { bankA: rowA.bank, bankB: rowB.bank, amtA, amtB };
        }
      }
    }
  }

  if (!best) return null;
  const savings = bestNet - bestSingleNet;
  if (savings < 50) return null;
  return { ...best, savings };
});
</script>

<template>
  <div class="best-rate">
    <div class="amount-control">
      <label for="remit-amount">If you receive</label>
      <div class="amount-field" :class="{ invalid: hasInvalidAmount }">
        <span class="prefix">{{ currencySymbol(currency) }}</span>
        <input id="remit-amount" v-model.number="amount" type="number" min="1" step="1" inputmode="decimal" class="amount-input" @change="track('change_amount', { panel: 'today', field: 'amount', fx_currency: currency, amount: Number(($event.target as HTMLInputElement).value) || 0 })" :aria-invalid="hasInvalidAmount ? 'true' : undefined" />
      </div>
      <span class="suffix">{{ currency }}, here's what each bank credits you after fees (where known)</span>
      <div class="deduction-control">
        <label for="deduction-amount">Deducted before arrival</label>
        <div class="amount-field" :class="{ invalid: hasInvalidDeduction }">
          <span class="prefix">{{ currencySymbol(currency) }}</span>
          <input id="deduction-amount" v-model.number="deduction" type="number" min="0" step="0.01" inputmode="decimal" class="amount-input deduction-input" @change="track('change_amount', { panel: 'today', field: 'deduction', fx_currency: currency, amount: Number(($event.target as HTMLInputElement).value) || 0 })" aria-describedby="deduction-note" :aria-invalid="hasInvalidDeduction ? 'true' : undefined" />
        </div>
        <div class="deduction-presets" role="group" aria-label="Typical deductions">
          <button
            v-for="p in DEDUCTION_PRESETS"
            :key="p"
            type="button"
            class="deduction-chip"
            :class="{ active: safeDeduction === p }"
            :aria-pressed="safeDeduction === p"
            @click="deduction = p; track('select_deduction', { panel: 'today', fx_currency: currency, amount: p })"
          >{{ currencySymbol(currency) }}{{ p }}</button>
        </div>
        <span id="deduction-note" class="deduction-note">
          <template v-if="safeDeduction > 0 && !hasInvalidDeduction">Bank rows convert {{ currencySymbol(currency) }}{{ formatInr(bankAmount) }}. </template>
          Sending and intermediary banks often take a flat fee on the way. Check your FIRC or the SWIFT tracker for the exact value. Remittance platforms skip this chain, so it does not apply to them.
        </span>
      </div>
    </div>

    <div v-if="rateSpread" class="spread-callout" role="note">
      <svg class="spread-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path d="M8 2v12M5 5l3-3 3 3M5 11l3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
      <span>
        Best bank beats worst by
        <span class="spread-rate">₹{{ rateSpread.rateGap.toFixed(2) }}/{{ currency }}</span>
        <template v-if="rateSpread.receiveGap !== null">
          , or <span class="spread-amount">₹{{ formatInr(rateSpread.receiveGap) }} more</span>
          on {{ currencySymbol(currency) }}{{ formatInr(safeAmount) }}
        </template>
      </span>
      <button
        v-if="shareText"
        type="button"
        class="share-rates-btn"
        @click="shareViaWhatsApp"
        aria-label="Share on WhatsApp"
      >
        <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true" fill="currentColor">
          <path d="M8 0C3.58 0 0 3.58 0 8c0 1.41.37 2.73 1.01 3.88L0 16l4.25-1.11A7.94 7.94 0 008 16c4.42 0 8-3.58 8-8s-3.58-8-8-8zm3.93 11.27c-.17.47-.97.9-1.34.95-.34.05-.77.07-1.24-.08-.29-.09-.65-.21-1.12-.41-1.97-.85-3.25-2.84-3.35-2.97-.1-.13-.8-1.06-.8-2.02 0-.96.5-1.43.68-1.63.17-.19.38-.24.51-.24l.36.01c.12 0 .28-.05.44.33.17.4.57 1.37.62 1.47.05.1.08.22.02.35-.07.13-.1.21-.2.33l-.3.35c-.1.1-.2.2-.09.4.12.2.52.85 1.11 1.37.76.68 1.4.89 1.6.99.2.1.31.08.43-.05.12-.13.5-.58.63-.78.13-.2.27-.17.45-.1l1.43.67c.17.08.28.12.32.19.05.07.05.4-.12.87z"/>
        </svg>
      </button>
    </div>

    <div v-if="staleBanks.length" class="stale-callout" role="alert">
      <svg class="stale-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path d="M8 1.5L1.5 13h13L8 1.5z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>
        <line x1="8" y1="6.5" x2="8" y2="9.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>
        <circle cx="8" cy="11.5" r="0.7" fill="currentColor"/>
      </svg>
      <span>
        Rate data for
        <strong>{{ staleBanks.slice(0, 3).map(r => shortName(r.bank)).join(', ') }}<template v-if="staleBanks.length > 3"> +{{ staleBanks.length - 3 }} more</template></strong>
        is from {{ formatDate(staleBanks[0].date) }} and may not reflect today's rate
      </span>
    </div>

    <div v-if="insightChips.length" class="insight-bar">
      <button
        v-for="chip in insightChips"
        :key="chip.key"
        type="button"
        class="insight-chip"
        :class="`insight-chip--${chip.tone}`"
        :aria-expanded="showInsights"
        aria-controls="insight-details"
        @click="showInsights = !showInsights; track('toggle_insights', { panel: 'today', state: showInsights ? 'open' : 'closed', source: 'chip' })"
      >{{ chip.label }}</button>
      <button
        type="button"
        class="insight-toggle"
        :aria-expanded="showInsights"
        aria-controls="insight-details"
        @click="showInsights = !showInsights; track('toggle_insights', { panel: 'today', state: showInsights ? 'open' : 'closed', source: 'button' })"
      >
        {{ showInsights ? 'Hide details' : 'Details' }}
        <svg viewBox="0 0 16 16" width="11" height="11" aria-hidden="true" :class="{ flipped: showInsights }">
          <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </button>
    </div>

    <div v-show="showInsights" id="insight-details" class="insight-details">
      <div v-if="todaySignal" class="today-callout" :class="todaySignal.direction" role="note">
        <svg class="today-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <polyline v-if="todaySignal.direction === 'above'" points="1,12 5,7 9,9 15,3" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
          <polyline v-else-if="todaySignal.direction === 'below'" points="1,4 5,9 9,7 15,13" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
          <polyline v-else points="1,8 5,6 9,10 15,8" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <span>
          Today's best {{ currency }} rate
          <strong>₹{{ todaySignal.todayBest.toFixed(2) }}</strong>
          is {{ todaySignal.direction === 'above' ? 'above' : todaySignal.direction === 'below' ? 'below' : 'near' }}
          the {{ todaySignal.daysCount }}-day average
          <strong>₹{{ todaySignal.avgBest.toFixed(2) }}</strong><template v-if="todaySignal.trend === 'up'">. Rates have been rising.</template><template v-else-if="todaySignal.trend === 'down'"> Rates have been falling.</template>
        </span>
      </div>

      <div v-if="dowInsight" class="dow-callout" role="note">
        <svg class="dow-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <rect x="1.5" y="2.5" width="13" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.3"/>
          <line x1="5" y1="1" x2="5" y2="4" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>
          <line x1="11" y1="1" x2="11" y2="4" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>
          <line x1="1.5" y1="6.5" x2="14.5" y2="6.5" stroke="currentColor" stroke-width="1.3"/>
          <circle cx="8" cy="10.5" r="1.2" fill="currentColor"/>
        </svg>
        <span>
          Based on history, <strong>{{ currency }} rates tend to peak on {{ dowInsight.day }}s</strong>,
          averaging ₹{{ (dowInsight.diffPaise / 100).toFixed(2) }}/{{ currency }} above the weekly mean
        </span>
      </div>

      <div v-if="weekInsight" class="week-callout" role="note">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round">
          <rect x="1.5" y="2.5" width="13" height="12" rx="2" stroke-linejoin="round"/>
          <line x1="5" y1="1" x2="5" y2="4"/>
          <line x1="11" y1="1" x2="11" y2="4"/>
          <line x1="1.5" y1="6.5" x2="14.5" y2="6.5"/>
          <rect x="3.5" y="8.5" width="3" height="3" rx="0.5" fill="currentColor" stroke="none"/>
        </svg>
        <span>
          Based on history, <strong>{{ currency }} rates tend to peak in
          {{ ['the first', 'the second', 'the third', 'the last'][weekInsight.week - 1] }} week of the month</strong>,
          averaging ₹{{ (weekInsight.diffPaise / 100).toFixed(2) }}/{{ currency }} above the monthly mean
        </span>
      </div>

      <div v-if="consistency" class="consistency-summary" role="note">
        <svg class="consistency-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <path d="M4.5 2h7v5.5a3.5 3.5 0 01-7 0V2z" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/>
          <path d="M1.5 3h3M11.5 3h3" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round"/>
          <path d="M8 9.5V12" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round"/>
          <path d="M5 14h6" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round"/>
        </svg>
        <span>
          <span class="consistency-bank">{{ shortName(consistency.bank) }}</span>
          had the best {{ currency }} rate most often: {{ consistency.count }} of {{ consistency.total }} {{ consistency.total === 1 ? 'day' : 'days' }}<template v-if="sinceLabel"> since {{ sinceLabel }}</template>
        </span>
      </div>

      <div v-if="stableBank" class="stable-callout" role="note">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="1,11 5,7 9,9 15,4"/>
          <line x1="1" y1="13" x2="15" y2="13"/>
        </svg>
        <span>
          <strong>Volatility insight: </strong>
          <strong>{{ shortName(stableBank.bank) }}</strong>
          had the lowest rate volatility among the top {{ stableBank.topN }} banks,
          varying by only ₹{{ stableBank.variation.toFixed(2) }}<template v-if="stableBank.runner">
            vs {{ shortName(stableBank.runner.bank) }}'s ₹{{ stableBank.runner.variation.toFixed(2) }}</template>
        </span>
      </div>

      <div v-if="splitSuggestion" class="split-callout" role="note">
        <svg class="split-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">
          <path d="M8 2v5M5 4l3-2 3 2"/>
          <path d="M5.5 7C3.5 7 2 8.5 2 10.5V14M10.5 7C12.5 7 14 8.5 14 10.5V14"/>
        </svg>
        <span>
          Split saves <strong class="split-save">₹{{ formatInr(splitSuggestion.savings) }}</strong>:
          send {{ currencySymbol(currency) }}{{ formatInr(Math.round(splitSuggestion.amtA)) }} to {{ shortName(splitSuggestion.bankA) }}
          + {{ currencySymbol(currency) }}{{ formatInr(Math.round(splitSuggestion.amtB)) }} to {{ shortName(splitSuggestion.bankB) }}
        </span>
      </div>

      <div class="rate-lock-callout" role="note">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="8" cy="8" r="6.5"/>
          <line x1="8" y1="7" x2="8" y2="10.5"/>
          <circle cx="8" cy="5" r="0.8" fill="currentColor" stroke="none"/>
        </svg>
        <span>
          Banks apply the exchange rate at <strong>time of credit</strong>, not when the sender initiates the SWIFT transfer.
          A Friday wire may credit on Monday at a different rate.
        </span>
      </div>

    </div>

    <div class="table-wrap">
      <table class="best-rate-table">
        <caption>
          {{ currency }} TT Buy rate by bank, ranked by what you'd actually receive after each bank's own
          inward remittance fee, not just the raw rate
        </caption>
        <thead>
          <tr>
            <th scope="col">Bank</th>
            <th scope="col" class="num">TT Buy (₹ / {{ currency }})</th>
            <th scope="col" class="num mid-col" title="How far the bank's rate is below the interbank mid-market rate (ECB, via Frankfurter). Lower % = more competitive.">vs mid-market ⓘ</th>
            <th scope="col" class="num">You receive (₹)</th>
            <th scope="col" class="num">vs best</th>
            <th scope="col">As of</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="currentBenchmarks?.midMarket" class="benchmark-row">
            <th scope="row">
              <span class="row-header">
                <span class="bank-name">Mid-market rate (ECB)</span>
              </span>
            </th>
            <td class="num"><span class="tt-val">₹{{ currentBenchmarks.midMarket.toFixed(4) }}</span></td>
            <td class="num benchmark-ref-cell">reference</td>
            <td class="num">n/a</td>
            <td class="num">n/a</td>
            <td class="td-date">Prev. day</td>
          </tr>
          <tr v-if="currentBenchmarks?.rbiReference" class="benchmark-row">
            <th scope="row">
              <span class="row-header">
                <span class="bank-name">RBI reference rate (FBIL)</span>
              </span>
            </th>
            <td class="num"><span class="tt-val">₹{{ currentBenchmarks.rbiReference.toFixed(4) }}</span></td>
            <td class="num benchmark-ref-cell">reference</td>
            <td class="num">n/a</td>
            <td class="num">n/a</td>
            <td class="td-date">Daily</td>
          </tr>
          <template v-for="(row, i) in rows" :key="row.bank">
            <tr v-if="i === firstStaleIndex" class="platform-divider">
              <td colspan="6" class="platform-section-header">
                <div class="section-label">
                  Older rates
                  <span class="platform-section-note">{{ staleSectionNote }}</span>
                </div>
              </td>
            </tr>
            <tr v-if="row.category === 'platform' && i === firstPlatformIndex" class="platform-divider">
              <td colspan="6" class="platform-section-header">
                <div class="section-label">
                  Remittance platforms
                  <span class="platform-section-note">Rate applied to your transfer, no deduction on recipient side</span>
                </div>
              </td>
            </tr>
            <tr :data-bank="row.bank" :class="{ best: row.bank === bestBank, expanded: expandedBank === row.bank, clickable: true }" :style="{ '--row-accent': row.color }" @click="toggleExpand(row.bank, $event)">
              <th scope="row">
                <span class="row-header">
                  <button
                    v-if="fees[row.bank]"
                    type="button"
                    class="fee-info"
                    aria-label="Inward remittance fee info"
                    @mouseenter="showFeeTooltip(row.bank, $event)"
                    @mouseleave="scheduleHideFeeTooltip"
                    @click="toggleFeeTooltip(row.bank, $event)"
                    @blur="scheduleHideFeeTooltip"
                  >
                    <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
                      <circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" stroke-width="1.3" />
                      <line x1="8" y1="7" x2="8" y2="11.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
                      <circle cx="8" cy="4.6" r="0.9" fill="currentColor" />
                    </svg>
                  </button>
                  <span
                    class="key"
                    :class="{ wrapped: row.wrapped }"
                    :style="{ background: row.color }"
                    aria-hidden="true"
                  ></span>
                  <span class="bank-info">
                    <span class="bank-name-row">
                      <a
                        v-if="sourceUrl(row.bank)"
                        :href="sourceUrl(row.bank)!"
                        target="_blank"
                        rel="noopener noreferrer"
                        class="bank-name bank-link"
                      >{{ shortName(row.bank) }}</a>
                      <span v-else class="bank-name">{{ shortName(row.bank) }}</span>
                      <span
                        v-if="row.hasData && row.momentum"
                        class="momentum"
                        :class="row.momentum"
                        :title="row.momentum === 'up' ? '5-day trend: rising — rate has been climbing' : row.momentum === 'down' ? '5-day trend: falling — rate has been declining' : '5-day trend: stable'"
                        aria-hidden="true"
                      >{{ row.momentum === 'up' ? '↑' : row.momentum === 'down' ? '↓' : '→' }}</span>
                    </span>
                    <span
                      v-if="consistency && row.bank === consistency.bank"
                      class="consistency-label"
                    >Best rate {{ consistency.count }} of {{ consistency.total }} {{ consistency.total === 1 ? 'day' : 'days' }}</span>
                  </span>
                  <span v-if="row.bank === bestBank" class="badge">
                    <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
                      <path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
                    </svg>
                    <span class="badge-text">Best value in banks</span>
                  </span>
                  <span v-if="row.bank === bestPlatform" class="badge">
                    <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
                      <path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
                    </svg>
                    <span class="badge-text">Best value in platforms</span>
                  </span>
                  <svg
                    class="expand-chevron"
                    :class="{ open: expandedBank === row.bank }"
                    viewBox="0 0 16 16"
                    width="12"
                    height="12"
                    aria-hidden="true"
                  >
                    <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
                  </svg>
                </span>
              </th>
              <template v-if="row.hasData">
                <td class="num">
                  <div class="ttbuy-inner">
                    <svg
                      v-if="sparklines7d.get(row.bank)"
                      class="inline-sparkline"
                      viewBox="0 0 48 18"
                      width="48"
                      height="18"
                      aria-hidden="true"
                      :title="`${shortName(row.bank)}: 7-day rate trend`"
                    >
                      <path :d="sparklines7d.get(row.bank)" fill="none" :stroke="row.color" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
                    </svg>
                    <span class="rate-val">{{ row.ttbuy.toFixed(2) }}</span>
                    <span class="delta-slot">
                      <span
                        v-if="row.delta !== null"
                        class="delta"
                        :class="deltaDirection(row.delta)"
                        :title="`${deltaDirection(row.delta) === 'flat' ? 'Unchanged' : deltaDirection(row.delta) === 'up' ? 'Up' : 'Down'} ${Math.abs(row.delta).toFixed(2)} vs previous rate`"
                      >
                        <template v-if="deltaDirection(row.delta) === 'up'">▲</template>
                        <template v-else-if="deltaDirection(row.delta) === 'down'">▼</template>
                        <template v-else>–</template>
                        {{ Math.abs(row.delta).toFixed(2) }}
                      </span>
                    </span>
                  </div>
                </td>
                <td class="num mid-col">
                  <span
                    v-if="row.markupPct !== null"
                    class="markup-pct"
                    :class="row.markupPct < 0 ? 'markup-above' : row.markupPct <= 0.75 ? 'markup-low' : row.markupPct <= 1.5 ? 'markup-mid' : 'markup-high'"
                    :title="row.markupPct < 0
                      ? `${Math.abs(row.markupPct).toFixed(2)}% above the interbank mid-market rate`
                      : `${row.markupPct.toFixed(2)}% below the interbank mid-market rate`"
                  >{{ formatMarkup(row.markupPct) }}</span>
                  <span v-else class="markup-na">—</span>
                </td>
                <td class="num receive">
                  <span
                    v-if="row.feeUnknown"
                    :title="`Fee not confirmed for this bank — showing the gross conversion (rate × amount) with no fee deducted, so the real amount you get may be a little lower.`"
                  >
                    ≈₹{{ formatInr(row.netReceive) }}
                  </span>
                  <template v-else>₹{{ formatInr(row.netReceive) }}</template>
                  <div v-if="row.feeInr > 0" class="fee-deducted">−₹{{ formatInr(row.feeInr) }} fee</div>
                </td>
                <td class="num gap" :class="{ muted: row.bank === bestBank || row.gapToBest === 0, ahead: row.gapToBest < 0 }">
                  <template v-if="row.bank === bestBank || row.gapToBest === 0"></template>
                  <template v-else-if="row.gapToBest < 0">+₹{{ formatInr(Math.abs(row.gapToBest)) }}</template>
                  <template v-else>−₹{{ formatInr(row.gapToBest) }}</template>
                </td>
                <td :class="{ 'stale-date': latestDate && row.date < latestDate }">
                  <div class="date-val">
                    {{ formatDate(row.date) }}
                    <svg v-if="latestDate && row.date < latestDate" class="stale-cell-icon" viewBox="0 0 16 16" width="10" height="10" aria-label="Stale data">
                      <title>This rate is from an earlier date and may not reflect today's rate</title>
                      <path d="M8 1.5L1.5 13h13L8 1.5z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>
                      <line x1="8" y1="6.5" x2="8" y2="9.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>
                      <circle cx="8" cy="11.5" r="0.8" fill="currentColor"/>
                    </svg>
                  </div>
                  <div v-if="row.publishedAt" class="published-time">{{ row.publishedAt }}</div>
                  <div v-if="latestDate && row.date < latestDate && staleReason(row.bank)" class="stale-reason">{{ staleReason(row.bank) }}</div>
                </td>
              </template>
              <td v-else colspan="5" class="no-data">No data for this bank</td>
            </tr>
            <tr v-if="expandedBank === row.bank" class="detail-row">
              <td colspan="6">
                <div class="detail-panel">
                  <div v-if="bankStats.has(row.bank)" class="detail-stats">
                    <div class="stat-group">
                      <div class="stat-item">
                        <span class="stat-label">{{ statPrefix }} avg</span>
                        <span class="stat-val">{{ bankStats.get(row.bank)!.avg?.toFixed(2) }}</span>
                      </div>
                      <div class="stat-item">
                        <span class="stat-label">{{ statPrefix }} best</span>
                        <span class="stat-val good">{{ bankStats.get(row.bank)!.best?.toFixed(2) }}</span>
                      </div>
                      <div class="stat-item">
                        <span class="stat-label">{{ statPrefix }} worst</span>
                        <span class="stat-val bad">{{ bankStats.get(row.bank)!.worst?.toFixed(2) }}</span>
                      </div>
                    </div>
                    <div class="sparkline-wrap">
                      <svg v-if="bankStats.get(row.bank)!.sparkline" viewBox="0 0 120 44" class="sparkline-svg">
                        <path :d="bankStats.get(row.bank)!.sparkline" fill="none" :stroke="row.color" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
                      </svg>
                      <span v-else class="sparkline-empty">Not enough data</span>
                    </div>
                  </div>
                  <div v-else class="detail-stats empty">
                    No historical data available for this period.
                  </div>

                  <div v-if="fees[row.bank]" class="detail-fees">
                    <p class="detail-fee-title">{{ fees[row.bank].rules.length ? "Inward remittance fee" : "Fee note" }}</p>
                    <div class="detail-fee-rules">
                      <div v-for="rule in fees[row.bank].rules" :key="rule.label" class="detail-fee-rule">
                        <span class="fee-label">{{ rule.label }}</span>
                        <span class="fee-charge">{{ rule.charge }}</span>
                      </div>
                    </div>
                    <p v-if="fees[row.bank].note" class="fee-note">{{ fees[row.bank].note }}</p>
                    <a :href="fees[row.bank].source_url" target="_blank" rel="noopener noreferrer" class="fee-source">
                      {{ fees[row.bank].rules.length ? "Bank's published schedule ↗" : "Learn more ↗" }}
                    </a>
                  </div>

                  <div v-if="creditTimes[row.bank]" class="detail-credit">
                    <p class="detail-credit-title">Credit time</p>
                    <span
                      v-if="creditTimes[row.bank].category !== 'not-published'"
                      class="credit-badge"
                      :class="creditClass(creditTimes[row.bank].category)"
                    >
                      <svg viewBox="0 0 16 16" width="11" height="11" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                        <circle cx="8" cy="8" r="6.5"/>
                        <polyline points="8,5 8,8.5 10.5,8.5"/>
                      </svg>
                      {{ creditLabel(creditTimes[row.bank].category) }}
                    </span>
                    <p class="credit-note">{{ creditTimes[row.bank].note }}</p>
                    <a v-if="creditTimes[row.bank].source" :href="creditTimes[row.bank].source!" target="_blank" rel="noopener noreferrer" class="fee-source">
                      Bank's published statement ↗
                    </a>
                  </div>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </div>

    <div
      v-if="activeFee"
      class="fee-tooltip"
      :style="feeTooltipStyle"
      @mouseenter="cancelHideFeeTooltip"
      @mouseleave="scheduleHideFeeTooltip"
    >
      <div class="fee-tooltip-title">
        {{ shortName(activeFee.bank) }}: {{ activeFee.rules.length ? "Inward remittance fee" : "Note" }}
      </div>
      <div v-for="rule in activeFee.rules" :key="rule.label" class="fee-rule">
        <div class="fee-label">{{ rule.label }}</div>
        <div class="fee-charge">{{ rule.charge }}</div>
      </div>
      <p v-if="activeFee.note" class="fee-note">{{ activeFee.note }}</p>
      <a :href="activeFee.source_url" target="_blank" rel="noopener noreferrer" class="fee-source">
        {{ activeFee.rules.length ? "Bank's published schedule ↗" : "Learn more ↗" }}
      </a>
    </div>
  </div>
</template>

<style scoped lang="scss">
.insight-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 0 0 12px;
}

.insight-chip {
  padding: 4px 10px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: transparent;
  font: inherit;
  font-size: 12px;
  color: var(--text-secondary);
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s, color 0.15s;

  &:hover { border-color: var(--text-muted); color: var(--text-primary); }
  &:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }

  &--good {
    color: var(--success-text);
    border-color: color-mix(in srgb, var(--success-text) 40%, var(--border));
  }

  &--bad {
    color: var(--status-critical);
    border-color: color-mix(in srgb, var(--status-critical) 40%, var(--border));
  }
}

.insight-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 6px;
  border: none;
  background: transparent;
  font: inherit;
  font-size: 12px;
  color: var(--accent);
  cursor: pointer;

  svg { transition: transform 0.15s; }
  svg.flipped { transform: rotate(180deg); }
  &:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
}

.insight-details {
  margin-bottom: 4px;
}

// Flash when the hero card jumps to a row.
tr.row-flash > td {
  animation: row-flash 1.8s ease-out;
}

@keyframes row-flash {
  0%, 25% { background: color-mix(in srgb, var(--accent) 22%, transparent); }
  100% { background: transparent; }
}

@media (prefers-reduced-motion: reduce) {
  tr.row-flash > td { animation: none; outline: 2px solid var(--accent); outline-offset: -2px; }
}
.amount-control {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--text-secondary);

  label {
    white-space: nowrap;
  }

  .suffix {
    color: var(--text-secondary);
  }
}

.deduction-control {
  flex-basis: 100%;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;

  .deduction-input {
    width: 64px;
  }
}

.deduction-presets {
  display: inline-flex;
  gap: 4px;
}

.deduction-chip {
  padding: 4px 9px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface-1);
  color: var(--text-secondary);
  font: inherit;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  cursor: pointer;

  &:hover {
    color: var(--text-primary);
  }

  &.active {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    color: var(--text-primary);
  }
}

.deduction-note {
  flex-basis: 100%;
  font-size: 0.78rem;
  line-height: 1.4;
  color: var(--text-muted);
}

.amount-field {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 0 8px;
  background: var(--surface-1);

  &.invalid {
    border-color: var(--status-critical);
  }

  .prefix {
    color: var(--text-muted);
    font-size: 13px;
  }
}

.amount-input {
  width: 100px;
  border: none;
  background: none;
  padding: 6px 4px;
  font-size: 13px;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;

  &:focus {
    outline: none;
  }

  // Hide the spinner so it doesn't fight with the $ prefix for space.
  &::-webkit-outer-spin-button,
  &::-webkit-inner-spin-button {
    -webkit-appearance: none;
    margin: 0;
  }
  -moz-appearance: textfield;
}

.spread-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 8px;
  padding: 8px 12px;
  background: color-mix(in srgb, var(--status-good) 8%, transparent);
  border: 1px solid color-mix(in srgb, var(--status-good) 22%, transparent);
  border-radius: 6px;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  .spread-icon {
    flex: none;
    color: var(--success-text);
    margin-top: 1px;
  }

  > span {
    flex: 1;
    min-width: 0;
  }

  .spread-rate {
    font-weight: 600;
    color: var(--text-primary);
    font-variant-numeric: tabular-nums;
  }

  .spread-amount {
    font-weight: 700;
    color: var(--success-text);
    font-variant-numeric: tabular-nums;
  }
}

.share-rates-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  align-self: center;
  margin-left: auto;
  padding: 3px 10px;
  border: none;
  background: transparent;
  font-size: 12px;
  color: #25d366;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s, border-color 0.15s;

  &:hover {
    background: #25d36620;
    border-color: #25d36670;
  }
}

.today-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 8px;
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  &.above {
    background: color-mix(in srgb, var(--status-good) 8%, transparent);
    border: 1px solid color-mix(in srgb, var(--status-good) 22%, transparent);
    .today-icon { color: var(--status-good); }
  }

  &.below {
    background: color-mix(in srgb, var(--status-warning) 10%, transparent);
    border: 1px solid color-mix(in srgb, var(--status-warning) 28%, transparent);
    .today-icon { color: var(--status-warning); }
  }

  &.near {
    background: var(--page-plane);
    border: 1px solid var(--border);
    .today-icon { color: var(--text-muted); }
  }

  .today-icon {
    flex: none;
    margin-top: 2px;
  }

  strong {
    font-weight: 600;
    color: var(--text-primary);
    font-variant-numeric: tabular-nums;
  }
}

.consistency-summary {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 12px;
  padding: 9px 12px;
  background: color-mix(in srgb, var(--accent) 9%, transparent);
  border-left: 2px solid var(--accent);
  border-radius: 0 6px 6px 0;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  .consistency-icon {
    flex: none;
    color: var(--accent);
    margin-top: 1px;
  }

  .consistency-bank {
    font-weight: 600;
    color: var(--text-primary);
  }
}

.stable-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 12px;
  padding: 9px 12px;
  background: color-mix(in srgb, var(--text-muted) 8%, transparent);
  border-left: 2px solid var(--text-muted);
  border-radius: 0 6px 6px 0;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  svg {
    flex: none;
    color: var(--text-muted);
    margin-top: 1px;
  }

  strong {
    font-weight: 600;
  }
}

.split-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 8px;
  padding: 8px 12px;
  background: color-mix(in srgb, var(--status-good) 8%, transparent);
  border: 1px solid color-mix(in srgb, var(--status-good) 22%, transparent);
  border-radius: 6px;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  .split-icon {
    flex: none;
    color: var(--success-text);
    margin-top: 1px;
  }

  .split-save {
    color: var(--success-text);
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
}

.table-wrap {
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.best-rate-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;

  caption {
    text-align: left;
    color: var(--text-secondary);
    font-size: 13px;
    padding: 10px 12px 0;
    margin-bottom: 4px;
  }

  th,
  td {
    padding: 8px 12px;
    text-align: left;
    border-bottom: 1px solid var(--gridline);
    white-space: nowrap;
    transition: background 80ms ease;
  }

  tbody tr:not(.platform-divider):not(.best):hover th,
  tbody tr:not(.platform-divider):not(.best):hover td {
    background: var(--page-plane);
  }

  tbody tr.clickable:not(.best):hover > th:first-child,
  tbody tr.clickable:not(.best).expanded > th:first-child {
    background-image: linear-gradient(to right, var(--row-accent) 3px, transparent 3px);
  }

  tbody tr:last-child th,
  tbody tr:last-child td {
    border-bottom: none;
  }

  tbody tr.clickable {
    cursor: pointer;

    &:not(.best):not(.platform-divider):hover .expand-chevron {
      color: var(--text-secondary);
    }
  }

  tbody tr.expanded th,
  tbody tr.expanded td {
    border-bottom: none;
  }

  tbody tr.detail-row th,
  tbody tr.detail-row td {
    padding: 0;
    border-bottom: 1px solid var(--gridline);
    background: color-mix(in srgb, var(--surface-1) 30%, var(--page-plane));
    white-space: normal;
  }

  tbody tr.detail-row:hover th,
  tbody tr.detail-row:hover td {
    background: color-mix(in srgb, var(--surface-1) 30%, var(--page-plane));
    cursor: default;
  }

  .detail-panel {
    display: flex;
    flex-wrap: wrap;
    gap: 0;
    padding: 14px 16px 18px 32px;
    box-shadow: inset 0 2px 8px -4px rgba(0,0,0,0.08);
  }

  .detail-stats {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 20px;
    flex: 1;
    min-width: 200px;
    padding-right: 20px;

    &.empty {
      color: var(--text-muted);
      font-style: italic;
      font-size: 13px;
    }
  }

  .stat-group {
    display: flex;
    gap: 20px;
  }

  .stat-item {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }

  .stat-label {
    font-size: 11px;
    text-transform: uppercase;
    color: var(--text-muted);
    font-weight: 500;
    letter-spacing: 0.03em;
  }

  .stat-val {
    font-size: 15px;
    font-weight: 600;
    color: var(--text-primary);
    font-variant-numeric: tabular-nums;

    &.good { color: var(--success-text); }
    &.bad { color: var(--status-critical); }
  }

  .sparkline-wrap {
    flex: none;
    width: 120px;
    height: 44px;
    display: flex;
    align-items: center;
  }

  .sparkline-svg {
    width: 100%;
    height: 100%;
    overflow: visible;
  }

  .sparkline-empty {
    font-size: 11px;
    color: var(--text-muted);
    font-style: italic;
  }

  .detail-fees {
    flex: 1;
    min-width: 180px;
    border-left: 1px solid var(--gridline);
    padding: 0 20px 0 20px;
  }

  .detail-fee-title {
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    color: var(--text-muted);
    margin: 0 0 8px;
  }

  .detail-fee-rules {
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin-bottom: 8px;
  }

  .detail-fee-rule {
    display: flex;
    justify-content: space-between;
    font-size: 13px;
    border-bottom: 1px solid var(--gridline);
    padding-bottom: 6px;

    &:last-child {
      border-bottom: none;
      padding-bottom: 0;
    }
  }

  thead th {
    color: var(--text-secondary);
    font-weight: 500;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.03em;
  }

  tbody th {
    font-weight: 500;
    // Deliberately not display:flex on the <th> itself — that breaks its
    // table-cell box, so its border-bottom stops stretching to match the
    // row height when a sibling <td> (e.g. a fee subtext line) is taller.
    // The flex layout lives on .row-header inside it instead.
    vertical-align: middle;
  }

  .row-header {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .bank-info {
    display: flex;
    flex-direction: column;
    gap: 1px;
    flex: 0 1 auto;
    min-width: 0;
  }

  .bank-name-row {
    display: flex;
    align-items: center;
    gap: 4px;
  }

  .bank-name {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .momentum {
    flex: none;
    font-size: 11px;
    font-weight: 700;
    line-height: 1;

    &.up   { color: var(--success-text); }
    &.down { color: var(--status-critical); }
    &.flat { color: var(--text-muted); }
  }

  .consistency-label {
    display: inline-flex;
    align-items: center;
    font-size: 10px;
    font-weight: 500;
    color: var(--text-primary);
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    padding: 1px 5px;
    border-radius: 3px;
    white-space: nowrap;
    letter-spacing: 0.01em;
  }

  .bank-link {
    color: inherit;
    text-decoration: none;

    &:hover {
      text-decoration: underline;
      text-underline-offset: 2px;
    }
  }

  .num {
    font-variant-numeric: tabular-nums;
    font-family: ui-monospace, 'Cascadia Code', 'Roboto Mono', monospace;
    text-align: right;
  }

  .receive {
    color: var(--text-primary);
    font-weight: 600;
  }

  .fee-deducted {
    font-size: 10px;
    font-weight: 400;
    color: var(--text-muted);
    white-space: nowrap;
  }

  .gap {
    color: var(--text-secondary);

    &.ahead {
      color: var(--success-text);
    }
  }

  .ttbuy-inner {
    display: flex;
    justify-content: flex-end;
    align-items: center;
    gap: 6px;
  }

  .inline-sparkline {
    flex: none;
    opacity: 0.75;
    transition: opacity 120ms ease;

    tr:hover & { opacity: 1; }

    @media (max-width: 480px) { display: none; }
  }

  // Fixed-width slot so the rate-val column stays aligned regardless of
  // whether a delta indicator is present for that row.
  .delta-slot {
    flex: none;
    min-width: 52px;
  }

  .delta {
    display: inline-block;
    font-size: 11px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;

    &.up {
      color: var(--success-text);
    }

    &.down {
      color: var(--status-critical);
    }

    &.flat {
      color: var(--text-muted);
    }
  }

  .muted {
    color: var(--text-muted);
  }

  .no-data {
    color: var(--text-muted);
    font-style: italic;
    text-align: center;
  }

  tr.platform-divider td {
    padding: 6px 12px 4px;
    border-bottom: none;
    border-top: 2px solid var(--border);
    background: var(--surface-0, var(--surface-1));
  }

  tr.platform-divider td {
    padding-top: 24px;
  }

  .mid-col {
    white-space: nowrap;
    font-size: 0.82em;
  }

  .markup-pct {
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    letter-spacing: -0.01em;

    &.markup-above { color: #22a36b; font-weight: 600; }
    &.markup-low  { color: #22a36b; }
    &.markup-mid  { color: #d08b00; }
    &.markup-high { color: #d84040; }
  }

  .markup-na, .benchmark-ref-cell {
    color: var(--text-muted);
    font-size: 0.8em;
    font-style: italic;
  }

  .benchmark-row {
    background: color-mix(in srgb, var(--surface-2) 40%, transparent);
    border-bottom: 2px solid var(--gridline);
  }

  .benchmark-row th {
    font-weight: 500;
    color: var(--text-secondary);
    font-style: italic;
  }

  .benchmark-row td {
    color: var(--text-secondary);
    font-style: italic;
  }

  .platform-section-header {
    font-size: 13px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--text-secondary);
  }

  .platform-section-note {
    font-size: 11px;
    font-weight: 400;
    text-transform: none;
    letter-spacing: 0;
    color: var(--text-secondary);
    margin-left: 8px;
    font-style: italic;
  }

  // The header cell spans the full table, which is wider than a phone
  // screen. Pin the label to the left edge and cap it at the visible width,
  // so the note wraps instead of running off-screen.
  .section-label {
    position: sticky;
    left: 8px;
    max-width: calc(100vw - 88px);
    white-space: normal;
  }

  @media (max-width: 480px) {
    font-size: 13px;

    .platform-section-header {
      font-size: 11px;
    }

    .platform-section-note {
      display: block;
      margin: 2px 0 0;
      line-height: 1.35;
    }

    th,
    td {
      padding: 8px 6px;
    }

    .badge-text {
      display: none;
    }

    .detail-panel {
      padding: 12px 8px 16px;
      flex-direction: column;
    }

    .detail-stats {
      gap: 16px;
      padding-right: 0;
    }

    .detail-fees,
    .detail-credit {
      border-left: none;
      border-top: 1px solid var(--gridline);
      padding: 12px 0;
    }
  }

  .key {
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 999px;
    flex: none;

    &.wrapped {
      outline: 1px dashed var(--text-muted);
      outline-offset: 2px;
    }
  }

  .expand-chevron {
    flex: none;
    margin-left: auto;
    color: var(--text-muted);
    transition: transform 200ms ease, color 100ms ease;

    &.open {
      transform: rotate(180deg);
      color: var(--text-secondary);
    }
  }

  .badge {
    display: inline-flex;
    align-items: center;
    flex: none;
    gap: 4px;
    color: var(--success-text);
    font-size: 12px;
    font-weight: 600;
    margin-left: 4px;
  }

  tr.best {
    background: color-mix(in srgb, var(--status-good) 8%, transparent);
  }
}

.fee-info {
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: none;
  color: var(--text-muted);
  cursor: pointer;

  &:hover,
  &:focus-visible {
    color: var(--text-primary);
    background: var(--gridline);
  }
}

.fee-tooltip {
  position: fixed;
  z-index: 20;
  width: 280px;
  max-width: calc(100vw - 24px);
  background: var(--surface-1);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 12px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
  overflow-wrap: break-word;
}

.fee-tooltip-title {
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 6px;
}

// Charge descriptions can be a short word ("Nil") or a long multi-tier
// string ("Rs.500 (up to Rs.5 lakhs), Rs.1000 (up to Rs.10 Lakhs), ...") —
// stacking label above charge (rather than a space-between row) avoids
// ever having to squeeze the charge into the remaining row width.
.fee-rule {
  padding: 4px 0;
  color: var(--text-secondary);

  .fee-label {
    font-size: 11px;
  }

  .fee-charge {
    color: var(--text-primary);
    font-weight: 500;
    line-height: 1.4;
  }
}

.fee-note {
  margin: 6px 0 0;
  padding-top: 6px;
  border-top: 1px solid var(--gridline);
  color: var(--text-muted);
  line-height: 1.4;
}

.fee-source {
  display: inline-block;
  margin-top: 8px;
  color: var(--accent);
  font-size: 11px;

  &:hover {
    text-decoration: underline;
  }
}

.rate-lock-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 8px;
  padding: 8px 12px;
  background: var(--page-plane);
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  svg {
    flex: none;
    margin-top: 1px;
  }

  strong {
    color: var(--text-secondary);
    font-weight: 600;
  }
}

.detail-credit {
  flex: 1;
  min-width: 160px;
  border-left: 1px solid var(--gridline);
  padding: 0 0 0 20px;
}

.detail-credit-title {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  color: var(--text-muted);
  margin: 0 0 8px;
}

.credit-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 999px;
  margin-bottom: 6px;

  &.same-day {
    color: var(--success-text);
    background: color-mix(in srgb, var(--status-good) 12%, transparent);
  }

  &.one-two-days {
    color: var(--warning-text);
    background: color-mix(in srgb, var(--status-warning) 14%, transparent);
  }

  &.two-three-days {
    color: var(--text-secondary);
    background: color-mix(in srgb, var(--text-muted) 12%, transparent);
  }
}

.credit-note {
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
  margin: 0 0 6px;
}

.stale-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 8px;
  padding: 8px 12px;
  background: color-mix(in srgb, var(--status-warning) 8%, transparent);
  border: 1px solid color-mix(in srgb, var(--status-warning) 28%, transparent);
  border-radius: 6px;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  .stale-icon {
    flex: none;
    color: var(--warning-text);
    margin-top: 1px;
  }

  strong {
    color: var(--text-primary);
    font-weight: 600;
  }
}

// Why a stale row is stale (from status.json). Inherits the warning color
// from .stale-date on the cell.
.stale-reason {
  font-size: 11px;
  margin-top: 2px;
  max-width: 14ch;
  white-space: normal;
  line-height: 1.3;
}

.published-time {
  font-size: 11px;
  color: var(--text-tertiary, #888);
  margin-top: 2px;
  white-space: nowrap;
}

.stale-date {
  color: var(--warning-text);

  .published-time {
    color: var(--warning-text);
  }

  .stale-cell-icon {
    color: var(--warning-text);
    vertical-align: middle;
    margin-left: 5px;
  }
}

.dow-callout,
.week-callout {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 8px;
  padding: 9px 12px;
  background: color-mix(in srgb, var(--accent) 5%, transparent);
  border-left: 2px solid color-mix(in srgb, var(--accent) 40%, transparent);
  border-radius: 0 6px 6px 0;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.4;

  .dow-icon,
  svg {
    flex: none;
    color: var(--accent);
    margin-top: 1px;
    opacity: 0.7;
  }

  strong {
    color: var(--text-primary);
    font-weight: 600;
  }
}
</style>
