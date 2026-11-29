// GA4 events for what people do on the page: buttons, toggles, inputs,
// which sections they reach, and how far they scroll.
//
// Events go to GA from every host, so copies of the project show up in the
// reports too. Filter by Hostname in GA to separate them. Off the
// production host, each event is also logged to the console as
// "[analytics] <event> {params}" for debugging.

const PROD_HOST = "ttbuyrates.rakshithnettar.com";

type Params = Record<string, string | number | boolean | undefined>;

declare global {
  interface Window {
    gtag?: (...args: unknown[]) => void;
  }
}

export function track(event: string, params: Params = {}): void {
  if (typeof window === "undefined") return; // prerender
  if (window.location.hostname !== PROD_HOST) console.debug("[analytics]", event, params);
  window.gtag?.("event", event, params);
}

// Panel name for section_view: its id, else its first heading, as a slug.
function sectionName(el: HTMLElement): string {
  if (el.id) return el.id;
  const heading = el.querySelector("h1, h2, h3")?.textContent ?? "";
  return heading.trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40) || "unnamed";
}

// Sends section_view once per page load when a panel crosses the middle of
// the screen. The middle line (not "50% visible") also works for panels
// taller than the screen. Returns a cleanup function.
export function trackSectionViews(selector = "section.panel"): () => void {
  if (typeof window === "undefined" || !("IntersectionObserver" in window)) return () => {};
  const seen = new Set<string>();
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const name = sectionName(entry.target as HTMLElement);
        observer.unobserve(entry.target);
        if (seen.has(name)) continue;
        seen.add(name);
        track("section_view", { section: name });
      }
    },
    { rootMargin: "-50% 0px -50% 0px" },
  );
  document.querySelectorAll<HTMLElement>(selector).forEach((el) => observer.observe(el));
  return () => observer.disconnect();
}

// Sends scroll_depth once for each of 25/50/75/100 percent of the page.
// Returns a cleanup function.
export function trackScrollDepth(marks = [25, 50, 75, 100]): () => void {
  if (typeof window === "undefined") return () => {};
  const left = new Set(marks);
  const onScroll = () => {
    const doc = document.documentElement;
    const scrollable = doc.scrollHeight - window.innerHeight;
    const percent = scrollable <= 0 ? 100 : ((window.scrollY) / scrollable) * 100;
    for (const m of [...left]) {
      if (percent + 0.5 >= m) {
        left.delete(m);
        track("scroll_depth", { percent: m });
      }
    }
    if (!left.size) window.removeEventListener("scroll", onScroll);
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  return () => window.removeEventListener("scroll", onScroll);
}
