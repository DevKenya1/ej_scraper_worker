export async function scraperFetch(path: string, init: RequestInit = {}) {
  const base = process.env.SCRAPER_API_URL
  const key = process.env.SCRAPER_API_KEY
  if (!base || !key) {
    return new Response(JSON.stringify({ error: 'Scraper service not configured' }), { status: 503 })
  }
  return fetch(`${base.replace(/\/$/, '')}/api/${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${key}`, ...(init.headers || {}) },
    cache: 'no-store',
  })
}
