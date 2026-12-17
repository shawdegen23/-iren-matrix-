"""Turn a downloaded file into per-page text."""
import re

from bs4 import BeautifulSoup


def clean(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def pages_from_pdf(data: bytes) -> list[str]:
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return [clean(p.get_text("text")) for p in doc]


def pages_from_html(data: bytes) -> list[str]:
    soup = BeautifulSoup(data, "html.parser")
    for t in soup(["script", "style", "nav", "header", "footer"]):
        t.decompose()
    text = clean(soup.get_text("\n"))
    # Split long HTML into ~4,000-character "pages" so citations stay precise.
    chunks, cur = [], ""
    for para in text.split("\n"):
        if len(cur) + len(para) > 4000 and cur:
            chunks.append(cur)
            cur = ""
        cur += para + "\n"
    if cur.strip():
        chunks.append(cur.strip())
    return chunks or [""]


def extract(data: bytes, content_type: str) -> tuple[list[str], str]:
    """Returns (pages, kind) where kind is 'pdf' or 'html'."""
    is_pdf = data[:5] == b"%PDF-" or "pdf" in (content_type or "")
    if is_pdf:
        return pages_from_pdf(data), "pdf"
    return pages_from_html(data), "html"
