import { NextRequest, NextResponse } from 'next/server'
import { requireAdminApi } from '@/lib/auth'
import { scraperFetch } from '@/lib/scraper'

export async function GET(req: NextRequest) {
  const denied = await requireAdminApi()
  if (denied) return denied
  const qs = req.nextUrl.searchParams.toString()
  const res = await scraperFetch(`leads/${qs ? `?${qs}` : ''}`)
  return NextResponse.json(await res.json(), { status: res.status })
}

export async function POST(req: NextRequest) {
  const denied = await requireAdminApi()
  if (denied) return denied
  const { id, ...body } = await req.json()
  if (!Number.isInteger(id)) return NextResponse.json({ error: 'bad id' }, { status: 400 })
  const res = await scraperFetch(`leads/${id}/`, { method: 'POST', body: JSON.stringify(body) })
  return NextResponse.json(await res.json(), { status: res.status })
}
