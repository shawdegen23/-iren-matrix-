import { useState } from "react";
import { supabase, SIGNAL_LABEL, MEASURE_LABEL, SCOPE_LABEL, fmtDate, fmtMoney } from "../lib.js";

export default function SignalCard({ s, building, agencyName, onOpenSource, onChange, compact }) {
  const [busy, setBusy] = useState(false);
  const review = async (status) => {
    setBusy(true);
    const { data } = await supabase.auth.getUser();
    await supabase.from("signals").update({ review_status: status, reviewed_by: data.user?.email }).eq("id", s.id);
    setBusy(false);
    onChange?.();
  };
  const d = s.documents;
  const where = [agencyName, building || s.site_text].filter(Boolean).join(", ");
  const when = [s.fiscal_year, s.timing_note].filter(Boolean).join(", ");
  return (
    <article className={`signal t-${s.signal_type} ${s.review_status} scope-${s.project_scope || "unknown"}`}>
      <header>
        <span className="kind">{SIGNAL_LABEL[s.signal_type]}</span>
        {s.measure && <span className="measure">{MEASURE_LABEL[s.measure]}</span>}
        <span className={`scope ${s.project_scope || "unknown"}`}>{SCOPE_LABEL[s.project_scope || "unknown"]}</span>
        {s.amount_usd && <span className="amt">{fmtMoney(s.amount_usd)}</span>}
      </header>
      {where && <p className="where">{where}</p>}
      <blockquote>{s.quote}</blockquote>
      {when && <p className="when">{when}</p>}
      <footer>
        <button className="cite" onClick={() => onOpenSource({ signal: s, document: d })}>
          {d ? `${d.title.length > 56 ? d.title.slice(0, 54) + "…" : d.title}` : "Source"}, p. {s.page_number}
          {d?.meeting_date && <span>{fmtDate(d.meeting_date)}</span>}
        </button>
        {!compact && (s.review_status === "pending" ? (
          <span className="review">
            <button className="ok" disabled={busy} onClick={() => review("confirmed")}>Confirm</button>
            <button className="no" disabled={busy} onClick={() => review("rejected")}>Reject</button>
          </span>
        ) : <span className={`status ${s.review_status}`}>{s.review_status === "confirmed" ? `Confirmed${s.reviewed_by ? ` by ${s.reviewed_by.split("@")[0]}` : ""}` : "Rejected"}</span>)}
      </footer>
      <span className="conf" title={`${Math.round((s.confidence || 0) * 100)}% confidence`} style={{ "--c": s.confidence || 0 }} />
    </article>
  );
}
