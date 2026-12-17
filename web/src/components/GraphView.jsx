import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { supabase, FIT, TYPE_LABEL, SIGNAL_LABEL } from "../lib.js";

// Obsidian-style map of how things connect: agency type hubs → agencies → buildings → signals → documents,
// plus "follows up" links between signals over time.
const KIND = {
  hub: { r: 7, color: "#3E5786" },
  agency: { r: 4.5 },
  building: { r: 3, color: "#B9C6DB" },
  signal: { r: 2.2, color: "#FF9F6B" },
  document: { r: 1.8, color: "#6F7F9C" },
};

export default function GraphView({ agencies, selected, onSelect }) {
  const box = useRef(null);
  const fg = useRef(null);
  const [size, setSize] = useState({ w: 800, h: 600 });
  const [extra, setExtra] = useState({ buildings: [], signals: [], documents: [], links: [] });
  const [hover, setHover] = useState(null);
  const fitted = useRef(false);

  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    (async () => {
      const [b, s, d, l] = await Promise.all([
        supabase.from("buildings").select("id,agency_id,name").limit(3000),
        supabase.from("signals").select("id,agency_id,building_id,document_id,signal_type,site_text").neq("review_status", "rejected").limit(5000),
        supabase.from("documents").select("id,agency_id,title").gt("keyword_hits", 0).limit(3000),
        supabase.from("links").select("from_type,from_id,to_type,to_id,relation").limit(5000),
      ]);
      setExtra({ buildings: b.data || [], signals: s.data || [], documents: d.data || [], links: l.data || [] });
    })();
  }, []);

  const graph = useMemo(() => {
    const ids = new Set(agencies.map((a) => a.id));
    const nodes = [], links = [];
    const types = [...new Set(agencies.map((a) => a.agency_type))];
    types.forEach((t) => nodes.push({ id: `hub:${t}`, kind: "hub", label: TYPE_LABEL[t] }));
    agencies.forEach((a) => {
      nodes.push({ id: `agency:${a.id}`, kind: "agency", label: a.name, ref: a.id, color: FIT[a.fit].color, pilot: a.is_pilot });
      links.push({ source: `hub:${a.agency_type}`, target: `agency:${a.id}` });
    });
    const docIds = new Set();
    extra.signals.filter((s) => ids.has(s.agency_id)).forEach((s) => docIds.add(s.document_id));
    extra.documents.filter((d) => ids.has(d.agency_id) && docIds.has(d.id)).forEach((d) => {
      nodes.push({ id: `document:${d.id}`, kind: "document", label: d.title, ref: d.agency_id });
    });
    extra.buildings.filter((b) => ids.has(b.agency_id)).forEach((b) => {
      nodes.push({ id: `building:${b.id}`, kind: "building", label: b.name, ref: b.agency_id });
      links.push({ source: `agency:${b.agency_id}`, target: `building:${b.id}` });
    });
    const have = new Set(nodes.map((n) => n.id));
    extra.signals.filter((s) => ids.has(s.agency_id)).forEach((s) => {
      nodes.push({ id: `signal:${s.id}`, kind: "signal", label: `${SIGNAL_LABEL[s.signal_type]}${s.site_text ? `: ${s.site_text}` : ""}`, ref: s.agency_id });
      links.push({ source: s.building_id && have.has(`building:${s.building_id}`) ? `building:${s.building_id}` : `agency:${s.agency_id}`, target: `signal:${s.id}` });
      if (have.has(`document:${s.document_id}`)) links.push({ source: `signal:${s.id}`, target: `document:${s.document_id}`, faint: true });
    });
    const all = new Set(nodes.map((n) => n.id));
    extra.links.forEach((l) => {
      const a = `${l.from_type}:${l.from_id}`, b = `${l.to_type}:${l.to_id}`;
      if (all.has(a) && all.has(b)) links.push({ source: a, target: b, relation: l.relation });
    });
    return { nodes, links };
  }, [agencies, extra]);

  useEffect(() => {
    fitted.current = false;
    fg.current?.d3Force("charge")?.strength(-28);
    fg.current?.d3Force("link")?.distance((l) => (String(l.source.id || l.source).startsWith("hub") ? 46 : 18));
  }, [graph]);

  const neighbors = useMemo(() => {
    if (!hover) return null;
    const s = new Set([hover.id]);
    graph.links.forEach((l) => {
      const a = l.source.id || l.source, b = l.target.id || l.target;
      if (a === hover.id) s.add(b);
      if (b === hover.id) s.add(a);
    });
    return s;
  }, [hover, graph]);

  const counts = graph.nodes.reduce((c, n) => ({ ...c, [n.kind]: (c[n.kind] || 0) + 1 }), {});

  return (
    <div className="graph-wrap" ref={box}>
      <ForceGraph2D
        ref={fg} graphData={graph} width={size.w} height={size.h} backgroundColor="#0D1726"
        cooldownTicks={180} nodeRelSize={1}
        onEngineStop={() => { if (!fitted.current) { fg.current?.zoomToFit(400, 70); fitted.current = true; } }}
        linkColor={(l) => l.relation === "follows_up" ? "rgba(255,159,107,0.8)" : l.faint ? "rgba(111,127,156,0.18)" : "rgba(111,127,156,0.32)"}
        linkWidth={(l) => (l.relation === "follows_up" ? 1.4 : 0.6)}
        linkDirectionalParticles={(l) => (l.relation === "follows_up" ? 2 : 0)}
        linkDirectionalParticleWidth={1.6}
        onNodeHover={setHover}
        onNodeClick={(n) => n.ref && onSelect(n.ref)}
        nodeCanvasObject={(n, ctx, scale) => {
          const k = KIND[n.kind];
          const dim = neighbors && !neighbors.has(n.id);
          const color = n.color || k.color;
          const r = k.r * (n.kind === "agency" && n.ref === selected ? 1.6 : 1);
          ctx.globalAlpha = dim ? 0.15 : 1;
          if (n.kind === "agency" || n.kind === "signal") { ctx.shadowColor = color; ctx.shadowBlur = 10; }
          ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, 2 * Math.PI); ctx.fillStyle = color; ctx.fill();
          ctx.shadowBlur = 0;
          if (n.pilot) { ctx.lineWidth = 0.8; ctx.strokeStyle = "#E8EEF7"; ctx.beginPath(); ctx.arc(n.x, n.y, r + 2, 0, 2 * Math.PI); ctx.stroke(); }
          const showLabel = n.kind === "hub" || (n.kind === "agency" && scale > 1.6) || (scale > 3.2 && n.kind === "building") || (neighbors?.has(n.id));
          if (showLabel && !dim) {
            const fs = (n.kind === "hub" ? 13 : 11) / scale;
            ctx.font = `${n.kind === "hub" ? 600 : 400} ${fs}px "Public Sans"`;
            ctx.fillStyle = n.kind === "hub" ? "#AFC0DA" : "#D5DEEC";
            ctx.textAlign = "center"; ctx.textBaseline = "top";
            const text = n.label.length > 42 ? n.label.slice(0, 40) + "…" : n.label;
            ctx.lineWidth = 3 / scale; ctx.strokeStyle = "#0F1A2B"; ctx.lineJoin = "round";
            ctx.strokeText(text, n.x, n.y + r + 2 / scale);
            ctx.fillText(text, n.x, n.y + r + 2 / scale);
          }
          ctx.globalAlpha = 1;
        }}
        nodePointerAreaPaint={(n, color, ctx) => { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(n.x, n.y, KIND[n.kind].r + 2, 0, 2 * Math.PI); ctx.fill(); }}
      />
      <div className="graph-legend">
        <span><i style={{ background: KIND.hub.color }} />Agency type ({counts.hub || 0})</span>
        <span><i style={{ background: FIT.both.color }} />Agency ({counts.agency || 0})</span>
        <span><i style={{ background: KIND.building.color }} />Building ({counts.building || 0})</span>
        <span><i style={{ background: KIND.signal.color }} />Signal ({counts.signal || 0})</span>
        <span><i style={{ background: KIND.document.color }} />Document ({counts.document || 0})</span>
        <span className="hint">Orange lines join signals about the same project over time. Hover to trace, click to open.</span>
      </div>
    </div>
  );
}
