"""AI review of keyword-hit pages.

Stage 1 (cheap model) reads the hit pages and proposes signals. Stage 2 (stronger model) re-reads
the cited pages and keeps, corrects or drops each one. After both stages, every quote must appear
word-for-word on the cited page, or the signal is thrown away: no quote, no flag.
"""
import json
import logging
import re

import httpx

from . import config
from .screen import pages_for_review

log = logging.getLogger("iren.review")

SIGNAL_SCHEMA = {
    "type": "object",
    "properties": {
        "page_number": {"type": "integer"},
        "quote": {"type": "string", "description": "Exact words copied from the page, 1-3 sentences, max 400 characters."},
        "site_text": {"type": ["string", "null"], "description": "Facility/site name as written, e.g. 'Hall of Justice'. Null if none."},
        "signal_type": {"type": "string", "enum": ["budgeted", "pain", "timing", "old_equipment",
                                                   "completed_upgrade", "deferred", "champion", "other"]},
        "measure": {"type": "string", "enum": ["hvac", "lighting", "sports_lighting", "controls", "pool",
                                               "water_heating", "envelope", "kitchen", "solar_storage", "other"]},
        "fuel": {"type": "string", "enum": ["electric", "gas", "both", "unknown"]},
        "program_fit": {"type": "string", "enum": ["nmec", "sports_lighting", "none", "unknown"]},
        "fiscal_year": {"type": ["string", "null"], "description": "e.g. FY2026-27"},
        "amount_usd": {"type": ["number", "null"]},
        "timing_note": {"type": ["string", "null"], "description": "When work is planned: design, bid, construction dates."},
        "project_scope": {"type": "string", "enum": ["replacement", "new_construction", "repair", "study", "unknown"],
                          "description": "replacement = replaces or retrofits EXISTING equipment/lighting in an existing "
                                         "building or field; new_construction = new building, addition, expansion, or new "
                                         "equipment where none existed; repair = fixes existing equipment without replacing "
                                         "it; study = audit, assessment or plan; unknown = the text doesn't say."},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": ["page_number", "quote", "signal_type", "measure", "fuel", "program_fit", "project_scope", "confidence"],
}

TOOL = {
    "name": "report_signals",
    "description": "Report every energy-project signal found on these pages. Return an empty list if none.",
    "input_schema": {"type": "object", "properties": {"signals": {"type": "array", "items": SIGNAL_SCHEMA}},
                     "required": ["signals"]},
}

GUIDE = """You find early signs of energy-efficiency projects in public agency documents for I-REN,
a Southern California public energy network. Two programs matter:
- NMEC: efficiency upgrades inside enclosed buildings (four walls): HVAC, chillers, boilers, lighting,
  controls/EMS, pool heating, water heating, kitchens, envelope. Outdoor lighting does NOT qualify.
- Sports field lighting (SFL): outdoor sports field light replacements, usually one-for-one LED swaps.

ONLY REPLACEMENTS COUNT. Both programs pay for replacing or retrofitting existing, less efficient
equipment: e.g. replacing old HVAC units or a chiller, swapping fluorescent or metal-halide fixtures for
LED, re-roofing or re-glazing an existing building, replacing existing field lights. They do NOT pay for
new buildings, additions, expansions, or equipment installed where none existed (a new gym's HVAC, a new
park's lights, a new fire station). Set project_scope accordingly, and set program_fit to "none" for
new_construction. Report new construction only when it is clearly an energy item, so the team knows
it was seen and ruled out.

Signal types:
- budgeted: money set aside or approved (CIP line, budget item, contract award, purchase order)
- pain: equipment failures, emergency repairs, complaints about heat/cold or broken lights
- timing: a planned window (design next year, bid in spring, construction summer 2027)
- old_equipment: equipment described as old, original, obsolete or past useful life
- completed_upgrade: an upgrade already finished (this LOWERS the chance of a project; still report it)
- deferred: a project postponed, cut or unfunded
- champion: a named staff member or official pushing energy/efficiency work
Ignore: roads, pipelines, sewer, wells, vehicles, IT, landscaping, and solar-only items (report solar
as measure solar_storage, program_fit none, only if paired with a building project).

Rules: quote must be copied exactly from the page text (no paraphrase, no ellipses). One signal per
distinct site and topic. If unsure whether it is an energy project, use a low confidence rather
than skipping it."""


class Reviewer:
    def __init__(self, api_key=None):
        self.key = api_key or config.ANTHROPIC_API_KEY
        if not self.key:
            raise RuntimeError("Set ANTHROPIC_API_KEY")
        self.c = httpx.Client(timeout=180)
        self.cost = 0.0
        self.verify_errors = []
        self.auto_only = set()

    def call(self, model: str, system: str, user: str, max_tokens=4000) -> list:
        # Some models only accept tool_choice "auto"; remember which and ask in the prompt instead.
        forced = model not in self.auto_only
        body = {"model": model, "max_tokens": max_tokens,
                "system": system + "\n\nAlways answer by calling the report_signals tool, with an empty list if nothing qualifies.",
                "tools": [TOOL], "tool_choice": {"type": "tool", "name": "report_signals"} if forced else {"type": "auto"},
                "messages": [{"role": "user", "content": user}]}
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        r = self.c.post("https://api.anthropic.com/v1/messages", headers=headers, json=body)
        if forced and r.status_code == 400 and "tool_choice" in r.text:
            self.auto_only.add(model)
            body["tool_choice"] = {"type": "auto"}
            r = self.c.post("https://api.anthropic.com/v1/messages", headers=headers, json=body)
        if r.status_code >= 400:
            # Keep the API's own explanation; a bare "400 Bad Request" says nothing.
            raise RuntimeError(f"{model} returned {r.status_code}: {r.text[:600]}")
        body = r.json()
        u = body.get("usage", {})
        pin, pout = config.PRICES.get(model, (3, 15))
        self.cost += (u.get("input_tokens", 0) * pin + u.get("output_tokens", 0) * pout) / 1e6
        for block in body.get("content", []):
            if block.get("type") == "tool_use":
                return block["input"].get("signals", [])
        return []


    def raw(self, body: dict) -> dict:
        """Send a prepared request; return the first tool call's input."""
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        r = self.c.post("https://api.anthropic.com/v1/messages", headers=headers, json=body)
        if r.status_code == 400 and "tool_choice" in r.text:
            body = {**body, "tool_choice": {"type": "auto"}}
            r = self.c.post("https://api.anthropic.com/v1/messages", headers=headers, json=body)
        if r.status_code >= 400:
            raise RuntimeError(f"{body['model']} returned {r.status_code}: {r.text[:600]}")
        data = r.json()
        u = data.get("usage", {})
        pin, pout = config.PRICES.get(body["model"], (3, 15))
        self.cost += (u.get("input_tokens", 0) * pin + u.get("output_tokens", 0) * pout) / 1e6
        return next((b["input"] for b in data.get("content", []) if b.get("type") == "tool_use"), {})


# ---------- quote check ----------
def _norm(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u00ad", "")
    s = re.sub(r"-\s*\n\s*", "", s)          # words hyphenated across lines
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


def quote_on_page(quote: str, page_text: str) -> bool:
    q = _norm(quote).strip(" .\"'")
    return len(q) >= 15 and q in _norm(page_text)


# ---------- prompts ----------
def _pages_block(pages: dict) -> str:
    return "\n\n".join(f"<page number=\"{n}\">\n{t}\n</page>" for n, t in sorted(pages.items()))


def chunk_pages(pages: dict, max_chars=40000) -> list[dict]:
    chunks, cur, size = [], {}, 0
    for n, t in sorted(pages.items()):
        if size + len(t) > max_chars and cur:
            chunks.append(cur)
            cur, size = {}, 0
        cur[n] = t[:max_chars]
        size += len(t)
    if cur:
        chunks.append(cur)
    return chunks


def review_document(rv: Reviewer, agency: dict, doc: dict, pages: dict, two_stage=True) -> list[dict]:
    """pages: {page_number: text} for the pages chosen by the keyword screen."""
    header = (f"Agency: {agency['name']} ({agency['agency_type']}, {agency.get('county')} County)\n"
              f"Electric utility: {', '.join(agency.get('electric_utilities') or []) or 'unknown'}; "
              f"gas: {', '.join(agency.get('gas_utilities') or []) or 'unknown'}\n"
              f"Document: {doc['title']} ({doc['doc_type']}, {doc.get('meeting_date') or 'undated'})\n")
    candidates = []
    for chunk in chunk_pages(pages):
        candidates += rv.call(config.TRIAGE_MODEL, GUIDE, header + "\n" + _pages_block(chunk))
    candidates = [c for c in candidates if c.get("page_number") in pages
                  and quote_on_page(c.get("quote", ""), pages[c["page_number"]])]
    model = config.TRIAGE_MODEL
    if two_stage and candidates:
        cited = {c["page_number"]: pages[c["page_number"]] for c in candidates}
        for n in list(cited):
            if n + 1 in pages:
                cited[n + 1] = pages[n + 1]
        prompt = (header + "\nA first reader proposed these signals:\n" + json.dumps(candidates, indent=1)
                  + "\n\nRe-read the pages below. Return the corrected final list: drop anything that is not a "
                    "real building/field energy project signal, fix wrong fields, merge duplicates, and add any "
                    "clear signal that was missed. Keep quotes exact.\n\n" + _pages_block(cited))
        try:
            checked = rv.call(config.VERIFY_MODEL, GUIDE, prompt)
            candidates = [c for c in checked if c.get("page_number") in pages
                          and quote_on_page(c.get("quote", ""), pages[c["page_number"]])]
            model = f"{config.TRIAGE_MODEL} > {config.VERIFY_MODEL}"
        except Exception as e:
            # Second opinion failed: keep the first reader's flags (quotes already verified) rather than lose them.
            log.warning("verify pass failed, keeping first-pass flags: %s", e)
            rv.verify_errors.append(str(e)[:600])
    for c in candidates:
        c["model"] = model
    return candidates


def review_pending(db, rv: Reviewer, agency: dict, stats: dict, limit=None, two_stage=True):
    docs = db.select("documents", {"select": "*", "agency_id": f"eq.{agency['id']}",
                                   "processing_status": "eq.keyword_screened", "keyword_hits": "gt.0",
                                   "order": "meeting_date.desc.nullslast", "limit": limit or 100000})
    for doc in docs:
        rows = db.select("document_pages", {"select": "page_number,body,keyword_hits",
                                            "document_id": f"eq.{doc['id']}", "order": "page_number",
                                            "limit": 5000})
        wanted = set(pages_for_review(rows))
        pages = {r["page_number"]: r["body"] for r in rows if r["page_number"] in wanted}
        stats["pages_to_ai"] += len(pages)
        try:
            found = review_document(rv, agency, doc, pages, two_stage)
        except Exception as e:
            log.warning("review failed for doc %s: %s", doc["id"], e)
            stats["errors"].append({"doc": doc["id"], "stage": "review", "error": str(e)[:300]})
            continue
        sig_rows = [{
            "document_id": doc["id"], "agency_id": agency["id"], "page_number": s["page_number"],
            "quote": s["quote"][:1000], "site_text": s.get("site_text"), "signal_type": s["signal_type"],
            "measure": s.get("measure"), "fuel": s.get("fuel"), "program_fit": s.get("program_fit"),
            "fiscal_year": s.get("fiscal_year") or doc.get("fiscal_year"), "amount_usd": s.get("amount_usd"),
            "timing_note": s.get("timing_note"), "model": s["model"],
            "project_scope": s.get("project_scope") or "unknown",
            "confidence": max(0, min(1, float(s.get("confidence", 0.5)))), "quote_verified": True,
        } for s in found if float(s.get("confidence", 0.5)) >= config.MIN_CONFIDENCE]
        db.insert("signals", sig_rows, returning=False)
        db.update("documents", {"id": doc["id"]}, {"processing_status": "ai_reviewed"})
        stats["signals_new"] += len(sig_rows)
    stats["est_cost_usd"] = round(rv.cost, 4)
    if rv.verify_errors:
        stats["errors"].append({"stage": "verify", "count": len(rv.verify_errors), "first": rv.verify_errors[0]})
