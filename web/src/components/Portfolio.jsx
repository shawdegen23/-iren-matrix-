import { useEffect, useMemo, useState } from "react";
import { supabase, FIT, TYPE_LABEL, fmtDate } from "../lib.js";
import Lamps from "./Lamps.jsx";
import { Score } from "./AgencyPanel.jsx";

const COLS = [
  { k: "name", label: "Agency" },
  { k: "agency_type", label: "Type" },
  { k: "fit", label: "Fuel that counts" },
  { k: "open_leads", label: "Open leads", num: true },
  { k: "top_score", label: "Top score", num: true },
  { k: "signal_count", label: "Signals", num: true },
  { k: "building_count", label: "Buildings", num: true },
  { k: "document_count", label: "Documents", num: true },
  { k: "latest_document", label: "Latest record" },
];

export default function Portfolio({ agencies, onSelect }) {
  const [sort, setSort] = useState({ k: "top_score", dir: -1 });
  const [leads, setLeads] = useState([]);
  const [runs, setRuns] = useState([]);

  useEffect(() => {
    supabase.from("leads").select("*, agencies(name), buildings(name)").not("status", "in", "(dropped,enrolled)")
      .order("score", { ascending: false, nullsFirst: false }).limit(500).then(({ data }) => setLeads(data || []));
    supabase.from("scrape_runs").select("*").order("started_at", { ascending: false }).limit(5).then(({ data }) => setRuns(data || []));
  }, []);

  const ids = useMemo(() => new Set(agencies.map((a) => a.id)), [agencies]);
  const shownLeads = leads.filter((l) => ids.has(l.agency_id));
  const rows = useMemo(() => [...agencies].sort((a, b) => {
    const x = a[sort.k] ?? (COLS.find((c) => c.k === sort.k)?.num ? -1 : "");
    const y = b[sort.k] ?? (COLS.find((c) => c.k === sort.k)?.num ? -1 : "");
    return (x > y ? 1 : x < y ? -1 : 0) * sort.dir;
  }), [agencies, sort]);

  const totals = agencies.reduce((t, a) => ({
    leads: t.leads + (a.open_leads || 0), signals: t.signals + (a.signal_count || 0),
    docs: t.docs + (a.document_count || 0), buildings: t.buildings + (a.building_count || 0),
  }), { leads: 0, signals: 0, docs: 0, buildings: 0 });

  return (
    <div className="portfolio">
      <h1 className="page-title">Portfolio</h1>
      <section className="totals">
        <p><b>{agencies.length}</b>agencies</p>
        <p><b>{totals.buildings}</b>buildings</p>
        <p><b>{totals.docs}</b>documents read</p>
        <p><b>{totals.signals}</b>signals</p>
        <p><b>{totals.leads}</b>open leads</p>
        <p className="runs">{runs[0] ? `Last scraper run ${fmtDate(runs[0].started_at.slice(0, 10))}: ${runs[0].status}, ${runs[0].docs_new} new documents, ${runs[0].signals_new} new signals, about $${Number(runs[0].est_cost_usd || 0).toFixed(2)} in AI reading`
                                     : "The scraper hasn't run yet."}</p>
      </section>

      <section>
        <h2>Top leads</h2>
        {shownLeads.length ? (
          <ol className="lead-list">
            {shownLeads.slice(0, 25).map((l) => (
              <li key={l.id}><button className="row lead" onClick={() => onSelect(l.agency_id)}>
                <Score v={l.score} />
                <span className="row-main"><strong>{l.title}</strong>
                  <small>{l.agencies?.name}, {l.program === "sports_lighting" ? "sports field lighting" : "NMEC"}, {l.status}</small></span>
              </button></li>
            ))}
          </ol>
        ) : <p className="empty">No leads yet. They're scored automatically once the scraper finds signals tied to buildings.</p>}
      </section>

      <section>
        <h2>All agencies</h2>
        <div className="table-wrap">
          <table>
            <thead><tr>{COLS.map((c) => (
              <th key={c.k} className={c.num ? "num" : ""} aria-sort={sort.k === c.k ? (sort.dir > 0 ? "ascending" : "descending") : "none"}>
                <button onClick={() => setSort((s) => ({ k: c.k, dir: s.k === c.k ? -s.dir : c.num ? -1 : 1 }))}>
                  {c.label}{sort.k === c.k && <span className="arrow" aria-hidden="true">{sort.dir > 0 ? "↑" : "↓"}</span>}
                </button>
              </th>))}</tr></thead>
            <tbody>{rows.map((a) => (
              <tr key={a.id} onClick={() => onSelect(a.id)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onSelect(a.id)}>
                <td className="name"><Lamps fit={a.fit} />{a.name}{a.is_pilot && <span className="pilot-tag">Pilot</span>}</td>
                <td>{TYPE_LABEL[a.agency_type]}</td>
                <td className="muted">{FIT[a.fit].label}</td>
                <td className="num">{a.open_leads}</td>
                <td className="num">{a.top_score ?? "–"}</td>
                <td className="num">{a.signal_count}</td>
                <td className="num">{a.building_count}</td>
                <td className="num">{a.document_count}</td>
                <td>{a.latest_document ? fmtDate(a.latest_document) : "–"}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
