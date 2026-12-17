"""Simbli / eBoard Solutions (school districts: CNUSD, TVUSD, MVUSD).

Simbli sits behind bot protection that blocks plain HTTP requests, so this adapter drives a real
headless Chromium with Playwright. It opens the meeting listing, collects ViewMeeting links in the
date range, then on each meeting page collects attachment links with their agenda-item titles.

This is the adapter most likely to need tuning on its first live run: Simbli's page structure is
not documented and the listing may page through older years with buttons. Run it alone first:
    python -m iren.run --agencies "Temecula Valley USD" --stages discover --since 2025-07-01
"""
import re
from urllib.parse import urljoin

from .base import Adapter, DocRef, fiscal_year_for, guess_doc_type, parse_date
from .. import config


class Simbli(Adapter):
    name = "simbli"

    def discover(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:
            raise RuntimeError("Simbli needs Playwright: pip install playwright && playwright install chromium") from e

        refs = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(user_agent=config.USER_AGENT)
            page.goto(self.p["listing_url"], wait_until="networkidle", timeout=90_000)
            meetings = {}
            for _ in range(self.p.get("max_listing_pages", 30)):
                for a in page.query_selector_all("a[href*='ViewMeeting']"):
                    href = urljoin(page.url, a.get_attribute("href"))
                    row = a.evaluate("el => (el.closest('tr') || el).innerText") or ""
                    meetings[href] = re.sub(r"\s+", " ", row)
                nxt = page.query_selector("a:has-text('Next'), a:has-text('Load More'), input[value*='More']")
                if not nxt:
                    break
                oldest = min((parse_date(t) for t in meetings.values() if parse_date(t)), default=None)
                if oldest and oldest < self.since:
                    break
                nxt.click()
                page.wait_for_load_state("networkidle")

            for url, row in meetings.items():
                d = parse_date(row)
                if not self.in_range(d):
                    continue
                fy = fiscal_year_for(d)
                try:
                    page.goto(url, wait_until="networkidle", timeout=90_000)
                except Exception:
                    continue
                refs.append(DocRef(url, f"Board meeting {d} agenda", "agenda", d, fy, {"html": True}))
                for a in page.query_selector_all("a[href*='Attachment'], a[href$='.pdf'], a[href*='Minutes']"):
                    href = urljoin(page.url, a.get_attribute("href") or "")
                    item = a.evaluate(
                        "el => { const r = el.closest('tr, li, .agenda-item, div'); return r ? r.innerText : el.innerText }"
                    ) or ""
                    title = re.sub(r"\s+", " ", f"{a.inner_text()} — {item}")[:300]
                    if "minutes" in title.lower():
                        refs.append(DocRef(href, title, "minutes", d, fy))
                    elif config.TITLE_GATE.search(title):
                        refs.append(DocRef(href, title, guess_doc_type(title, "staff_report"), d, fy))
            browser.close()
        yield from refs
