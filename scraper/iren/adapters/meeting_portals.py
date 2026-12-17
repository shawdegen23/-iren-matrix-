"""Readers for hosted meeting portals with public, documented-for-the-public JSON feeds.

PrimeGov:   https://<slug>.primegov.com/api/v2/PublicPortal/ListArchivedMeetings?year=YYYY
            PDFs at /Public/CompiledDocument/<documentId>
CivicClerk: https://<slug>.api.civicclerk.com/v1/Events (OData); each event lists publishedFiles
            PDFs at /v1/Meetings/GetMeetingFileStream(fileId=<id>,plainText=false)
eScribe:    POST https://pub-<slug>.escribemeetings.com/MeetingsCalendarView.aspx/GetCalendarMeetings
            PDFs at /FileStream.ashx?DocumentId=<id>

The packet (agenda plus every staff report) is the richest document; minutes record what was decided.
"""
import re
from datetime import date

from .base import Adapter, DocRef, as_date, fiscal_year_for

# Which bodies to read. Planning commissions and similar rarely approve facility spending.
DEFAULT_BODIES = r"city council|town council|board of directors|board of trustees|board of supervisors|successor agency"
SKIP_TITLES = re.compile(r"cancel", re.I)


def body_ok(name, pattern):
    return bool(re.search(pattern or DEFAULT_BODIES, name or "", re.I))


class PrimeGov(Adapter):
    name = "primegov"

    def discover(self):
        base = f"https://{self.p['slug']}.primegov.com"
        for year in range(self.since.year, self.until.year + 1):
            r = self.http.get(f"{base}/api/v2/PublicPortal/ListArchivedMeetings", params={"year": year})
            if r.status_code != 200:
                continue
            for m in r.json():
                title = m.get("title") or ""
                d = as_date(m.get("dateTime"))
                if not self.in_range(d) or SKIP_TITLES.search(title) or not body_ok(title, self.p.get("bodies")):
                    continue
                pdfs = [x for x in m.get("documentList", []) if x.get("compileOutputType") == 1]
                packet = [x for x in pdfs if re.search(r"packet", x.get("templateName", ""), re.I)]
                agenda = [x for x in pdfs if re.search(r"agenda", x.get("templateName", ""), re.I)]
                minutes = [x for x in pdfs if re.search(r"minutes", x.get("templateName", ""), re.I)]
                chosen = [(x, "agenda") for x in (packet or agenda)[:1]] + [(x, "minutes") for x in minutes[:1]]
                for x, kind in chosen:
                    yield DocRef(f"{base}/Public/CompiledDocument/{x['id']}",
                                 f"{title} {d} {x.get('templateName', '').strip().lower()}", kind, d, fiscal_year_for(d))


class CivicClerk(Adapter):
    name = "civicclerk"

    def discover(self):
        slug = self.p["slug"]
        api = f"https://{slug}.api.civicclerk.com/v1"
        flt = (f"startDateTime ge {self.since.isoformat()}T00:00:00Z and "
               f"startDateTime le {self.until.isoformat()}T23:59:59Z")
        url, params = f"{api}/Events", {"$filter": flt, "$orderby": "startDateTime", "$top": 100}
        while url:
            r = self.http.get(url, params=params)
            if r.status_code != 200:
                return
            data = r.json()
            for e in data.get("value", []):
                name = f"{e.get('categoryName') or ''} {e.get('eventName') or ''}"
                d = as_date(e.get("startDateTime"))
                if not self.in_range(d) or not body_ok(name, self.p.get("bodies")):
                    continue
                files = e.get("publishedFiles") or []
                packet = [f for f in files if re.search(r"packet", f.get("type", ""), re.I)]
                agenda = [f for f in files if f.get("type") == "Agenda"]
                minutes = [f for f in files if re.search(r"minutes", f.get("type", ""), re.I)]
                for f, kind in [(x, "agenda") for x in (packet or agenda)[:1]] + [(x, "minutes") for x in minutes[:1]]:
                    yield DocRef(f"{api}/Meetings/GetMeetingFileStream(fileId={f['fileId']},plainText=false)",
                                 f"{e.get('eventName')} {d} {f.get('type', '').lower()}", kind, d, fiscal_year_for(d))
            url, params = data.get("@odata.nextLink"), None


class EScribe(Adapter):
    name = "escribe"

    def discover(self):
        base = f"https://pub-{self.p['slug']}.escribemeetings.com"
        y = self.since.year
        while y <= self.until.year:          # one request per year keeps responses small
            start, end = max(self.since, date(y, 1, 1)), min(self.until, date(y, 12, 31))
            r = self.http.c.post(f"{base}/MeetingsCalendarView.aspx/GetCalendarMeetings",
                                 json={"calendarStartDate": start.isoformat(), "calendarEndDate": end.isoformat()})
            y += 1
            if r.status_code != 200:
                continue
            for m in r.json().get("d", []):
                name = m.get("MeetingName") or m.get("MeetingType") or ""
                d = as_date((m.get("StartDate") or "").replace("/", "-"))
                if not self.in_range(d) or not body_ok(name, self.p.get("bodies")) or SKIP_TITLES.search(m.get("Description") or ""):
                    continue
                docs = [x for x in m.get("MeetingDocumentLink") or [] if (x.get("Format") or "").lower() == ".pdf"]
                packet = [x for x in docs if re.search(r"package|packet", (x.get("Title") or "") + (x.get("Type") or ""), re.I)]
                agenda = [x for x in docs if re.search(r"agenda", (x.get("Type") or "") + (x.get("Title") or ""), re.I)
                          and not re.search(r"cover", x.get("Title") or "", re.I)]
                minutes = [x for x in docs if re.search(r"minutes", (x.get("Type") or "") + (x.get("Title") or ""), re.I)]
                for x, kind in [(x, "agenda") for x in (packet or agenda)[:1]] + [(x, "minutes") for x in minutes[:1]]:
                    yield DocRef(base + x["Url"], f"{name} {d} {x.get('Title', '').lower()}", kind, d, fiscal_year_for(d))
