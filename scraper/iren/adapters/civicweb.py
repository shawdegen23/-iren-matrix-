"""CivicWeb (iCompass) document library, e.g. https://jarpd.civicweb.net/filepro/documents/60157/

Folder pages list sub-folders (/filepro/documents/<id>/) and documents (/document/<id>/...).
We walk the given start folders a few levels deep and collect documents.
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import Adapter, DocRef, fiscal_year_for, guess_doc_type, parse_date

FOLDER = re.compile(r"/filepro/documents/(\d+)")
DOC = re.compile(r"/document/(\d+)")


class CivicWeb(Adapter):
    name = "civicweb"

    def discover(self):
        base = self.p["base_url"].rstrip("/")
        todo = [(urljoin(base + "/", f"filepro/documents/{fid}/"), 0, "") for fid in self.p["folders"]]
        seen_folders, seen_docs = set(), set()
        max_depth = self.p.get("max_depth", 3)
        include = re.compile(self.p["include"], re.I) if self.p.get("include") else None   # e.g. only City Council
        while todo:
            url, depth, path = todo.pop(0)
            if url in seen_folders:
                continue
            seen_folders.add(url)
            r = self.http.get(url)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.content, "html.parser")
            for a in soup.find_all("a", href=True):
                href, text = a["href"], a.get_text(" ", strip=True)
                if DOC.search(href):
                    doc_url = urljoin(url, href)
                    if doc_url in seen_docs:
                        continue
                    seen_docs.add(doc_url)
                    label = f"{path} {text}".strip()
                    d = parse_date(text) or parse_date(path)
                    if not self.in_range(d) or (include and not include.search(label)):
                        continue
                    yield DocRef(doc_url, label[:300], guess_doc_type(label), d, fiscal_year_for(d))
                elif FOLDER.search(href) and depth < max_depth:
                    todo.append((urljoin(url, href), depth + 1, f"{path} / {text}".strip(" /")))
