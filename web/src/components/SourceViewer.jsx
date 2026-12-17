import { useEffect, useState } from "react";
import { signedUrl, fmtDate } from "../lib.js";

// Opens our saved copy of the document at the cited page, with the quote beside it.
export default function SourceViewer({ signal, document: doc, onClose }) {
  const [url, setUrl] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    if (!doc?.storage_path) { setErr("No saved copy of this document."); return; }
    signedUrl(doc.storage_path)
      .then((u) => setUrl(doc.storage_path.endsWith(".pdf") && signal ? `${u}#page=${signal.page_number}` : u))
      .catch((e) => setErr(e.message));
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
          <p className="muted small">Use your PDF viewer's search (Ctrl/Cmd + F) to highlight these words on the page.</p></>)}
        <h4>Provenance</h4>
        <dl className="facts">
          <div><dt>Saved</dt><dd>{doc?.fetched_at ? fmtDate(doc.fetched_at.slice(0, 10)) : "Unknown"}</dd></div>
          <div><dt>Fingerprint</dt><dd title={doc?.sha256}>{doc?.sha256 ? `${doc.sha256.slice(0, 12)}…` : "Unknown"}</dd></div>
        </dl>
        {doc?.source_url && <a className="src-link" href={doc.source_url} target="_blank" rel="noreferrer">Open on the agency's site</a>}
        {url && <a className="src-link" href={url} target="_blank" rel="noreferrer">Open saved copy in a new tab</a>}
      </div>
      <div className="viewer-doc">
        {err ? <p className="empty">{err}</p> : url ? <iframe title="Document" src={url} /> : <p className="muted">Loading document…</p>}
      </div>
    </div>
  );
}
