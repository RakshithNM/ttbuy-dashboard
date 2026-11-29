// Puts the scraped data files into public/data/ before a dev or build run.
// The history is not in this repo. It lives in a private data repo.
//
// 1. DATA_REPO_TOKEN is set (the Cloudflare build): download every file from
//    the private data repo and overwrite the local copies.
// 2. No token, ../data/ has the file (the owner's clone of the data repo):
//    copy it, so the local site always shows the local data.
// 3. No token, files already present: keep them.
// 4. No token, files missing (a fresh clone or CI): download the copies the
//    live site already serves, so the site builds without the private repo.
import { copyFileSync, existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const FILES = ['rates.json', 'fees.json', 'benchmarks.json', 'status.json']
const DATA_REPO = process.env.DATA_REPO || 'RakshithNM/ttbuy-dashboard-data'
const DATA_REF = process.env.DATA_REF || 'main'
const SITE_URL = 'https://ttbuyrates.rakshithnettar.com'
const token = process.env.DATA_REPO_TOKEN

const outDir = fileURLToPath(new URL('../public/data/', import.meta.url))
const localDataDir = fileURLToPath(new URL('../../data/', import.meta.url))
mkdirSync(outDir, { recursive: true })

// Workers Builds sets WORKERS_CI=1. There, a missing token must fail the
// build: the fallback below would deploy the live site's old data again.
if (process.env.WORKERS_CI && !token) {
  throw new Error('fetch-data: DATA_REPO_TOKEN is not set in the Cloudflare build variables')
}

async function download(url, headers = {}) {
  const res = await fetch(url, { headers })
  if (!res.ok) {
    const body = (await res.text()).slice(0, 200)
    throw new Error(`fetch-data: ${url.split('?')[0]}: HTTP ${res.status} ${body}`)
  }
  return res.text()
}

for (const file of FILES) {
  const dest = `${outDir}${file}`
  if (token) {
    const body = await download(
      `https://api.github.com/repos/${DATA_REPO}/contents/${file}?ref=${DATA_REF}`,
      {
        Authorization: `Bearer ${token}`,
        Accept: 'application/vnd.github.raw',
        'User-Agent': 'ttbuy-site-build',
      },
    )
    writeFileSync(dest, body)
    console.log(`fetch-data: ${file} from ${DATA_REPO}@${DATA_REF}`)
  } else if (existsSync(`${localDataDir}${file}`)) {
    copyFileSync(`${localDataDir}${file}`, dest)
    console.log(`fetch-data: ${file} from local data/`)
  } else if (existsSync(dest)) {
    console.log(`fetch-data: ${file} kept (local copy)`)
  } else {
    writeFileSync(dest, await download(`${SITE_URL}/data/${file}`))
    console.log(`fetch-data: ${file} from ${SITE_URL}`)
  }
}
