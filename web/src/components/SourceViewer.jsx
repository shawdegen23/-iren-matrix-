import { useEffect, useState } from "react";
import { supabase, signedUrl, fmtDate } from "../lib.js";
import PdfQuoteViewer from "./PdfQuoteViewer.jsx";

// Opens our saved copy of the document at the cited page, with the quote beside it.
// Files too large to keep a copy of show the stored text of the cited page instead, with the quote highlighted.
export default function SourceViewer({ signal, document: doc, onClose }) {
  const [url, setUrl] = useState(null);
  const [pageText, setPageText] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    if (doc?.storage_path) {
      signedUrl(doc.storage_path)
        .then((u) => setUrl(u))
        .catch((e) => setErr(e.message));
    } else if (doc?.id) {
      const page = signal?.page_number || 1;
      supabase.from("document_pages").select("page_number,body").eq("document_id", doc.id).eq("page_number", page).maybeSingle()
        .then(({ data, error }) => (error ? setErr(error.message) : setPageText(data ? data.body : "")));
    } else setErr("No saved copy of this document.");
  }, [doc, signal]);

  useEffect(() => {
    const k = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);

  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label="Source document">
      <div className="viewer-side">
        <button className="close" onClick={onClose} aria-label="Close">×</button>
        <h3>{doc?.title}</h3>
        <p className="muted">{fmtDate(doc?.meeting_date)}{signal ? `, page ${signal.page_number}` : ""}</p>
        {signal && (<><h4>What the reader flagged</h4><blockquote>“{signal.quote}”</blockquote>
          {url && <p className="muted small">Highlighted on page {signal.page_number} of the document.</p>}</>)}
        <h4>Provenance</h4>
        <dl className="facts">
          <div><dt>Saved</dt><dd>{doc?.fetched_at ? fmtDate(doc.fetched_at.slice(0, 10)) : "Unknown"}</dd></div>
          <div><dt>Fingerprint</dt><dd title={doc?.sha256}>{doc?.sha256 ? `${doc.sha256.slice(0, 12)}…` : "Unknown"}</dd></div>
          {doc?.note && <div><dt>Note</dt><dd>{doc.note}</dd></div>}
        </dl>
        {doc?.source_url && <a className="src-link" href={doc.source_url} target="_blank" rel="noreferrer">Open the original on the agency's site</a>}
        {url && <a className="src-link" href={url} target="_blank" rel="noreferrer">Open saved copy in a new tab</a>}
      </div>
      <div className="viewer-doc">
        {err ? <p className="empty">{err}</p>
          : url && doc.storage_path.endsWith(".pdf") ? <PdfQuoteViewer url={url} page={signal?.page_number || 1} quote={signal?.quote} />
          : url ? <iframe title="Document" src={url} />
          : pageText !== null ? <PageText text={pageText} quote={signal?.quote} page={signal?.page_number || 1} />
          : <p className="muted">Loading document…</p>}
      </div>
    </div>
  );
}

// The stored text of one page, with the flagged quote marked. Matching ignores spacing and line breaks.
function PageText({ text, quote, page }) {
  if (!text) return <p className="empty">No text stored for page {page}.</p>;
  let parts = [text];
  if (quote) {
    const words = quote.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const m = new RegExp(words.join("[\\s\\-]+"), "i").exec(text);
    if (m) parts = [text.slice(0, m.index), m[0], text.slice(m.index + m[0].length)];
  }
  return (
    <article className="page-text">
      <p className="muted small">Page {page} as stored. This file was too large to keep a copy, so this is its extracted text.</p>
      <pre>{parts[0]}{parts[1] && <mark>{parts[1]}</mark>}{parts[2]}</pre>
    </article>
  );
}
