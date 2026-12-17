"""Granicus ViewPublisher pages (e.g. https://rccd.granicus.com/ViewPublisher.php?view_id=1).

The publisher page is a table of meetings with Agenda / Minutes links (AgendaViewer.php,
MinutesViewer.php). Those links often redirect to a PDF; when they return HTML we keep the HTML.
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import Adapter, DocRef, fiscal_year_for, parse_date

COUNCIL = r"city council|town council|board of directors|board of trustees|board of supervisors|successor agency"


class Granicus(Adapter):
    name = "granicus"

    def discover(self):
        for url in self.p["publisher_urls"]:
            r = self.http.get(url)
            r.raise_for_status()
            soup = BeautifulSoup(r.content, "html.parser")
            for tr in soup.find_all("tr"):
                text = re.sub(r"\s+", " ", tr.get_text(" ", strip=True))
                d = parse_date(text)
                if not d or not self.in_range(d) or not re.search(self.p.get("bodies") or COUNCIL, text, re.I):
                    continue
                name = text[:120]
                for a in tr.find_all("a", href=True):
                    href = a["href"]
                    if "AgendaViewer" in href or "agenda" in a.get_text("", strip=True).lower():
                        kind = "agenda"
                    elif "MinutesViewer" in href or "minutes" in a.get_text("", strip=True).lower():
                        kind = "minutes"
                    else:
                        continue
                    yield DocRef(urljoin(url, href), f"{name} {kind}", kind, d, fiscal_year_for(d))
