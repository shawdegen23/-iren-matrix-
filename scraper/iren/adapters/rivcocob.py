"""Riverside County Board of Supervisors proceedings on media.rivcocob.org.

Each meeting is a page like  /proceeds/2026/p2026_03_24.htm  with item PDFs (Form 11 staff reports)
in  /proceeds/2026/p2026_03_24_files/03.35001.pdf . The board meets on Tuesdays, so we try each
Tuesday in the date range (plus any extra dates in params) and keep item PDFs whose title passes
the keyword gate, so we don't download hundreds of unrelated items.
"""
import re
from datetime import timedelta
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import Adapter, DocRef, fiscal_year_for, guess_doc_type
from .. import config

BASE = "https://media.rivcocob.org/proceeds"


class RivCoCOB(Adapter):
    name = "rivcocob"

    def meeting_dates(self):
        d = self.since + timedelta(days=(1 - self.since.weekday()) % 7)  # first Tuesday
        while d <= self.until:
            yield d
            d += timedelta(days=7)
        for extra in self.p.get("extra_dates", []):
            yield extra

    def discover(self):
        for d in self.meeting_dates():
            url = f"{BASE}/{d.year}/p{d:%Y_%m_%d}.htm"
            r = self.http.get(url)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.content, "html.parser")
            fy = fiscal_year_for(d)
            yield DocRef(url, f"Board of Supervisors proceedings {d.isoformat()}", "minutes", d, fy)
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if not href.lower().endswith(".pdf"):
                    continue
                # Item title is usually the text of the row/paragraph containing the link.
                row = a.find_parent(["tr", "p"]) or a
                title = re.sub(r"\s+", " ", row.get_text(" ", strip=True))[:300]
                if not config.TITLE_GATE.search(title):
                    continue
                yield DocRef(urljoin(url, href), title or href, guess_doc_type(title, "staff_report"), d, fy)
