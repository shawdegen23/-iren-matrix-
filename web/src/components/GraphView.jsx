import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { supabase, FIT, TYPE_LABEL, SIGNAL_LABEL } from "../lib.js";

// How things connect, as a radial tree: agency type -> agency -> building -> signal.
// Click any node to isolate it and everything under it; the breadcrumb steps back out.
// Orange "follows up" lines join signals about the same project over time; they are drawn on top
// and don't pull on the layout.
const KIND = {
  root: { r: 5, color: "#4A6796" },
  hub: { r: 7, color: "#4A6796" },
  agency: { r: 5 },
  building: { r: 3.4, color: "#B9C6DB" },
  signal: { r: 2.4, color: "#FF9F6B" },
};
const INK = "#0D1726";

export default function GraphView({ agencies, selected, onSelect, onSelectBuilding, onOpenSignal }) {
  const box = useRef(null);
  const fg = useRef(null);
  const [size, setSize] = useState({ w: 800, h: 600 });
  const [data, setData] = useState({ buildings: [], signals: [], links: [] });
  const [focus, setFocus] = useState(null);        // node id the view is isolated to, e.g. "agency:12"
  const [hover, setHover] = useState(null);
  const nodeCache = useRef(new Map());              // same node objects across clicks, so they can glide

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    (async () => {
      const [b, s, l] = await Promise.all([
        supabase.from("buildings").select("id,agency_id,name").limit(5000),
        supabase.from("signals").select("id,agency_id,building_id,document_id,signal_type,site_text,project_scope,quote,page_number,documents(id,title,doc_type,meeting_date,storage_path,source_url,fetched_at,sha256,note)")
          .neq("review_status", "rejected").limit(5000),
        supabase.from("links").select("from_type,from_id,to_type,to_id,relation").eq("relation", "follows_up").limit(5000),
      ]);
      setData({ buildings: b.data || [], signals: s.data || [], links: l.data || [] });
    })();
  }, []);

  // When the sidebar filter changes, drop a focus that no longer exists.
  useEffect(() => { setFocus(null); }, [agencies]);

  // Full tree for the agencies in the current filter. Buildings appear only if they have signals,
  // so the picture stays about projects rather than every school site.
  const tree = useMemo(() => {
    const ids = new Set(agencies.map((a) => a.id));
    const byId = new Map();
    const add = (n, parent) => { byId.set(n.id, { ...n, parent, children: [] }); if (parent) byId.get(parent)?.children.push(n.id); };
    add({ id: "root", kind: "root", label: "All agencies" }, null);
    const types = [...new Set(agencies.map((a) => a.agency_type))];
    types.forEach((t) => add({ id: `hub:${t}`, kind: "hub", label: TYPE_LABEL[t] }, "root"));
    const sigCount = {};
    data.signals.forEach((s) => { sigCount[s.agency_id] = (sigCount[s.agency_id] || 0) + 1; });
    agencies.forEach((a) => add({ id: `agency:${a.id}`, kind: "agency", label: a.name, ref: a.id, color: FIT[a.fit].color,
                                  pilot: a.is_pilot, weight: sigCount[a.id] || 0 }, `hub:${a.agency_type}`));
    const withSignals = new Set(data.signals.map((s) => s.building_id).filter(Boolean));
    data.buildings.filter((b) => ids.has(b.agency_id) && withSignals.has(b.id))
      .forEach((b) => add({ id: `building:${b.id}`, kind: "building", label: b.name, ref: b.agency_id, bid: b.id }, `agency:${b.agency_id}`));
    data.signals.filter((s) => ids.has(s.agency_id)).forEach((s) => {
      const parent = s.building_id && byId.has(`building:${s.building_id}`) ? `building:${s.building_id}` : `agency:${s.agency_id}`;
      add({ id: `signal:${s.id}`, kind: "signal", label: `${SIGNAL_LABEL[s.signal_type]}${s.site_text ? `: ${s.site_text}` : ""}`,
            ref: s.agency_id, signal: s, dim: s.project_scope === "new_construction" }, parent);
    });
    return byId;
  }, [agencies, data]);

  // The visible graph: the focused node, everything under it, and the path above it for context.
  const graph = useMemo(() => {
    const rootId = focus && tree.has(focus) ? focus : "root";
    const keep = new Set();
    const walk = (id) => { keep.add(id); tree.get(id).children.forEach(walk); };
    walk(rootId);
    // Radial tree: the focused node in the middle, each level on its own ring, each branch given
    // a slice of the circle in proportion to how many leaves it holds.
    const leaves = new Map();
    const countLeaves = (id) => { const c = tree.get(id).children; const v = c.length ? c.reduce((t, k) => t + countLeaves(k), 0) : 1; leaves.set(id, v); return v; };
    countLeaves(rootId);
    const target = new Map([[rootId, { x: 0, y: 0, depth: 0 }]]);
    const total = leaves.get(rootId);
    const ring = (d) => (d === 0 ? 0 : 70 + (d - 1) * 95 + Math.min(220, total * 1.6) * (d / 3));
    const place = (id, a0, a1, depth) => {
      let a = a0;
      tree.get(id).children.forEach((c) => {
        const span = ((a1 - a0) * leaves.get(c)) / leaves.get(id);
        const mid = a + span / 2, r = ring(depth + 1);
        target.set(c, { x: r * Math.cos(mid), y: r * Math.sin(mid), depth: depth + 1 });
        place(c, a, a + span, depth + 1);
        a += span;
      });
    };
    place(rootId, -Math.PI / 2, (3 * Math.PI) / 2, 0);
    const nodes = [...keep].map((id) => {
      const n = tree.get(id);
      let o = nodeCache.current.get(id);
      if (!o) {                                     // new node: start at its parent's current spot so it grows out
        const par = nodeCache.current.get(n.parent);
        o = { id, x: par?.x ?? 0, y: par?.y ?? 0, fx: par?.x ?? 0, fy: par?.y ?? 0 };
        nodeCache.current.set(id, o);
      }
      Object.assign(o, { kind: n.kind, label: n.label, ref: n.ref, bid: n.bid, color: n.color, pilot: n.pilot, weight: n.weight, signal: n.signal, dim: n.dim,
                         tx: target.get(id).x, ty: target.get(id).y, depth: target.get(id).depth });
      return o;
    });
    const links = nodes.filter((n) => n.id !== rootId).map((n) => ({ source: nodeCache.current.get(tree.get(n.id).parent), target: n }));
    const follow = data.links.map((l) => [`signal:${l.from_id}`, `signal:${l.to_id}`]).filter(([a, b]) => keep.has(a) && keep.has(b));
    return { nodes, links, follow, rootId };
  }, [tree, focus, data.links]);

  const crumbs = useMemo(() => {
    const out = [];
    let id = graph.rootId;
    while (id) { const n = tree.get(id); if (!n) break; out.unshift({ id, label: n.label }); id = n.parent; }
    return out;
  }, [graph.rootId, tree]);

  // Glide every node from where it is to its new spot, and ease the camera to frame the result.
  useEffect(() => {
    const f = fg.current;
    if (!f || !graph.nodes.length) return;
    ['charge', 'link', 'center'].forEach((k) => f.d3Force(k, null));   // positions come only from the layout
    const from = graph.nodes.map((n) => [n.x ?? 0, n.y ?? 0]);
    const xs = graph.nodes.map((n) => n.tx), ys = graph.nodes.map((n) => n.ty);
    frame(700);
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const dur = reduce ? 1 : 650, t0 = performance.now();
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    let raf;
    const step = (now) => {
      const t = ease(Math.max(0, Math.min(1, (now - t0) / dur)));
      graph.nodes.forEach((n, i) => {
        n.x = n.fx = from[i][0] + (n.tx - from[i][0]) * t;
        n.y = n.fy = from[i][1] + (n.ty - from[i][1]) * t;
      });
      if (t < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [graph]);

  // Fit the camera to where the nodes are heading.
  const sizeRef = useRef(size);
  sizeRef.current = size;
  function frame(ms) {
    const f = fg.current;
    if (!f || !graph.nodes.length) return;
    const xs = graph.nodes.map((n) => n.tx), ys = graph.nodes.map((n) => n.ty), pad = 90;
    const bw = Math.max(...xs) - Math.min(...xs) + pad * 2, bh = Math.max(...ys) - Math.min(...ys) + pad * 2;
    const { w, h } = sizeRef.current;
    f.centerAt((Math.max(...xs) + Math.min(...xs)) / 2, (Math.max(...ys) + Math.min(...ys)) / 2, ms);
    f.zoom(Math.min(3, w / bw, h / bh), ms);
  }
  useEffect(() => { frame(0); }, [size.w, size.h]);

  const neighbors = useMemo(() => {
    if (!hover) return null;
    const s = new Set([hover.id]);
    let p = tree.get(hover.id)?.parent;
    while (p) { s.add(p); p = tree.get(p)?.parent; }
    const down = (id) => tree.get(id)?.children.forEach((c) => { s.add(c); down(c); });
    down(hover.id);
    return s;
  }, [hover, tree]);

  const click = (n) => {
    if (n.kind === "signal") return onOpenSignal?.(n.signal);
    setFocus(n.id === graph.rootId ? tree.get(n.id)?.parent || null : n.id);
    if (n.kind === "agency") onSelect(n.ref);
    if (n.kind === "building") onSelectBuilding?.(n.ref, n.bid);
  };

  const small = graph.nodes.length < 90;
  const counts = graph.nodes.reduce((c, n) => ({ ...c, [n.kind]: (c[n.kind] || 0) + 1 }), {});

  return (
    <div className="graph-wrap" ref={box}>
      <nav className="crumbs" aria-label="Graph focus">
        {crumbs.map((c, i) => (
          <span key={c.id}>
            {i > 0 && <span className="sep" aria-hidden="true">›</span>}
            {i < crumbs.length - 1 ? <button onClick={() => setFocus(c.id === "root" ? null : c.id)}>{c.label}</button> : <b>{c.label}</b>}
          </span>
        ))}
      </nav>
      <ForceGraph2D
        ref={fg} graphData={graph} width={size.w} height={size.h} backgroundColor={INK}
        cooldownTicks={0} warmupTicks={0} autoPauseRedraw={false} nodeRelSize={1} enableNodeDrag={false}
        linkColor={() => "rgba(111,127,156,0.28)"} linkWidth={0.6}
        onNodeHover={setHover} onNodeClick={click} onBackgroundClick={() => setHover(null)}
        onRenderFramePost={(ctx, scale) => {
          // "follows up" lines between signals, drawn without affecting the layout
          const pos = new Map(graph.nodes.map((n) => [n.id, n]));
          ctx.lineWidth = 1.3 / scale;
          ctx.strokeStyle = "rgba(255,159,107,0.75)";
          graph.follow.forEach(([a, b]) => {
            const p = pos.get(a), q = pos.get(b);
            if (p?.x == null || q?.x == null) return;
            ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
          });
        }}
        nodeCanvasObject={(n, ctx, scale) => {
          const k = KIND[n.kind];
          const faded = (neighbors && !neighbors.has(n.id)) || n.dim;
          const color = n.color || k.color;
          let r = k.r;
          if (n.kind === "agency") r = 4 + Math.min(5, Math.sqrt(n.weight || 0));
          if (n.kind === "agency" && n.ref === selected) r *= 1.4;
          ctx.globalAlpha = faded ? 0.18 : 1;
          if (n.kind === "agency" || n.kind === "signal") { ctx.shadowColor = color; ctx.shadowBlur = 8; }
          ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 2 * Math.PI); ctx.fillStyle = color; ctx.fill();
          ctx.shadowBlur = 0;
          if (n.pilot) { ctx.lineWidth = 0.8; ctx.strokeStyle = "#E8EEF7"; ctx.beginPath(); ctx.arc(n.x, n.y, r + 2, 0, 2 * Math.PI); ctx.stroke(); }
          const label = n.kind === "hub" || n.kind === "root" || n.id === graph.rootId
            || (n.kind === "agency" && (scale > 1.3 || small))
            || (n.kind === "building" && (scale > 2.4 || small))
            || (n.kind === "signal" && small && scale > 1.6)
            || (hover && (n.id === hover.id || tree.get(n.id)?.parent === hover.id || tree.get(hover.id)?.parent === n.id) && graph.nodes.length < 400);
          if (label && !faded) {
            const fs = (n.kind === "hub" || n.id === graph.rootId ? 13 : 11) / scale;
            ctx.font = `${n.kind === "hub" || n.id === graph.rootId ? 600 : 400} ${fs}px "Public Sans"`;
            ctx.textAlign = "center"; ctx.textBaseline = "top";
            const text = n.label.length > 40 ? n.label.slice(0, 38) + "…" : n.label;
            ctx.lineWidth = 3 / scale; ctx.strokeStyle = INK; ctx.lineJoin = "round";
            ctx.strokeText(text, n.x, n.y + r + 2 / scale);
            ctx.fillStyle = n.kind === "hub" ? "#AFC0DA" : n.kind === "signal" ? "#FFC6A6" : "#D5DEEC";
            ctx.fillText(text, n.x, n.y + r + 2 / scale);
          }
          ctx.globalAlpha = 1;
        }}
        nodePointerAreaPaint={(n, color, ctx) => { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(n.x, n.y, (KIND[n.kind].r || 4) + 3, 0, 2 * Math.PI); ctx.fill(); }}
      />
      <div className="graph-legend">
        <span><i style={{ background: KIND.hub.color }} />Agency type ({counts.hub || 0})</span>
        <span><i style={{ background: FIT.both.color }} />Agency ({counts.agency || 0})</span>
        <span><i style={{ background: KIND.building.color }} />Building with signals ({counts.building || 0})</span>
        <span><i style={{ background: KIND.signal.color }} />Signal ({counts.signal || 0})</span>
        <span className="hint">Click a type, agency or building to isolate it; click a signal to open its source. Faded signals are new construction.</span>
      </div>
    </div>
  );
}
