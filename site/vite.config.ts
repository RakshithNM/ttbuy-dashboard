import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { Features } from 'lightningcss'
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import type {} from 'vite-ssg/node'
import { BANK_PAGES, SITE_URL, bankPagePath } from './src/bankPages.ts'
import { buildFeed } from './src/feed.ts'

const root = fileURLToPath(new URL('.', import.meta.url))

// Writes dist/sitemap.xml after the prerender. <lastmod> is the newest rate
// date in rates.json, so each daily scrape gives Google a new date to act on
// (Google ignores changefreq and priority, but uses an accurate lastmod to
// decide when to recrawl).
function writeSitemap() {
  const rates = JSON.parse(readFileSync(`${root}public/data/rates.json`, 'utf8')) as
    Record<string, Record<string, { date: string }[]>>
  let lastmod = ''
  for (const byBank of Object.values(rates))
    for (const points of Object.values(byBank))
      for (const p of points) if (p.date > lastmod) lastmod = p.date

  const paths = ['/', '/about', '/feed', ...BANK_PAGES.map((b) => bankPagePath(b.slug))]
  const urls = paths
    .map((p) => `  <url>\n    <loc>${SITE_URL}${p}</loc>\n    <lastmod>${lastmod}</lastmod>\n  </url>`)
    .join('\n')
  writeFileSync(
    `${root}dist/sitemap.xml`,
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`,
  )
}

// Writes dist/feed.xml: a daily Atom entry with the best bank rate per
// currency, so people can follow rates in a feed reader.
function feedXml() {
  return buildFeed(JSON.parse(readFileSync(`${root}public/data/rates.json`, 'utf8')))
}

function writeFeed() {
  writeFileSync(`${root}dist/feed.xml`, feedXml())
}

// The feed only exists in dist/, so the dev server would answer /feed.xml
// with the SPA's index.html. Serve a freshly built feed there instead.
const devFeed: Plugin = {
  name: 'dev-feed',
  apply: 'serve',
  configureServer(server) {
    server.middlewares.use('/feed.xml', (_req, res) => {
      res.setHeader('Content-Type', 'application/atom+xml; charset=utf-8')
      res.end(feedXml())
    })
  },
}

// Replaces the bundled stylesheet <link> with an inline <style>. The page is
// prerendered, so its first paint needs only the HTML and the CSS; a linked
// stylesheet costs a second round trip that starts only after the HTML head
// has arrived (about 0.5s on a slow mobile connection). Inline, the whole
// first paint comes from one response. The CSS is about 16KB gzipped.
let outDir = `${root}dist`
const captureOutDir: Plugin = {
  name: 'capture-out-dir',
  // vite-ssg runs a client build and then an SSR build; the stylesheet is in
  // the client build's output folder.
  configResolved(config) {
    if (!config.build.ssr) outDir = resolve(config.root, config.build.outDir)
  },
}

function inlineStylesheet(html: string): string {
  return html.replace(
    /<link rel="stylesheet"[^>]*href="(\/assets\/[^"]+\.css)"[^>]*>/,
    (_tag, href: string) => `<style>${readFileSync(`${outDir}${href}`, 'utf8')}</style>`,
  )
}

// Runs the app's entry module only after the browser has painted the
// prerendered page once. A modulepreload keeps the download as early as
// before; only execution waits (about one frame). Without this, on a fast
// connection the app hydrates before the first paint, and Lighthouse's
// simulated throttling then counts every script and the data file as
// needed for First Contentful Paint.
function deferEntryUntilPainted(html: string): string {
  return html.replace(
    /<script type="module" crossorigin(?:="")? src="(\/assets\/[^"]+\.js)"><\/script>/,
    (_tag, src: string) =>
      `<link rel="modulepreload" crossorigin href="${src}">` +
      `<script type="module">requestAnimationFrame(()=>setTimeout(()=>import(${JSON.stringify(src)})))</script>`,
  )
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue(), devFeed, captureOutDir],
  // The prerender and the client's hydration both start from this time, so
  // date-relative views (last 7 days, today's status) match. See src/clock.ts.
  define: {
    'import.meta.env.VITE_BUILD_TIME': JSON.stringify(String(Date.now())),
  },
  ssgOptions: {
    // index.html carries the FAQPage JSON-LD for the dashboard's FAQ. The
    // about and feed pages have no FAQ, and Google treats structured data for content
    // that isn't on the page as a guideline violation, so drop it there.
    // The 404 page also drops index.html's canonical, which points at "/".
    onPageRendered: (route, html) => {
      html = deferEntryUntilPainted(inlineStylesheet(html))
      // Records which route this HTML was prerendered for; main.ts hydrates
      // only when the address matches it (see there).
      html = html.replace('<html', `<html data-ssg-route="${route}"`)
      if (route !== '/about' && route !== '/feed' && route !== '/404') return html
      html = html.replace(/<script type="application\/ld\+json">\s*\{\s*"@context": "https:\/\/schema\.org",\s*"@type": "FAQPage"[\s\S]*?<\/script>\s*/, '')
      if (route === '/404') html = html.replace(/<link rel="canonical"[^>]*>\s*/, '')
      return html
    },
    onFinished: () => {
      writeSitemap()
      writeFeed()
    },
  },
  css: {
    lightningcss: {
      // Without this, Lightning CSS's minify step down-levels light-dark()
      // into --lightningcss-light/-dark custom properties — including a
      // declaration with an intentionally empty value (e.g.
      // `--lightningcss-light: ;`), which is valid CSS but which jsdom's
      // bundled CSS parser (used during vite-ssg's SSR prerender) can't
      // parse, logging "Could not parse CSS stylesheet" at build time.
      // build.cssTarget doesn't fix this even set to versions that support
      // light-dark() natively (verified empirically) — this exclude flag is
      // the documented way to force-skip one specific down-level regardless
      // of targets, and — unlike css.lightningcss.targets — Vite's minify
      // step doesn't override it (it only overrides `targets`; verified by
      // reading vite/dist/node/chunks/node.js). This app already assumes
      // modern evergreen browsers (View Transitions API, color-mix()), so
      // native light-dark() (Chrome 123+, Safari 17.5+, Firefox 120+) is fine.
      exclude: Features.LightDark,
    },
  },
  build: {
    // vite-ssg awaits every async component during prerender, so with the
    // default per-chunk CSS splitting it collects *all* component
    // stylesheets as "needed by this page" and injects each as its own
    // render-blocking <link> — more requests and more total bytes (shared
    // styles duplicated per chunk) than one bundled file. Keep it bundled.
    cssCodeSplit: false,
    rollupOptions: {
      output: {
        manualChunks: (id) => {
          if (id.includes('node_modules/vue')) return 'vue';
          // The data JSON is imported (not fetched) so the prerender includes
          // it. Its own chunk keeps the app chunk's hash stable when the
          // daily scrape changes only the data.
          if (id.includes('/public/data/')) return 'data';
        },
        // A hashed data file name would end up inside the app chunk's import
        // and change its hash every day anyway. A fixed name breaks that
        // chain; _headers makes browsers revalidate it on every visit.
        chunkFileNames: (chunk) =>
          chunk.name === 'data' ? 'app-data/data.js' : 'assets/[name]-[hash].js',
      },
    },
  },
})
