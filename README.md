# I-REN Matrix

A map of I-REN agencies, their buildings, and the public records (minutes, agendas, CIPs, budgets)
that point to their next NMEC or sports field lighting project.

```
scraper/    Python pipeline: find documents → save a copy → read pages → keyword screen → AI review → link → score
web/        The app: map, connections graph, portfolio, review queue, source viewer
.github/    Weekly scraper run (GitHub Actions)
supabase/   SQL for the database
```

Database: Supabase project **I-REN Matrix** (`bgvbsjjpapsvkvlweecc`). Tables: agencies, buildings,
documents, document_pages, signals, leads, lead_signals, people, links, scrape_runs; storage bucket
`source-docs` (private) holds the saved copy of every document.

## How a document becomes a lead

1. **Discover**: an adapter lists the agency's documents (one adapter per agenda system).
2. **Fetch**: download once, fingerprint (SHA-256), save a copy, store the text of every page.
   The same file posted under a new link is skipped; an edited file gets a new row.
3. **Screen (free)**: keyword patterns flag pages that mention HVAC, lighting, field lights, pools, etc.
   Only flagged pages (plus the page after each) go to the AI.
4. **Review (paid)**: Haiku reads flagged pages and proposes signals; Sonnet re-reads the cited pages and
   corrects or drops them. Every signal must quote the page word-for-word or it is thrown away.
5. **Link**: signals are matched to buildings by name (new buildings are created from document mentions),
   and signals about the same building and measure are chained over time ("follows up").
6. **Score**: one lead per building and program, 0–100: money set aside 30, equipment trouble 20,
   planned window 15, old equipment 15, deferred 10, champion 5, minus 25 for a recent upgrade; then
   multiplied by utility fit (1 if the measure's fuel is SCE electric or SoCalGas gas, 0.6 if unknown, 0 if not).
   Confirmed signals count more than pending ones; rejected ones don't count.

## Pilot sources (scraper/sources.yaml)

| Agency | System | Adapter |
|---|---|---|
| Riverside County | media.rivcocob.org proceedings + Form 11s | rivcocob |
| San Bernardino County | Legistar API (+ older Granicus) | legistar, granicus |
| Fontana | Legistar API + Archive Center (CIP/budget) | legistar, static_pages |
| Corona-Norco, Temecula Valley, Murrieta Valley USD | Simbli (needs a headless browser) | simbli |
| Riverside CCD | rccd.edu agenda/minutes pages + bond committee | static_pages |
| Jurupa Area Rec & Parks | CivicWeb + district site | civicweb, static_pages |

## Run it

```bash
cd scraper
pip install -r requirements.txt && python -m playwright install chromium
export SUPABASE_URL=https://bgvbsjjpapsvkvlweecc.supabase.co
export SUPABASE_SERVICE_ROLE_KEY=...      # Supabase → Project Settings → API keys (secret). Never put this in the web app.
export ANTHROPIC_API_KEY=...

python -m pytest -q tests                                             # offline tests
python -m iren.run --agencies "Fontana" --since 2025-07-01 --dry-run  # see what it would find
python -m iren.run --agencies "Fontana" --since 2025-07-01 --max-docs 20   # small real run
python -m iren.run --mode backfill --pilot --since 2021-07-01        # full pilot backfill
```

**Weekly run:** push this folder to a GitHub repo and add three repository secrets:
`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `ANTHROPIC_API_KEY`. The workflow runs Mondays at 5:17 am
Pacific (last 21 days) and can be started by hand from the Actions tab for a backfill.

Costs: GitHub Actions is free at this size. AI cost per run is logged in `scrape_runs.est_cost_usd`;
the per-token prices in `scraper/iren/config.py` are estimates, so check current pricing and override
with env vars. Use `--single-stage` to skip the Sonnet pass if cost matters more than precision.

## The app

```bash
cd web
cp .env.example .env     # public URL + publishable key; data is protected by sign-in (row-level security)
npm install && npm run dev
```

Sign-in is by emailed link, and only for people already added in Supabase
(Authentication → Users → Invite user). Before deploying, set Authentication → URL Configuration →
Site URL (and redirect URLs) to the deployed address. Deploys as a static site (e.g. Vercel: build
`npm run build`, output `dist`, root `web`).

## Known gaps / next steps

- The adapters were written from each site's published structure and tested offline against sample pages;
  they haven't hit the live sites yet (this build environment can't reach them). Expect small fixes on the
  first live run, especially **Simbli** (bot protection, undocumented layout). Run each agency alone first.
- Utilities per agency are starting guesses. Per-building checks against the CEC service-territory
  layers come next, once buildings have addresses.
- Building inventory: assessor parcels (sq ft, year built) and benchmarking data (50k+ sq ft) aren't loaded yet.
- Scanned PDFs without a text layer are saved and marked "Needs OCR" but not read.
- Riverside County budget/CIP page is a TODO in sources.yaml.
