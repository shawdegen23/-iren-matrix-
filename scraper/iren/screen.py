"""Free first pass: which pages mention anything worth the AI's time?"""
from . import config


def screen_page(text: str) -> list[str]:
    """Return the measure categories found on a page (plus 'pain' if a pain word appears
    alongside a measure). An empty list means the page is skipped by the AI."""
    hits = [m for m, rx in config.COMPILED_MEASURES.items() if rx.search(text)]
    if hits and config.COMPILED_PAIN.search(text):
        hits.append("pain")
    return hits


def pages_for_review(pages: list[dict], neighbors: int = 1) -> list[int]:
    """Pages with hits plus the following page(s), since a project description often
    continues onto the next page. `pages` items: {page_number, keyword_hits}."""
    hit = {p["page_number"] for p in pages if p.get("keyword_hits")}
    out = set(hit)
    last = max((p["page_number"] for p in pages), default=0)
    for n in hit:
        for k in range(1, neighbors + 1):
            if n + k <= last:
                out.add(n + k)
    return sorted(out)
