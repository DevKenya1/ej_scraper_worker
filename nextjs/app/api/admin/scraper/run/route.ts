import { NextRequest, NextResponse } from 'next/server'
import { requireAdminApi } from '@/lib/auth'
import { scraperFetch } from '@/lib/scraper'

export async function POST(req: NextRequest) {
  const denied = await requireAdminApi()
  if (denied) return denied
  const { task = 'all' } = await req.json().catch(() => ({}))
  const res = await scraperFetch('run/', { method: 'POST', body: JSON.stringify({ task }) })
  return NextResponse.json(await res.json(), { status: res.status })
}
