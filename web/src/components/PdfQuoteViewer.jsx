import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

// Letters and digits only, lower-cased: makes matching ignore spacing, line breaks, hyphenation and quote styles.
const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, "");

/** Find the quote on a page. Returns highlight rectangles in viewport pixels, or [] if not found. */
async function findQuote(page, viewport, quote) {
  const { items } = await page.getTextContent();
  // Map every kept character back to (item, char index).
  const map = [];
  let text = "";
  items.forEach((it, i) => {
    for (let c = 0; c < it.str.length; c++) {
      const ch = it.str[c].toLowerCase();
      if (/[a-z0-9]/.test(ch)) { text += ch; map.push([i, c]); }
    }
  });
  const tryFind = (q) => (q.length >= 12 ? text.indexOf(q) : -1);
  let q = norm(quote);
  let at = tryFind(q);
  if (at < 0) {                       // fall back to the first part of the quote
    q = norm(quote.split(/\s+/).slice(0, 10).join(" "));
    at = tryFind(q);
  }
  if (at < 0) return [];
  // Characters [at, at+len) -> per-item character ranges -> rectangles.
  const ranges = new Map();
  for (let k = at; k < at + q.length; k++) {
    const [i, c] = map[k];
    const r = ranges.get(i) || [c, c];
    ranges.set(i, [Math.min(r[0], c), Math.max(r[1], c)]);
  }
  const rects = [];
  for (const [i, [c0, c1]] of ranges) {
    const it = items[i];
    if (!it.str.length) continue;
    const tx = pdfjs.Util.transform(viewport.transform, it.transform);
    const h = Math.hypot(tx[2], tx[3]);
    const w = it.width * viewport.scale;
    const x0 = tx[4] + (w * c0) / it.str.length;
    const x1 = tx[4] + (w * (c1 + 1)) / it.str.length;
    rects.push({ left: x0 - 2, top: tx[5] - h * 0.95, width: x1 - x0 + 4, height: h * 1.25 });
  }
  return rects;
}

// Renders the whole PDF (pages drawn as they scroll into view), jumps to the cited page and marks the quote.
export default function PdfQuoteViewer({ url, page: target = 1, quote }) {
  const box = useRef(null);
  const [doc, setDoc] = useState(null);
  const [size, setSize] = useState(null);       // first page size at our scale, used for placeholders
  const [err, setErr] = useState(null);
  const [found, setFound] = useState(null);     // null = looking, true/false

  useEffect(() => {
    let task = pdfjs.getDocument({ url, isEvalSupported: false });
    task.promise.then(async (d) => {
      const p1 = await d.getPage(1);
      const vp = p1.getViewport({ scale: 1 });
      const width = Math.min(box.current.clientWidth - 48, 1100);
      setSize({ scale: width / vp.width, w: width, h: (vp.height * width) / vp.width });
      setDoc(d);
    }).catch((e) => setErr(e.message));
    return () => task.destroy();
  }, [url]);

  // Scroll to the cited page once placeholders exist.
  useEffect(() => {
    if (!doc || !size) return;
    const el = box.current.querySelector(`[data-page="${target}"]`);
    el?.scrollIntoView({ block: "start" });
  }, [doc, size, target]);

  if (err) return <p className="empty">Couldn't open this PDF here: {err}. Use "Open saved copy in a new tab".</p>;
  return (
    <div className="pdfv" ref={box}>
      {quote && found === false && <p className="pdfv-note">The quote wasn't found word-for-word on page {target}; it may be a scanned page or split across columns.</p>}
      {doc && size && Array.from({ length: doc.numPages }, (_, i) => (
        <PdfPage key={i} doc={doc} n={i + 1} size={size} quote={i + 1 === target ? quote : null}
                 onFound={i + 1 === target ? setFound : undefined} eager={Math.abs(i + 1 - target) <= 1} />
      ))}
      {!doc && <p className="muted">Opening document…</p>}
    </div>
  );
}

function PdfPage({ doc, n, size, quote, onFound, eager }) {
  const wrap = useRef(null);
  const canvas = useRef(null);
  const [dims, setDims] = useState({ w: size.w, h: size.h });
  const [marks, setMarks] = useState([]);
  const drawn = useRef(false);

  useEffect(() => {
    const draw = async () => {
      if (drawn.current) return;
      drawn.current = true;
      const page = await doc.getPage(n);
      const vp = page.getViewport({ scale: size.scale });
      const dpr = window.devicePixelRatio || 1;
      const c = canvas.current;
      c.width = Math.floor(vp.width * dpr);
      c.height = Math.floor(vp.height * dpr);
      setDims({ w: vp.width, h: vp.height });
      await page.render({ canvasContext: c.getContext("2d"), viewport: vp, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null }).promise;
      if (quote) {
        const rects = await findQuote(page, vp, quote);
        setMarks(rects);
        onFound?.(rects.length > 0);
        if (rects.length) {
          requestAnimationFrame(() => wrap.current?.querySelector(".pdfv-mark")?.scrollIntoView({ block: "center", behavior: "smooth" }));
        }
      }
    };
    if (eager) { draw(); return; }
    const io = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && draw(), { rootMargin: "1200px 0px" });
    io.observe(wrap.current);
    return () => io.disconnect();
  }, [doc, n]);

  return (
    <div className="pdfv-page" data-page={n} ref={wrap} style={{ width: dims.w, height: dims.h }}>
      <canvas ref={canvas} style={{ width: dims.w, height: dims.h }} />
      {marks.map((r, i) => <span key={i} className="pdfv-mark" style={r} />)}
      <span className="pdfv-num">{n}</span>
    </div>
  );
}
