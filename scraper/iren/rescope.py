"""Label project_scope (replacement vs new construction, etc.) on flags that don't have one yet.

Each flag is sent to the cheap model with its quote and the text of its page. About 2,000 tokens a flag.
Run:  python -m iren.run --stages rescope   (all agencies)  or with --agencies to limit it.
"""
import json
import logging

from . import config

log = logging.getLogger("iren.rescope")

TOOL = {
    "name": "set_scope",
    "description": "Classify each flag's project scope.",
    "input_schema": {"type": "object", "required": ["flags"], "properties": {"flags": {"type": "array", "items": {
        "type": "object", "required": ["id", "project_scope"],
        "properties": {"id": {"type": "integer"},
                       "project_scope": {"type": "string", "enum": ["replacement", "new_construction", "repair", "study", "unknown"]}}}}}},
}
GUIDE = """Classify each flagged item from a public agency document by project scope, for an energy
efficiency program that ONLY pays for replacing or retrofitting existing equipment.
- replacement: replaces or retrofits EXISTING equipment, lighting or building envelope (old HVAC units,
  chiller, boiler, fluorescent to LED, re-roof, existing field lights replaced)
- new_construction: a new building, addition, expansion, or equipment installed where none existed
- repair: fixes existing equipment without replacing it
- study: an audit, assessment, master plan or design-only item
- unknown: the text doesn't say
Use the page text for context. Answer with set_scope for every id."""


def rescope(db, rv, agency_id, stats, batch=8):
    sigs = db.select("signals", {"select": "id,document_id,page_number,quote,site_text,measure",
                                 "agency_id": f"eq.{agency_id}", "project_scope": "eq.unknown", "limit": 5000})
    for i in range(0, len(sigs), batch):
        chunk = sigs[i:i + batch]
        parts = []
        for s in chunk:
            page = db.select("document_pages", {"select": "body", "document_id": f"eq.{s['document_id']}",
                                                "page_number": f"eq.{s['page_number']}", "limit": 1})
            body = (page[0]["body"] if page else "")[:6000]
            parts.append(f"<flag id=\"{s['id']}\" site=\"{s.get('site_text') or ''}\" measure=\"{s.get('measure')}\">\n"
                         f"Quote: {s['quote']}\nPage text:\n{body}\n</flag>")
        body = {"model": config.TRIAGE_MODEL, "max_tokens": 1500, "system": GUIDE,
                "tools": [TOOL], "tool_choice": {"type": "tool", "name": "set_scope"},
                "messages": [{"role": "user", "content": "\n\n".join(parts)}]}
        try:
            out = rv.raw(body)
        except Exception as e:
            stats["errors"].append({"stage": "rescope", "error": str(e)[:300]})
            continue
        ids = {s["id"] for s in chunk}
        for f in out.get("flags", []):
            if f.get("id") in ids and f.get("project_scope") in ("replacement", "new_construction", "repair", "study", "unknown"):
                db.update("signals", {"id": f["id"]}, {"project_scope": f["project_scope"]})
                stats["rescoped"] = stats.get("rescoped", 0) + 1
    stats["est_cost_usd"] = round(rv.cost, 4)
