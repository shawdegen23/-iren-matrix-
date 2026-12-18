"""Offline tests: no network, no API key needed."""
import json
from datetime import date

import pymupdf
import pytest

from iren import review, score
from iren.adapters.base import DocRef, fiscal_year_for, guess_doc_type, parse_date
from iren.adapters.legistar import Legistar
from iren.adapters.rivcocob import RivCoCOB
from iren.db import DryDB
from iren.extract import extract
from iren.fetch import fetch_one
from iren.screen import pages_for_review, screen_page


# ---------- helpers ----------
class FakeResp:
    def __init__(self, status=200, content=b"", js=None, ctype="text/html"):
        self.status_code, self.content, self._js = status, content, js
        self.headers = {"content-type": ctype}

    def json(self):
        return self._js

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeHttp:
    def __init__(self, routes):
        self.routes = routes

    def get(self, url, params=None, **kw):
        for key, resp in self.routes.items():
            if key in url:
                return resp(url, params) if callable(resp) else resp
        return FakeResp(404)


def make_pdf(pages):
    doc = pymupdf.open()
    for t in pages:
        p = doc.new_page()
        p.insert_textbox(pymupdf.Rect(50, 50, 550, 800), t, fontsize=10)
    return doc.tobytes()


# ---------- small pieces ----------
def test_parse_date_formats():
    assert parse_date("02192019_Complete.pdf") == date(2019, 2, 19)
    assert parse_date("Minutes 4-15-21  Regular.pdf") == date(2021, 4, 15)
    assert parse_date("p2026_03_24.htm") == date(2026, 3, 24)
    assert parse_date("Regular Meeting March 5, 2024") == date(2024, 3, 5)
    assert parse_date("no date here") is None


def test_fiscal_year_and_doc_type():
    assert fiscal_year_for(date(2026, 3, 24)) == "FY2025-26"
    assert fiscal_year_for(date(2026, 7, 1)) == "FY2026-27"
    assert guess_doc_type("FY24-26 Capital Improvement Program") == "cip"
    assert guess_doc_type("Regular Meeting Minutes") == "minutes"


def test_screen_finds_measures_and_pain():
    hits = screen_page("Replace failed chiller at the Hall of Justice; emergency repair approved.")
    assert "hvac" in hits and "pain" in hits
    assert screen_page("Approve the street resurfacing contract for Main Street.") == []
    assert "sports_lighting" in screen_page("Musco LED retrofit for the softball field lights")


def test_pages_for_review_adds_next_page():
    pages = [{"page_number": n, "keyword_hits": ["hvac"] if n == 3 else None} for n in range(1, 6)]
    assert pages_for_review(pages) == [3, 4]


def test_quote_check_is_strict_but_tolerant_of_formatting():
    page = "The existing chiller, installed in 1994, has reached the end of its use-\nful life and must be replaced."
    assert review.quote_on_page("installed in 1994, has reached the end of its useful life", page)
    assert review.quote_on_page("The existing chiller,  installed in 1994", page)
    assert not review.quote_on_page("The chiller was installed in 1995", page)       # changed fact
    assert not review.quote_on_page("chiller", page)                                 # too short to count


# ---------- adapters ----------
def test_legistar_keeps_agenda_minutes_and_relevant_attachments():
    events = [{"EventId": 7, "EventBodyName": "City Council", "EventDate": "2025-03-11T00:00:00",
               "EventAgendaFile": "https://x/agenda.pdf", "EventMinutesFile": "https://x/minutes.pdf"},
              {"EventId": 8, "EventBodyName": "Planning Commission", "EventDate": "2025-03-12T00:00:00",
               "EventAgendaFile": "https://x/pc.pdf", "EventMinutesFile": None}]
    items = [{"EventItemTitle": "Award contract for HVAC replacement at Civic Center", "EventItemAgendaNumber": "5",
              "EventItemMatterAttachments": [{"MatterAttachmentName": "Staff Report",
                                              "MatterAttachmentHyperlink": "https://x/sr.pdf"}]},
             {"EventItemTitle": "Proclamation for Arbor Day", "EventItemMatterAttachments": [
                 {"MatterAttachmentName": "Proclamation", "MatterAttachmentHyperlink": "https://x/p.pdf"}]}]
    http = FakeHttp({"/events/7/eventitems": FakeResp(js=items), "/events": FakeResp(js=events)})
    refs = list(Legistar(http, {"client": "fontana", "bodies": ["City Council"]},
                         date(2025, 1, 1), date(2025, 12, 31)).discover())
    urls = [r.url for r in refs]
    assert urls == ["https://x/agenda.pdf", "https://x/minutes.pdf", "https://x/sr.pdf"]
    assert refs[0].fiscal_year == "FY2024-25"


