"""Shared pieces for source adapters. An adapter turns an agency's website into a list of DocRefs."""
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Iterator, Optional
from urllib.parse import urlparse

import httpx

from .. import config


@dataclass
class DocRef:
    url: str
    title: str
    doc_type: str = "other"          # agenda, minutes, staff_report, cip, budget, ...
    meeting_date: Optional[date] = None
    fiscal_year: Optional[str] = None
    extra: dict = field(default_factory=dict)


class Http:
    """httpx client with a per-host politeness delay and a clear user agent."""
    def __init__(self):
        self.c = httpx.Client(timeout=60, follow_redirects=True, headers={"User-Agent": config.USER_AGENT})
        self._last = {}

    def get(self, url, **kw):
        host = urlparse(url).netloc
        wait = config.REQUEST_DELAY_S - (time.time() - self._last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        try:
            return self.c.get(url, **kw)
        finally:
            self._last[host] = time.time()


class Adapter:
    name = "base"

    def __init__(self, http: Http, params: dict, since: date, until: date):
        self.http, self.p, self.since, self.until = http, params, since, until

    def discover(self) -> Iterator[DocRef]:
        raise NotImplementedError

    def in_range(self, d: Optional[date]) -> bool:
        return d is None or (self.since <= d <= self.until)


# ---------- helpers ----------
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(text: str) -> Optional[date]:
    """Find a date in a title, link text or file name. Returns None when unsure."""
    if not text:
        return None
    t = text.replace("%20", " ")
    pats = [
        (r"(20\d\d)[-_.](\d{1,2})[-_.](\d{1,2})", "ymd"),
        (r"(\d{1,2})[-_./](\d{1,2})[-_./](20\d\d)", "mdy"),
        (r"(\d{1,2})[-_./](\d{1,2})[-_./](\d\d)(?!\d)", "mdy2"),
        (r"(?<!\d)(\d{2})(\d{2})(20\d\d)(?!\d)", "mdy"),          # 02192019
        (r"(?<!\d)(20\d\d)(\d{2})(\d{2})(?!\d)", "ymd"),          # 20190219
        (r"([A-Za-z]{3,9})\.? (\d{1,2}),? (20\d\d)", "Mdy"),
        (r"(?<!\d)(\d{1,2}) ([A-Za-z]{3,9})\.? (20\d\d)", "dMy"),          # 16 Dec 2026
    ]
    for pat, kind in pats:
        for m in re.finditer(pat, t):
            try:
                a, b, c = m.groups()
                if kind == "ymd":
                    return date(int(a), int(b), int(c))
                if kind == "mdy":
                    return date(int(c), int(a), int(b))
                if kind == "mdy2":
                    return date(2000 + int(c), int(a), int(b))
                if kind == "Mdy":
                    mo = _MONTHS.get(a[:3].lower())
                    if mo:
                        return date(int(c), mo, int(b))
                if kind == "dMy":
                    mo = _MONTHS.get(b[:3].lower())
                    if mo:
                        return date(int(c), mo, int(a))
            except ValueError:
                continue
    return None


def guess_doc_type(text: str, default="other") -> str:
    t = (text or "").lower()
    if re.search(r"capital improvement|\bcip\b|capital plan", t):
        return "cip"
    if re.search(r"budget", t):
        return "budget"
    if re.search(r"master plan|facilities plan|long[- ]range", t):
        return "master_plan"
    if re.search(r"facility condition|facilities report|assessment", t):
        return "facilities_report"
    if re.search(r"energy", t) and re.search(r"report|audit|plan|study", t):
        return "energy_report"
    if re.search(r"minutes|proceedings|summary of action", t):
        return "minutes"
    if re.search(r"agenda|packet", t):
        return "agenda"
    if re.search(r"staff report|form 11|report", t):
        return "staff_report"
    return default


def fiscal_year_for(d: Optional[date]) -> Optional[str]:
    """California public agencies mostly run July-June fiscal years."""
    if not d:
        return None
    start = d.year if d.month >= 7 else d.year - 1
    return f"FY{start}-{str(start + 1)[-2:]}"


def as_date(v) -> Optional[date]:
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v[:10]).date()
        except ValueError:
            return parse_date(v)
    return None
