import { useEffect, useState } from "react";
import { supabase } from "../lib.js";
import SignalCard from "./SignalCard.jsx";

// Every AI flag waits here until someone confirms or rejects it. That feedback is how the
// keywords and prompts get tuned in the first month.
export default function ReviewQueue({ agencies, visible, onOpenSource, onChange }) {
  const [rows, setRows] = useState(null);
  const [agency, setAgency] = useState("");
  const name = (id) => agencies.find((a) => a.id === id)?.name;

  const load = async () => {
    let q = supabase.from("signals").select("*, documents(id,title,doc_type,meeting_date,storage_path,source_url,fetched_at,sha256,note)")
      .eq("review_status", "pending").order("confidence", { ascending: false }).limit(1000);
    if (agency) q = q.eq("agency_id", agency);
    const { data } = await q;
    setRows(data || []);
  };
  useEffect(() => { load(); }, [agency]);

  const shown = rows && rows.filter((s) => !visible || visible.some((a) => a.id === s.agency_id));
  return (
    <div className="review-page">
      <header>
        <h1 className="page-title">Review</h1>
        <p className="muted">Each flag shows the exact words the AI found and the page they're on. Confirm the real ones and reject the rest. Your answers raise or lower lead scores.</p>
        <select value={agency} onChange={(e) => setAgency(e.target.value)} aria-label="Filter by agency">
          <option value="">All agencies</option>
          {agencies.filter((a) => a.signal_count > 0).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
      </header>
      {rows === null ? <p className="muted">Loading…</p> : shown.length ? (
        <div className="review-list">
          {shown.map((s) => <SignalCard key={s.id} s={s} agencyName={name(s.agency_id)} onOpenSource={onOpenSource}
                                       onChange={() => { load(); onChange(); }} />)}
        </div>
      ) : <p className="empty">{rows.length ? "No flags waiting for the agencies in your current filter." : "Nothing waiting for review. New flags land here after each scraper run."}</p>}
    </div>
  );
}
