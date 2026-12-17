import { useEffect, useMemo, useState } from "react";
import { supabase, TYPE_LABEL } from "../lib.js";
import Lamps from "./Lamps.jsx";
import { Score } from "./AgencyPanel.jsx";

// The building matrix: every known building, its measured energy, which fuels count, and its lead score.
const COLS = [
  { k: "name", label: "Building" },
  { k: "agency", label: "Agency" },
  { k: "type", label: "Type" },
  { k: "sq_ft", label: "Sq ft", num: true },
  { k: "year_built", label: "Built", num: true },
  { k: "eui", label: "kBtu/sq ft", num: true, title: "Energy use per square foot per year (measured)" },
  { k: "annual_kwh", label: "kWh / yr", num: true },
  { k: "annual_therms", label: "Therms / yr", num: true },
  { k: "energy_star_score", label: "ENERGY STAR", num: true },
  { k: "signals", label: "Signals", num: true },
  { k: "score", label: "Lead", num: true },
];
const fmt = (n) => (n == null ? "–" : Math.round(n).toLocaleString());

export default function BuildingsView({ agencies, visible, onOpen }) {
  const [rows, setRows] = useState(null);
  const [sort, setSort] = useState({ k: "eui", dir: -1 });
  const [q, setQ] = useState("");
  const [measuredOnly, setMeasuredOnly] = useState(false);
  const [eligibleOnly, setEligibleOnly] = useState(true);

  useEffect(() => {
    (async () => {
      const all = [];
      for (let from = 0; ; from += 1000) {
        const { data } = await supabase.from("buildings")
          .select("id,agency_id,name,building_type,sq_ft,year_built,est_eui_kbtu_sf,annual_kwh,annual_therms,energy_star_score,electric_eligible,gas_eligible,electric_utility,gas_utility,benchmarked,source,signals(count),leads(score)")
          .range(from, from + 999);
        all.push(...(data || []));
        if (!data || data.length < 1000) break;
      }
      const name = Object.fromEntries(agencies.map((a) => [a.id, a]));
      setRows(all.map((b) => ({
        ...b, agency: name[b.agency_id]?.name || "", agencyType: name[b.agency_id]?.agency_type,
        type: b.building_type || "", eui: b.est_eui_kbtu_sf, signals: b.signals?.[0]?.count || 0,
        score: Math.max(0, ...(b.leads || []).map((l) => l.score || 0)) || null,
      })));
    })();
  }, [agencies]);

  const shown = useMemo(() => {
    if (!rows) return [];
    const t = q.trim().toLowerCase();
    const ids = new Set((visible || agencies).map((a) => a.id));
    return rows
      .filter((r) => ids.has(r.agency_id))
      .filter((r) => (!t || `${r.name} ${r.agency} ${r.type}`.toLowerCase().includes(t))
        && (!measuredOnly || r.benchmarked) && (!eligibleOnly || r.electric_eligible || r.gas_eligible))
      .sort((a, b) => {
        const x = a[sort.k] ?? (COLS.find((c) => c.k === sort.k)?.num ? -Infinity : "");
        const y = b[sort.k] ?? (COLS.find((c) => c.k === sort.k)?.num ? -Infinity : "");
        return (x > y ? 1 : x < y ? -1 : 0) * sort.dir;
      });
  }, [rows, q, sort, measuredOnly, eligibleOnly, visible]);

  const measured = rows?.filter((r) => r.benchmarked).length || 0;

  return (
    <div className="portfolio">
      <h1 className="page-title">Buildings</h1>
      <section className="totals">
        <p><b>{rows ? rows.length : "…"}</b>buildings</p>
        <p><b>{measured}</b>with measured energy</p>
        <p><b>{rows ? rows.filter((r) => r.electric_eligible && r.gas_eligible).length : "…"}</b>both fuels count</p>
        <p><b>{rows ? rows.filter((r) => r.signals > 0).length : "…"}</b>with signals</p>
        <p className="runs">School sites from the state school directory; measured energy from the state benchmarking program (buildings 50,000 sq ft and up); utilities checked against the state territory maps.</p>
      </section>

      <div className="table-tools">
        <input className="search" type="search" placeholder="Find a building, agency or type" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Find a building" />
        <label className="chk"><input type="checkbox" checked={eligibleOnly} onChange={(e) => setEligibleOnly(e.target.checked)} />Only where a fuel counts</label>
        <label className="chk"><input type="checkbox" checked={measuredOnly} onChange={(e) => setMeasuredOnly(e.target.checked)} />Only measured energy</label>
        <span className="muted small">{shown.length} shown</span>
      </div>

      <div className="table-wrap">
        <table>
          <thead><tr>{COLS.map((c) => (
            <th key={c.k} className={c.num ? "num" : ""} title={c.title} aria-sort={sort.k === c.k ? (sort.dir > 0 ? "ascending" : "descending") : "none"}>
              <button onClick={() => setSort((s) => ({ k: c.k, dir: s.k === c.k ? -s.dir : c.num ? -1 : 1 }))}>
                {c.label}{sort.k === c.k && <span className="arrow" aria-hidden="true">{sort.dir > 0 ? "↑" : "↓"}</span>}
              </button>
            </th>))}</tr></thead>
          <tbody>{shown.slice(0, 600).map((r) => (
            <tr key={r.id} onClick={() => onOpen(r.agency_id, r.id)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onOpen(r.agency_id, r.id)}>
              <td className="name"><Lamps electric={r.electric_eligible} gas={r.gas_eligible} title={`Electric: ${r.electric_utility || "unknown"}, gas: ${r.gas_utility || "unknown"}`} />{r.name}</td>
              <td className="muted">{r.agency}</td>
              <td className="muted">{r.type}</td>
              <td className="num">{fmt(r.sq_ft)}</td>
              <td className="num">{r.year_built ?? "–"}</td>
              <td className={`num ${r.eui > 100 ? "hot" : ""}`}>{r.eui == null ? "–" : r.eui.toFixed(1)}</td>
              <td className="num">{fmt(r.annual_kwh)}</td>
              <td className="num">{fmt(r.annual_therms)}</td>
              <td className={`num ${r.energy_star_score != null && r.energy_star_score < 25 ? "hot" : ""}`}>{r.energy_star_score ?? "–"}</td>
              <td className="num">{r.signals || "–"}</td>
              <td className="num">{r.score ? <Score v={r.score} /> : "–"}</td>
            </tr>))}</tbody>
        </table>
        {!rows && <p className="empty">Loading buildings…</p>}
      </div>
    </div>
  );
}