def test_rivcocob_reads_meeting_page_and_gates_items():
    html = b"""<html><body><table>
      <tr><td>3.35</td><td>SHERIFF: Ratify and Approve Ongoing Capital Improvement Projects for FY25/26
          <a href="p2026_03_24_files/03.35001.pdf">Attachment</a></td></tr>
      <tr><td>2.1</td><td>Proclamation honoring a local resident <a href="p2026_03_24_files/02.01001.pdf">A</a></td></tr>
    </table></body></html>"""
    http = FakeHttp({"p2026_03_24.htm": FakeResp(content=html)})
    refs = list(RivCoCOB(http, {}, date(2026, 3, 23), date(2026, 3, 25)).discover())
    assert [r.doc_type for r in refs] == ["minutes", "cip"]
    assert refs[1].url == "https://media.rivcocob.org/proceeds/2026/p2026_03_24_files/03.35001.pdf"


# ---------- fetch + extract + screen ----------
def test_fetch_one_stores_copy_pages_and_hits():
    pdf = make_pdf(["Consent calendar. Approve minutes.",
                    "Facilities: replace the 1990 rooftop units at Fire Station 12. Emergency repair last summer."])
    pages, kind = extract(pdf, "application/pdf")
    assert kind == "pdf" and "rooftop units" in pages[1]
    db = DryDB([])
    http = FakeHttp({"doc.pdf": FakeResp(content=pdf, ctype="application/pdf")})
    stats = {"docs_new": 0, "pages_screened": 0}
    ref = DocRef("https://agency.gov/doc.pdf", "Board agenda", "agenda", date(2025, 5, 6), "FY2024-25")
    seen = set()
    assert fetch_one(db, http, 1, ref, seen, stats)
    tables = [t for t, _ in db.written]
    assert tables[0] == "storage" and "documents" in tables and "document_pages" in tables
    page_rows = [r for t, r in db.written if t == "document_pages"]
    assert page_rows[0]["keyword_hits"] is None and "hvac" in page_rows[1]["keyword_hits"]
    # same file under a different link is skipped
    assert fetch_one(db, http, 1, DocRef("https://agency.gov/doc.pdf?copy", "dup"), seen, stats) is None


# ---------- AI review (fake model) ----------
class FakeReviewer(review.Reviewer):
    def __init__(self, answers):
        self.answers, self.cost, self.calls, self.verify_errors, self.auto_only = list(answers), 0.0, [], [], set()

    def call(self, model, system, user, max_tokens=4000):
        self.calls.append(model)
        return self.answers.pop(0)


def test_review_drops_made_up_quotes_and_runs_second_pass():
    pages = {2: "Facilities: replace the 1990 rooftop units at Fire Station 12. Budget $450,000 in FY2026-27."}
    good = {"page_number": 2, "quote": "replace the 1990 rooftop units at Fire Station 12", "site_text": "Fire Station 12",
            "signal_type": "budgeted", "measure": "hvac", "fuel": "both", "program_fit": "nmec", "confidence": 0.8}
    fake = dict(good, quote="replace all HVAC at every fire station")          # not on the page
    rv = FakeReviewer([[good, fake], [dict(good, amount_usd=450000, fiscal_year="FY2026-27")]])
    out = review.review_document(rv, {"name": "Test", "agency_type": "city", "county": "Riverside"},
                                 {"title": "Agenda", "doc_type": "agenda"}, pages)
    assert len(out) == 1 and out[0]["amount_usd"] == 450000
    assert len(rv.calls) == 2


