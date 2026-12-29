'use client'

import { useCallback, useEffect, useState } from 'react'

type Lead = {
  id: number; name: string; category: string; area: string; phone: string; email: string
  score: number; status: string; pitch: string; whatsapp: string; map: string; notes: string
}
type Job = {
  id: number; title: string; company: string; location: string; tags: string; salary: string
  url: string; score: number; status: string; source: string
}

const LEAD_STATUSES = ['new', 'contacted', 'replied', 'won', 'skipped', 'opted_out']
const JOB_STATUSES = ['new', 'saved', 'applied', 'skipped']

export default function ScraperClient() {
  const [tab, setTab] = useState<'leads' | 'jobs'>('leads')
  const [leads, setLeads] = useState<Lead[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [status, setStatus] = useState('new')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [open, setOpen] = useState<number | null>(null)

  const load = useCallback(async () => {
    setError('')
    const res = await fetch(`/api/admin/scraper/${tab}?status=${status}`)
    const data = await res.json().catch(() => ({}))
    if (!res.ok) return setError(data.error || 'Could not load')
    tab === 'leads' ? setLeads(data.results) : setJobs(data.results)
  }, [tab, status])

  useEffect(() => { load() }, [load])

  async function update(kind: 'leads' | 'jobs', id: number, body: Record<string, string>) {
    await fetch(`/api/admin/scraper/${kind}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, ...body }),
    })
    load()
  }

  async function runNow() {
    setNotice('')
    const res = await fetch('/api/admin/scraper/run', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task: 'all' }),
    }).catch(() => null)
    setNotice(res?.ok ? 'Scrape started. Refresh in a minute or two.' : 'Could not start the scrape.')
  }

  const statuses = tab === 'leads' ? LEAD_STATUSES : JOB_STATUSES

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold">Leads & Jobs</h1>
        <div className="ml-auto flex gap-2">
          {(['leads', 'jobs'] as const).map(t => (
            <button key={t} onClick={() => { setTab(t); setStatus('new') }}
              className={`px-4 py-2 rounded-lg text-sm font-medium border ${tab === t ? 'bg-primary text-white' : 'bg-transparent'}`}>
              {t === 'leads' ? 'Client leads' : 'Job listings'}
            </button>
          ))}
          <button onClick={runNow} className="px-4 py-2 rounded-lg text-sm font-medium border bg-transparent">
            Run now
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {statuses.map(s => (
          <button key={s} onClick={() => setStatus(s)}
            className={`px-3 py-1 rounded-full text-xs border ${status === s ? 'bg-primary text-white' : ''}`}>
            {s.replace('_', ' ')}
          </button>
        ))}
      </div>

      {error && <p className="text-red-500 text-sm">{error}</p>}
      {notice && <p className="text-sm">{notice}</p>}

      {tab === 'leads' && (
        <div className="space-y-3">
          {leads.length === 0 && !error && <p className="text-sm opacity-70">Nothing here yet.</p>}
          {leads.map(l => (
            <div key={l.id} className="rounded-xl border p-4">
              <div className="flex flex-wrap items-center gap-3">
                <div>
                  <p className="font-semibold">{l.name}</p>
                  <p className="text-xs opacity-70">{l.category} · {l.area} · {l.phone || l.email}</p>
                </div>
                <span className="ml-auto rounded-full border px-2 py-0.5 text-xs">score {l.score}</span>
                <select value={l.status} onChange={e => update('leads', l.id, { status: e.target.value })}
                  className="rounded-lg border bg-transparent px-2 py-1 text-sm">
                  {LEAD_STATUSES.map(s => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
                </select>
                <button onClick={() => setOpen(open === l.id ? null : l.id)} className="text-sm underline">
                  {open === l.id ? 'Hide' : 'Pitch'}
                </button>
              </div>
              {open === l.id && (
                <div className="mt-3 space-y-3">
                  <textarea defaultValue={l.pitch} rows={5} className="w-full rounded-lg border bg-transparent p-2 text-sm"
                    onBlur={e => e.target.value !== l.pitch && update('leads', l.id, { pitch: e.target.value })} />
                  <div className="flex flex-wrap gap-2 text-sm">
                    {l.whatsapp && <a href={l.whatsapp} target="_blank" rel="noopener noreferrer"
                      onClick={() => update('leads', l.id, { status: 'contacted' })}
                      className="rounded-lg bg-green-600 px-3 py-1.5 text-white">Open in WhatsApp</a>}
                    {l.map && <a href={l.map} target="_blank" rel="noopener noreferrer" className="rounded-lg border px-3 py-1.5">Map</a>}
                    <button onClick={() => navigator.clipboard.writeText(l.pitch)} className="rounded-lg border px-3 py-1.5">Copy pitch</button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'jobs' && (
        <div className="space-y-3">
          {jobs.length === 0 && !error && <p className="text-sm opacity-70">Nothing here yet.</p>}
          {jobs.map(j => (
            <div key={j.id} className="flex flex-wrap items-center gap-3 rounded-xl border p-4">
              <div className="min-w-0">
                <a href={j.url} target="_blank" rel="noopener noreferrer" className="font-semibold hover:underline">{j.title}</a>
                <p className="text-xs opacity-70">{j.company} · {j.location} · {j.source}{j.salary ? ` · ${j.salary}` : ''}</p>
              </div>
              <span className="ml-auto rounded-full border px-2 py-0.5 text-xs">score {j.score}</span>
              <select value={j.status} onChange={e => update('jobs', j.id, { status: e.target.value })}
                className="rounded-lg border bg-transparent px-2 py-1 text-sm">
                {JOB_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
