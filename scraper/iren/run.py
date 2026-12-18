"""Command line entry point.

Examples
  # Look at what would be found, without downloading or writing anything
  python -m iren.run --agencies "Fontana" --since 2025-01-01 --stages discover --dry-run

  # One-time backfill for the pilot (5 years back)
  python -m iren.run --mode backfill --pilot --since 2021-07-01

  # Weekly top-up (what the GitHub Action runs)
  python -m iren.run --mode weekly --pilot --days 21
"""
import argparse
import logging
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from . import config
from .adapters import ADAPTERS, Http
from .db import DB, DryDB
from .fetch import fetch_one, known_hashes, known_urls

log = logging.getLogger("iren")
STAGES = ["discover", "fetch", "review", "link", "score"]   # also: rescope (label old flags)


def load_sources(path=None):
    path = path or Path(__file__).resolve().parent.parent / "sources.yaml"
    return yaml.safe_load(open(path))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["backfill", "weekly", "manual"], default="manual")
    ap.add_argument("--agencies", help="Comma-separated agency names (default: all in sources.yaml)")
    ap.add_argument("--pilot", action="store_true", help="Only agencies marked is_pilot")
    ap.add_argument("--since", help="YYYY-MM-DD")
    ap.add_argument("--until", help="YYYY-MM-DD (default today)")
    ap.add_argument("--days", type=int, help="Look back N days instead of --since")
    ap.add_argument("--stages", default=",".join(STAGES))
    ap.add_argument("--max-docs", type=int, help="Cap new downloads per agency (good for a first test)")
    ap.add_argument("--single-stage", action="store_true", help="Skip the second (stronger) AI pass")
    ap.add_argument("--refresh", action="store_true", help="Re-download links already in the library")
    ap.add_argument("--dry-run", action="store_true", help="Discover only; print what would be fetched")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    until = date.fromisoformat(a.until) if a.until else date.today()
    since = (until - timedelta(days=a.days)) if a.days else (date.fromisoformat(a.since) if a.since else until - timedelta(days=21))
    stages = [s.strip() for s in a.stages.split(",")]
    sources = load_sources()

    db = DryDB([]) if a.dry_run else DB()
    agencies = {} if a.dry_run else {r["name"]: r for r in db.select("agencies", {"select": "*", "limit": 1000})}
    names = [n.strip() for n in a.agencies.split(",")] if a.agencies else list(sources)
    if a.pilot and agencies:
        names = [n for n in names if agencies.get(n, {}).get("is_pilot")]
    missing = [n for n in names if n not in sources]
    if missing:
        log.warning("No sources configured for: %s", ", ".join(missing))
    names = [n for n in names if n in sources]

    stats = {"docs_found": 0, "docs_new": 0, "pages_screened": 0, "pages_to_ai": 0, "signals_new": 0,
             "est_cost_usd": 0, "errors": []}
    run_id = None
    if not a.dry_run:
        run_id = db.insert("scrape_runs", {"mode": a.mode, "agencies": names})[0]["id"]

    http = Http()
    reviewer = None
    for name in names:
        agency = agencies.get(name, {"id": 0, "name": name, "agency_type": "?", "county": "?"})
        log.info("== %s (%s to %s)", name, since, until)

        if "discover" in stages or "fetch" in stages:
            seen_urls = set() if (a.dry_run or a.refresh) else known_urls(db, agency["id"])
            seen_hashes = set() if a.dry_run else known_hashes(db, agency["id"])
            fetched = 0
            for src in sources[name]:
                adapter = ADAPTERS[src["adapter"]](http, src.get("params", {}), since, until)
                try:
                    for ref in adapter.discover():
                        stats["docs_found"] += 1
                        if a.dry_run or "fetch" not in stages:
                            print(f"  [{ref.doc_type:13}] {ref.meeting_date or '----------'}  {ref.title[:90]}\n"
                                  f"                 {ref.url}")
                            continue
                        if ref.url in seen_urls:
                            continue
                        if a.max_docs and fetched >= a.max_docs:
                            break
                        try:
                            if fetch_one(db, http, agency["id"], ref, seen_hashes, stats):
                                fetched += 1
                            seen_urls.add(ref.url)
                        except Exception as e:
                            stats["errors"].append({"agency": name, "url": ref.url, "error": str(e)[:300]})
                except Exception as e:
                    log.warning("%s / %s failed: %s", name, src["adapter"], e)
                    stats["errors"].append({"agency": name, "adapter": src["adapter"], "error": str(e)[:300]})

        if a.dry_run:
            continue
        if "review" in stages:
            from .review import Reviewer, review_pending
            reviewer = reviewer or Reviewer()
            review_pending(db, reviewer, agency, stats, two_stage=not a.single_stage)
        if "rescope" in stages:
            from .review import Reviewer
            from .rescope import rescope
            reviewer = reviewer or Reviewer()
            rescope(db, reviewer, agency["id"], stats)
        if "link" in stages:
            from .link import link_over_time, match_buildings
            match_buildings(db, agency["id"])
            link_over_time(db, agency["id"])
        if "score" in stages:
            from .score import score_agency
            score_agency(db, agency["id"])

    log.info("Done: %s", {k: v for k, v in stats.items() if k != "errors"})
    if stats["errors"]:
        log.info("%d errors (first 5): %s", len(stats["errors"]), stats["errors"][:5])
    if run_id:
        status = "ok" if not stats["errors"] else ("partial" if stats["docs_new"] or stats["signals_new"] else "failed")
        cols = ("docs_found", "docs_new", "pages_screened", "pages_to_ai", "signals_new", "est_cost_usd", "errors")
        db.update("scrape_runs", {"id": run_id}, {**{k: stats[k] for k in cols if k in stats},
                                                  "finished_at": datetime.utcnow().isoformat(), "status": status})
    return 0


if __name__ == "__main__":
    sys.exit(main())
