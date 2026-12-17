import { useEffect, useState } from "react";
import { supabase, FIT, TYPE_LABEL, SIGNAL_LABEL, fmtDate } from "../lib.js";
import SignalCard from "./SignalCard.jsx";
import Lamps from "./Lamps.jsx";

const TABS = ["Leads", "Buildings", "Signals", "Documents"];

export default function AgencyPanel({ agency, initialBuildingId, onClose, onOpenSource, onChange }) {
  const [tab, setTab] = useState("Leads");
  const [data, setData] = useState(null);
  const [building, setBuilding] = useState(null);

  const load = async () => {
    const id = agency.id;
    const [b, d, s, l] = await Promise.all([
      supabase.from("buildings").select("*").eq("agency_id", id).order("name"),
      supabase.from("documents").select("id,title,doc_type,meeting_date,fiscal_year,source_url,storage_path,page_count,keyword_hits,processing_status,fetched_at,sha256,note")
        .eq("agency_id", id).order("meeting_date", { ascending: false, nullsFirst: false }).limit(400),
      supabase.from("signals").select("*, documents(id,title,doc_type,meeting_date,storage_path,source_url,fetched_at,sha256,note)")
        .eq("agency_id", id).neq("review_status", "rejected").order("created_at", { ascending: false }).limit(500),
      supabase.from("leads").select("*").eq("agency_id", id).order("score", { ascending: false, nullsFirst: false }),
    ]);
    setData({ buildings: b.data || [], documents: d.data || [], signals: s.data || [], leads: l.data || [] });
    if (initialBuildingId) setBuilding((b.data || []).find((x) => x.id === initialBuildingId) || null);
  };
  useEffect(() => { load(); }, [agency.id]);
  useEffect(() => {
    const k = (e) => e.key === "Escape" && (building ? setBuilding(null) : onClose());
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [building]);

  const e = agency.electric_utilities?.includes("SCE");
  const g = agency.gas_utilities?.includes("SoCalGas");
  const bName = (id) => data?.buildings.find((b) => b.id === id)?.name;
  const kind = agency.agency_type === "county" ? "County government" : `${TYPE_LABEL[agency.agency_type]}, ${agency.county} County`;

  return (
    <aside className="panel" aria-label={`${agency.name} account`}>
      <header className="panel-head">
        <button className="close" onClick={onClose} aria-label="Close">
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M1 1l12 12M13 1L1 13" stroke="currentColor" strokeWidth="1.6" /></svg>
        </button>
        <p className="kind">{kind}{agency.is_pilot && <span className="pilot-tag">Pilot</span>}</p>
        <h2>{agency.name}</h2>

        <div className="utilities">
          <div className={e ? "yes" : "no"}>
            <Lamps electric={e} gas={false} title={e ? "Electric counts" : "Electric doesn't count"} />
            <span className="u-name">{agency.electric_utilities?.join(", ") || "Electric unknown"}</span>
            <span className="u-verdict">{e ? "Electric counts" : "Electric out"}</span>
          </div>
          <div className={g ? "yes" : "no"}>
            <Lamps electric={false} gas={g} title={g ? "Gas counts" : "Gas doesn't count"} />
            <span className="u-name">{agency.gas_utilities?.join(", ") || "Gas unknown"}</span>
            <span className="u-verdict">{g ? "Gas counts" : "Gas out"}</span>
          </div>
        </div>
        {agency.utility_note && <p className="note">{agency.utility_note}. Unverified against the state territory maps.</p>}

        <dl className="stats">
          <div><dd>{agency.open_leads}</dd><dt>open leads</dt></div>
          <div><dd>{agency.signal_count}</dd><dt>signals</dt></div>
          <div><dd>{agency.building_count}</dd><dt>buildings</dt></div>
          <div><dd>{agency.document_count}</dd><dt>documents</dt></div>
        </dl>
      </header>

      {building ? (
        <BuildingDetail b={building} signals={data.signals.filter((s) => s.building_id === building.id)}
                        leads={data.leads.filter((l) => l.building_id === building.id)}
                        onBack={() => setBuilding(null)} onOpenSource={onOpenSource} />
      ) : (
        <>
          <div className="tabs" role="tablist">
            {TABS.map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>
                {t}{data && data[t.toLowerCase()].length > 0 && <span className="n">{data[t.toLowerCase()].length}</span>}
              </button>
            ))}
          </div>
          <div className="panel-body">
            {!data && <p className="muted pad">Loading…</p>}
            {data && tab === "Leads" && (data.leads.length ? data.leads.map((l) => (
              <button key={l.id} className="row" onClick={() => l.building_id && setBuilding(data.buildings.find((b) => b.id === l.building_id))}>
                <Score v={l.score} />
                <span className="row-main"><strong>{l.title}</strong>
                  <small>{l.program === "sports_lighting" ? "Sports field lighting" : "NMEC"}, {l.status}</small></span>
              </button>
            )) : <Empty kind="leads" agency={agency} />)}

            {data && tab === "Buildings" && (data.buildings.length ? data.buildings.map((b) => (
              <button key={b.id} className="row" onClick={() => setBuilding(b)}>
                <Lamps electric={b.electric_eligible} gas={b.gas_eligible} />
                <span className="row-main"><strong>{b.name}</strong>
                  <small>{[b.building_type, b.sq_ft && `${b.sq_ft.toLocaleString()} sq ft`, b.year_built && `built ${b.year_built}`,
                           b.est_eui_kbtu_sf && `${Number(b.est_eui_kbtu_sf).toFixed(0)} kBtu/sq ft`,
                           b.source === "documents" && "from documents"].filter(Boolean).join(", ") || "No details yet"}</small></span>
              </button>
            )) : <Empty kind="buildings" agency={agency} />)}

            {data && tab === "Signals" && (data.signals.length
              ? data.signals.map((s) => <SignalCard key={s.id} s={s} building={bName(s.building_id)} onOpenSource={onOpenSource} onChange={() => { load(); onChange(); }} />)
              : <Empty kind="signals" agency={agency} />)}

            {data && tab === "Documents" && (data.documents.length ? data.documents.map((d) => (
              <button key={d.id} className="row doc" onClick={() => onOpenSource({ document: d })}>
                <span className={`flag ${d.keyword_hits ? "hot" : ""}`} title={d.keyword_hits ? `${d.keyword_hits} pages flagged` : "Nothing flagged"}>{d.keyword_hits || ""}</span>
                <span className="row-main"><strong>{d.title}</strong>
                  <small>{fmtDate(d.meeting_date)}, {d.page_count || "?"} pages{d.note ? `. ${d.note}` : ""}</small></span>
              </button>
            )) : <Empty kind="documents" agency={agency} />)}
          </div>
        </>
      )}
      {agency.agenda_url && <a className="panel-foot" href={agency.agenda_url} target="_blank" rel="noreferrer">Open {agency.name}'s agenda site</a>}
    </aside>
  );
}

