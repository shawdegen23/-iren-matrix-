import { FIT, TYPE_LABEL } from "../lib.js";
import Lamps from "./Lamps.jsx";

const VIEWS = [
  { id: "map", label: "Map" },
  { id: "graph", label: "Connections" },
  { id: "buildings", label: "Buildings" },
  { id: "portfolio", label: "Portfolio" },
  { id: "review", label: "Review" },
];

// One continuous rail: navigation, then the filters for the current view. The fuel key is the filter.
export default function Sidebar({ view, setView, pending, filters, setFilters, agencies, shown, onSignOut, email }) {
  const toggle = (key, val) =>
    setFilters((f) => ({ ...f, [key]: f[key].includes(val) ? f[key].filter((x) => x !== val) : [...f[key], val] }));
  const count = (fn) => agencies.filter(fn).length;
  const spatial = true;   // the sidebar filters apply on every page

  return (
    <aside className="rail">
      <div className="brand">
        <svg width="20" height="20" viewBox="0 0 32 32" aria-hidden="true">
          <circle cx="16" cy="16" r="5.5" fill="#F2B84B" />
          <circle cx="16" cy="16" r="11.5" fill="none" stroke="#62AEF7" strokeWidth="2.2" />
        </svg>
        I-REN Matrix
      </div>

      <nav className="nav" aria-label="Views">
        {VIEWS.map((v) => (
          <button key={v.id} className={view === v.id ? "on" : ""} aria-current={view === v.id ? "page" : undefined} onClick={() => setView(v.id)}>
            {v.label}
            {v.id === "review" && pending > 0 && <span className="badge">{pending}</span>}
          </button>
        ))}
      </nav>

      {spatial && (
        <div className="rail-filters">
          <input className="search" type="search" placeholder="Find an agency" aria-label="Find an agency"
                 value={filters.q} onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))} />

          <section>
            <h3>Fuel that counts</h3>
            {Object.entries(FIT).map(([k, v]) => (
              <button key={k} className={`frow ${filters.fit.includes(k) ? "on" : ""} ${filters.fit.length && !filters.fit.includes(k) ? "off" : ""}`}
                      aria-pressed={filters.fit.includes(k)} onClick={() => toggle("fit", k)}>
                <Lamps fit={k} />
                <span>{v.label}</span>
                <em>{count((a) => a.fit === k)}</em>
              </button>
            ))}
          </section>

          <section>
            <h3>Agency type</h3>
            {Object.entries(TYPE_LABEL).map(([k, v]) => (
              <button key={k} className={`frow ${filters.types.includes(k) ? "on" : ""} ${filters.types.length && !filters.types.includes(k) ? "off" : ""}`}
                      aria-pressed={filters.types.includes(k)} onClick={() => toggle("types", k)}>
                <span>{v}</span>
                <em>{count((a) => a.agency_type === k)}</em>
              </button>
            ))}
          </section>

          <section>
            <button className={`frow ${filters.pilotOnly ? "on" : ""}`} aria-pressed={filters.pilotOnly}
                    onClick={() => setFilters((f) => ({ ...f, pilotOnly: !f.pilotOnly }))}>
              <i className="ring" aria-hidden="true" />
              <span>Pilot agencies</span>
              <em>{count((a) => a.is_pilot)}</em>
            </button>
          </section>

          <p className="shown">
            {shown === agencies.length ? `Showing all ${shown}` : `Showing ${shown} of ${agencies.length}`}
            {(filters.q || filters.fit.length || filters.types.length || filters.pilotOnly) &&
              <button className="clear" onClick={() => setFilters({ q: "", types: [], pilotOnly: false, fit: [] })}>Clear</button>}
          </p>
        </div>
      )}

      <footer className="rail-foot">
        <span title={email}>{email}</span>
        <button onClick={onSignOut}>Sign out</button>
      </footer>
    </aside>
  );
}
