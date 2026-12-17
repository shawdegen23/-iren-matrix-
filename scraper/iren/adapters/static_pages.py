"""Plain web pages that link to PDFs (agenda archives, budget/CIP pages, bond program pages).

params:
  pages:    list of URLs to read
  include:  optional regex a PDF link (url + text) must match
  follow:   optional regex for sub-pages to read one level deeper (e.g. yearly archive pages)
  doc_type: optional fixed type (otherwise guessed from the link text)
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import Adapter, DocRef, fiscal_year_for, guess_doc_type, parse_date


class StaticPages(Adapter):
    name = "static_pages"

    def _links(self, url):
        r = self.http.get(url)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.content, "html.parser")
        return [(urljoin(url, a["href"]), re.sub(r"\s+", " ", a.get_text(" ", strip=True)))
                for a in soup.find_all("a", href=True)]

    def discover(self):
        include = re.compile(self.p["include"], re.I) if self.p.get("include") else None
        follow = re.compile(self.p["follow"], re.I) if self.p.get("follow") else None
        pages, seen_pages, seen = list(self.p["pages"]), set(), set()
        while pages:
            page = pages.pop(0)
            if page in seen_pages:
                continue
            seen_pages.add(page)
            for href, text in self._links(page):
                if follow and follow.search(href) and href not in seen_pages and page in self.p["pages"]:
                    pages.append(href)
                    continue
                if not re.search(r"\.pdf($|\?)", href, re.I) or href in seen:
                    continue
                label = f"{text} {href.rsplit('/', 1)[-1]}"
                if include and not include.search(label):
                    continue
                seen.add(href)
                d = parse_date(href.rsplit("/", 1)[-1]) or parse_date(text)
                if not self.in_range(d):
                    continue
                dt = self.p.get("doc_type") or guess_doc_type(label)
                yield DocRef(href, (text or href.rsplit("/", 1)[-1])[:300], dt, d, fiscal_year_for(d))
