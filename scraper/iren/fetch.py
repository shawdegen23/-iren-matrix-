"""Download each discovered document once, fingerprint it, keep a copy, extract and screen its pages."""
import hashlib
import logging

from . import config
from .extract import extract
from .screen import screen_page

log = logging.getLogger("iren.fetch")


def known_urls(db, agency_id: int) -> set:
    rows = db.select("documents", {"select": "source_url", "agency_id": f"eq.{agency_id}", "limit": 100000})
    return {r["source_url"] for r in rows}


def known_hashes(db, agency_id: int) -> set:
    rows = db.select("documents", {"select": "sha256", "agency_id": f"eq.{agency_id}", "limit": 100000})
    return {r["sha256"] for r in rows if r.get("sha256")}


def fetch_one(db, http, agency_id: int, ref, seen_hashes: set, stats: dict):
    r = http.get(ref.url)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    data = r.content
    if len(data) > config.MAX_DOC_MB * 1024 * 1024:
        raise RuntimeError("file too large")
    ctype = r.headers.get("content-type", "")
    sha = hashlib.sha256(data).hexdigest()
    if sha in seen_hashes:            # same file posted under another link
        return None
    seen_hashes.add(sha)

    pages, kind = extract(data, ctype)
    ext = "pdf" if kind == "pdf" else "html"
    year = ref.meeting_date.year if ref.meeting_date else "undated"
    path = f"{agency_id}/{year}/{sha[:20]}.{ext}"
    mb = len(data) / 1024 / 1024
    note = None
    if mb <= config.STORAGE_MAX_MB:
        try:
            db.upload(path, data, "application/pdf" if kind == "pdf" else "text/html")
        except Exception as e:                     # storage refused (usually size): keep the text anyway
            path, note = None, f"Copy not saved ({str(e)[:80]}). Page text kept; original is on the agency's site."
    else:
        path, note = None, f"Too large to keep a copy ({mb:.0f} MB). Page text kept; original is on the agency's site."

    total_chars = sum(len(p) for p in pages)
    screened = [screen_page(p) for p in pages]
    hits = sum(1 for h in screened if h)
    doc = db.insert("documents", {
        "agency_id": agency_id, "doc_type": ref.doc_type, "title": ref.title[:500],
        "meeting_date": ref.meeting_date, "fiscal_year": ref.fiscal_year, "source_url": ref.url,
        "storage_path": path, "sha256": sha, "page_count": len(pages),
        "processing_status": "keyword_screened" if total_chars > 50 else "error",
        "note": note if total_chars > 50 else "No text layer (scanned?). Needs OCR.",
        "keyword_hits": hits,
    }, on_conflict="agency_id,sha256", ignore_duplicates=True)
    if not doc:
        return None
    doc_id = doc[0]["id"]
    rows = [{"document_id": doc_id, "page_number": i + 1, "body": p, "keyword_hits": h or None}
            for i, (p, h) in enumerate(zip(pages, screened)) if p]
    for i in range(0, len(rows), 100):
        db.insert("document_pages", rows[i:i + 100], returning=False)
    stats["docs_new"] += 1
    stats["pages_screened"] += len(pages)
    return doc_id
