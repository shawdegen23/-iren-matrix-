"""Legistar (Granicus) public Web API: https://webapi.legistar.com/v1/{client}/...

Used by: San Bernardino County, Fontana (and many cities). For each meeting we keep the agenda and
minutes PDFs, plus item attachments (staff reports, contracts) whose title passes the keyword gate.
Some clients require a token: set LEGISTAR_TOKEN_<CLIENT> (e.g. LEGISTAR_TOKEN_SANBERNARDINO).
"""
import os

from .base import Adapter, DocRef, as_date, fiscal_year_for, guess_doc_type
from .. import config

API = "https://webapi.legistar.com/v1"


class Legistar(Adapter):
    name = "legistar"

    def _get(self, path, params=None):
        client = self.p["client"]
        params = dict(params or {})
        token = os.environ.get(f"LEGISTAR_TOKEN_{client.upper()}")
        if token:
            params["token"] = token
        r = self.http.get(f"{API}/{client}/{path}", params=params)
        r.raise_for_status()
        return r.json()

    def events(self):
        flt = (f"EventDate ge datetime'{self.since.isoformat()}' and "
               f"EventDate le datetime'{self.until.isoformat()}'")
        skip = 0
        while True:
            page = self._get("events", {"$filter": flt, "$orderby": "EventDate", "$top": 1000, "$skip": skip})
            yield from page
            if len(page) < 1000:
                break
            skip += 1000

    def discover(self):
        bodies = [b.lower() for b in self.p.get("bodies", [])]
        for ev in self.events():
            body = (ev.get("EventBodyName") or "").strip()
            if bodies and not any(b in body.lower() for b in bodies):
                continue
            d = as_date(ev.get("EventDate"))
            fy = fiscal_year_for(d)
            label = f"{body} {d.isoformat() if d else ''}".strip()
            if ev.get("EventAgendaFile"):
                yield DocRef(ev["EventAgendaFile"], f"{label} agenda", "agenda", d, fy, {"event_id": ev["EventId"]})
            if ev.get("EventMinutesFile"):
                yield DocRef(ev["EventMinutesFile"], f"{label} minutes", "minutes", d, fy, {"event_id": ev["EventId"]})
            if not self.p.get("attachments", True):
                continue
            try:
                items = self._get(f"events/{ev['EventId']}/eventitems", {"Attachments": 1})
            except Exception:
                continue
            for it in items:
                title = it.get("EventItemTitle") or ""
                for att in it.get("EventItemMatterAttachments") or []:
                    name = att.get("MatterAttachmentName") or ""
                    url = att.get("MatterAttachmentHyperlink")
                    if not url or not config.TITLE_GATE.search(f"{title} {name}"):
                        continue
                    yield DocRef(url, f"{name} — {title[:200]}", guess_doc_type(f"{name} {title}", "staff_report"),
                                 d, fy, {"event_id": ev["EventId"], "item": it.get("EventItemAgendaNumber")})