export function Score({ v }) {
  const s = Math.round(v || 0);
  return <span className="score" style={{ "--s": s }} aria-label={`Score ${s} of 100`}><b>{s}</b></span>;
}

function BuildingDetail({ b, signals, leads, onBack, onOpenSource }) {
  const facts = [
    ["Type", b.building_type], ["Address", b.address], ["Size", b.sq_ft && `${b.sq_ft.toLocaleString()} sq ft`],
    ["Year built", b.year_built], ["Pool", b.has_pool == null ? null : b.has_pool ? "Yes" : "No"],
    ["Electric utility", b.electric_utility], ["Gas utility", b.gas_utility],
    ["Four walls", b.four_walls == null ? null : b.four_walls ? "Yes" : "No"],
    ["Last upgrade", b.last_known_upgrade_year],
    ["Energy use", b.est_eui_kbtu_sf && `${Number(b.est_eui_kbtu_sf).toFixed(1)} kBtu/sq ft/yr`],
    ["Electricity", b.annual_kwh && `${Math.round(b.annual_kwh).toLocaleString()} kWh/yr`],
    ["Gas", b.annual_therms && `${Math.round(b.annual_therms).toLocaleString()} therms/yr`],
    ["ENERGY STAR", b.energy_star_score != null ? `${b.energy_star_score} of 100` : null],
    ["Energy source", b.est_source],
  ];
  return (
    <div className="panel-body">
      <button className="back" onClick={onBack}>
        <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M8 1L3 6l5 5" fill="none" stroke="currentColor" strokeWidth="1.6" /></svg>
        All buildings
      </button>
      <h3 className="b-title">{b.name}</h3>
      <p className="b-lamps"><Lamps electric={b.electric_eligible} gas={b.gas_eligible} />
        {b.electric_eligible && b.gas_eligible ? "Electric and gas count" : b.electric_eligible ? "Electric counts" : b.gas_eligible ? "Gas counts" : b.electric_utility || b.gas_utility ? "Neither fuel counts" : "Utility not checked yet"}</p>
      {b.source === "documents" && <p className="note">Added because the documents mention it. Location and details still need filling in.</p>}
      {b.notes && b.source !== "documents" && <p className="note">{b.notes}</p>}
      <dl className="facts">
        {facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className={v == null ? "muted" : ""}>{v ?? "Unknown"}</dd></div>)}
      </dl>
      {leads.map((l) => (
        <div key={l.id} className="breakdown">
          <div className="bd-head"><Score v={l.score} /><span>Lead score, {l.program === "sports_lighting" ? "sports field lighting" : "NMEC"}</span></div>
          <ul>{Object.entries(l.score_breakdown || {}).map(([k, v]) => (
            <li key={k}><span>{k === "utility_fit" ? "Utility fit" : SIGNAL_LABEL[k] || k.replace("_", " ")}</span><b>{k === "utility_fit" ? `×${v}` : v > 0 ? `+${v}` : v}</b></li>
          ))}</ul>
        </div>
      ))}
      <h4>Timeline</h4>
      <div className="timeline">
        {signals.length ? [...signals].sort((a, c) => (a.documents?.meeting_date || "").localeCompare(c.documents?.meeting_date || ""))
          .map((s) => <SignalCard key={s.id} s={s} onOpenSource={onOpenSource} compact />)
          : <p className="muted">No signals linked to this building yet.</p>}
      </div>
    </div>
  );
}

function Empty({ kind, agency }) {
  const configured = !!agency.agenda_platform;
  const msg = {
    leads: "Leads show up here once signals are tied to a building and scored.",
    buildings: "Buildings are added from the documents as they're read, or by hand.",
    signals: configured ? "Signals show up after the AI reads this agency's flagged pages." : "This agency isn't in the scraper yet.",
    documents: configured ? "The scraper is set up for this agency. Documents show up after its first run."
                          : "This agency isn't in the scraper yet. Add its agenda site to sources.yaml to start collecting.",
  }[kind];
  return <p className="empty">{msg}</p>;
}
