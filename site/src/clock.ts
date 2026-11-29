import { ref } from "vue";

// The page's notion of "now" for date-relative views (last 7 days, this
// month, today's status).
//
// The client hydrates the prerendered HTML, so its first render must match
// the prerender exactly. Vue does not repair attribute mismatches in
// production, so a chart path built from a different "today" would stay
// wrong on screen. Both renders therefore start from the build time
// (VITE_BUILD_TIME is set in vite.config.ts). After hydration, App.vue calls
// startClock(), and every computed that reads `now` re-renders for the
// visitor's real date.
export const now = ref<number>(Number(import.meta.env.VITE_BUILD_TIME) || Date.now());

export function startClock(): void {
  now.value = Date.now();
}

/** A Date for `now`, `days` days ago. */
export function daysAgo(days: number): Date {
  const d = new Date(now.value);
  d.setDate(d.getDate() - days);
  return d;
}

/** ISO date (YYYY-MM-DD, UTC) for `now`, `days` days ago. */
export function cutoffIso(days: number): string {
  return daysAgo(days).toISOString().slice(0, 10);
}