# ---------- scoring ----------
def test_score_respects_utility_fit():
    b_sce = {"electric_utility": "SCE", "gas_utility": "SoCalGas", "electric_eligible": True, "gas_eligible": True}
    b_muni = {"electric_utility": "RPU", "gas_utility": "SoCalGas", "electric_eligible": False, "gas_eligible": True}
    lighting = [{"signal_type": "budgeted", "measure": "lighting", "confidence": 0.9, "review_status": "pending", "project_scope": "replacement"},
                {"signal_type": "pain", "measure": "lighting", "confidence": 0.8, "review_status": "confirmed", "project_scope": "replacement"}]
    assert score.score_building(b_sce, lighting)["score"] > 40
    assert score.score_building(b_muni, lighting)["score"] == 0          # lighting saves electric only; RPU not eligible
    boiler = [{"signal_type": "budgeted", "measure": "water_heating", "confidence": 0.9, "review_status": "pending"}]
    assert score.score_building(b_muni, boiler)["score"] > 0            # gas measure still counts on SoCalGas
    done = lighting + [{"signal_type": "completed_upgrade", "measure": "lighting", "confidence": 1, "review_status": "confirmed"}]
    assert score.score_building(b_sce, done)["score"] < score.score_building(b_sce, lighting)["score"]


def test_review_keeps_first_pass_when_verify_fails():
    pages = {2: "Facilities: replace the 1990 rooftop units at Fire Station 12. Budget $450,000 in FY2026-27."}
    good = {"page_number": 2, "quote": "replace the 1990 rooftop units at Fire Station 12", "site_text": "Fire Station 12",
            "signal_type": "budgeted", "measure": "hvac", "fuel": "both", "program_fit": "nmec", "confidence": 0.8}

    class Flaky(FakeReviewer):
        def call(self, model, system, user, max_tokens=4000):
            if len(self.calls) == 1:
                self.calls.append(model)
                raise RuntimeError("400: bad request")
            return super().call(model, system, user, max_tokens)

    rv = Flaky([[good]])
    out = review.review_document(rv, {"name": "Test", "agency_type": "city", "county": "Riverside"},
                                 {"title": "Agenda", "doc_type": "agenda"}, pages)
    assert len(out) == 1 and rv.verify_errors


def test_generic_site_names():
    from iren.link import GENERIC
    assert GENERIC.search("County facilities") and GENERIC.search("Various sites") and GENERIC.search("City")
    assert not GENERIC.search("County Farm Central Plant")
    assert not GENERIC.search("City Hall")


def test_parse_day_month_year():
    assert parse_date("City Council - 16 Dec 2026 - Agenda") == date(2026, 12, 16)


def test_large_file_keeps_text_without_copy(monkeypatch):
    from iren import config
    monkeypatch.setattr(config, "STORAGE_MAX_MB", 0.0001)
    pdf = make_pdf(["Replace the failed chiller and rooftop units at the Simpson Center, budget FY2026-27."])
    db = DryDB([])
    http = FakeHttp({"big.pdf": FakeResp(content=pdf, ctype="application/pdf")})
    stats = {"docs_new": 0, "pages_screened": 0}
    assert fetch_one(db, http, 1, DocRef("https://agency.gov/big.pdf", "Packet", "agenda"), set(), stats)
    doc = next(r for t, r in db.written if t == "documents")
    assert doc["storage_path"] is None and "Too large" in doc["note"]
    assert not any(t == "storage" for t, _ in db.written)
    assert any(t == "document_pages" for t, _ in db.written)


def test_only_replacements_count():
    b = {"electric_utility": "SCE", "gas_utility": "SoCalGas", "electric_eligible": True, "gas_eligible": True}
    new = [{"signal_type": "budgeted", "measure": "hvac", "confidence": 0.9, "review_status": "pending", "project_scope": "new_construction"}]
    assert score.score_building(b, new) is None
    rep = [{"signal_type": "budgeted", "measure": "hvac", "confidence": 0.9, "review_status": "pending", "project_scope": "replacement"}]
    unk = [{"signal_type": "budgeted", "measure": "hvac", "confidence": 0.9, "review_status": "pending", "project_scope": "unknown"}]
    assert score.score_building(b, rep)["score"] > score.score_building(b, unk)["score"] > 0


def test_review_keeps_project_scope():
    pages = {1: "Replace the 1990 rooftop units at Fire Station 12 with high-efficiency units. Budget $450,000."}
    sig = {"page_number": 1, "quote": "Replace the 1990 rooftop units at Fire Station 12", "site_text": "Fire Station 12",
           "signal_type": "budgeted", "measure": "hvac", "fuel": "both", "program_fit": "nmec",
           "project_scope": "replacement", "confidence": 0.8}
    rv = FakeReviewer([[sig], [sig]])
    out = review.review_document(rv, {"name": "T", "agency_type": "city", "county": "Riverside"}, {"title": "A", "doc_type": "agenda"}, pages)
    assert out[0]["project_scope"] == "replacement"
