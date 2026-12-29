# EJ Labs Scraper (Django)

Daily job: finds Nairobi businesses with a phone but no website (OpenStreetMap), finds matching dev/security/AI jobs
(Remotive, RemoteOK, We Work Remotely), drafts a pitch for each lead, and emails you a digest.
It never sends messages to anyone. You review and send them yourself.

## Setup
1. Supabase SQL editor: `create schema if not exists scraper; revoke all on schema scraper from anon, authenticated;`
2. Copy `.env.example` to `.env`, fill in, then locally: `pip install -r requirements.txt`, `python manage.py migrate`,
   `python manage.py scrape_jobs`, `python manage.py scrape_leads`.
3. Deploy: push this folder as its own private GitHub repo, create a Render web service (render.yaml included),
   add the env vars. In that repo add GitHub secrets: DJANGO_SECRET_KEY, DATABASE_URL, RESEND_API_KEY, DIGEST_FROM, DIGEST_TO.
   The workflow runs daily at 06:00 Nairobi time.
4. Portfolio: copy the `nextjs/` files into the portfolio, add env vars `SCRAPER_API_URL` and `SCRAPER_API_KEY`
   (same key as the Django service) to `.env.local` and Vercel, and add a "Leads & Jobs" link to the admin sidebar.

## Sending messages
Python cannot send SMS or WhatsApp by itself, it needs a gateway. The dashboard gives you a WhatsApp click-to-chat
button with the pitch prefilled, and you press send. Keep it low volume, always include the STOP line, and mark
anyone who says STOP as "opted out".
