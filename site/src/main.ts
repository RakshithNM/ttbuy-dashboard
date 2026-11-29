import { ViteSSG } from 'vite-ssg'
import type { RouteRecordRaw } from 'vue-router'
import './style.scss'
import Root from './Root.vue'
import App from './App.vue'
import AboutPage from './AboutPage.vue'
import FeedPage from './FeedPage.vue'
import NotFoundPage from './NotFoundPage.vue'
import { BANK_PAGES, bankPagePath } from './bankPages'
import { vReveal } from './chartFx'
import { initSmoothScroll } from './smoothScroll'

const routes: RouteRecordRaw[] = [
  { path: '/', component: App },
  { path: '/about', component: AboutPage },
  { path: '/feed', component: FeedPage },
  ...BANK_PAGES.map((b) => ({ path: bankPagePath(b.slug), component: App, props: { bank: b.name } })),
  // /404 is prerendered to 404.html (vite-ssg skips the catch-all). Cloudflare
  // serves that file for unknown paths, and the catch-all hydrates it there.
  { path: '/404', component: NotFoundPage },
  { path: '/:pathMatch(.*)*', component: NotFoundPage },
]

// Hydration makes the client adopt the prerendered DOM (createSSRApp) instead
// of vite-ssg's default createApp, which empties #app and renders every node
// again from scratch: slower startup and a needless repaint.
//
// It is only correct when the HTML was prerendered for this address. The host
// can serve other HTML (an SPA fallback serves index.html for unknown paths),
// and hydrating the dashboard's markup as the 404 page leaves a broken mix.
// In that case render from scratch, as before.
function servedHtmlMatchesAddress(): boolean {
  const built = document.documentElement.dataset.ssgRoute
  if (!built) return false
  // The router ignores a trailing slash, so /about/ is /about.
  const path = decodeURIComponent(location.pathname).replace(/\/+$/, '') || '/'
  if (path === built) return true
  // 404.html serves every path that has no page of its own.
  const known = routes.some((r) => !r.path.includes(':') && r.path === path)
  return built === '/404' && !known
}

export const createApp = ViteSSG(Root, { routes }, ({ app, isClient }) => {
  app.directive('reveal', vReveal)
  if (isClient) initSmoothScroll()
}, { hydration: typeof document === 'undefined' || servedHtmlMatchesAddress() })
