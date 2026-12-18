import { useEffect, useMemo, useState } from "react";
import { supabase, fuelFit } from "./lib.js";
import SignIn from "./components/SignIn.jsx";
import Sidebar from "./components/Sidebar.jsx";
import MapView from "./components/MapView.jsx";
import GraphView from "./components/GraphView.jsx";
import Portfolio from "./components/Portfolio.jsx";
import ReviewQueue from "./components/ReviewQueue.jsx";
import BuildingsView from "./components/BuildingsView.jsx";
import AgencyPanel from "./components/AgencyPanel.jsx";
import SourceViewer from "./components/SourceViewer.jsx";

export default function App() {
  const [session, setSession] = useState(undefined);
  const [view, setView] = useState("map");
  const [agencies, setAgencies] = useState([]);
  const [selected, setSelected] = useState(null);
  const [buildingId, setBuildingId] = useState(null);   // open this building in the agency panel
  const [source, setSource] = useState(null);
  const [filters, setFilters] = useState({ q: "", types: [], pilotOnly: false, fit: [] });
  const [pending, setPending] = useState(0);
  const [loadError, setLoadError] = useState(null);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, []);

  const reload = async () => {
    const { data, error } = await supabase.from("agency_summary").select("*").order("name");
    if (error) return setLoadError(error.message);
    setLoadError(null);
    setAgencies(data.map((a) => ({ ...a, fit: fuelFit(a.electric_utilities, a.gas_utilities) })));
    const { count } = await supabase.from("signals").select("id", { count: "exact", head: true }).eq("review_status", "pending");
    setPending(count || 0);
  };
  useEffect(() => { if (session) reload(); }, [session]);

  const visible = useMemo(() => {
    const q = filters.q.trim().toLowerCase();
    return agencies.filter((a) =>
      (!q || a.name.toLowerCase().includes(q)) &&
      (!filters.types.length || filters.types.includes(a.agency_type)) &&
      (!filters.fit.length || filters.fit.includes(a.fit)) &&
      (!filters.pilotOnly || a.is_pilot));
  }, [agencies, filters]);

  if (session === undefined) return <div className="boot" />;
  if (!session) return <SignIn />;

  const agency = agencies.find((a) => a.id === selected);

  return (
    <div className="shell">
      <Sidebar view={view} setView={setView} pending={pending} filters={filters} setFilters={setFilters}
               agencies={agencies} shown={visible.length} email={session.user.email}
               onSignOut={() => supabase.auth.signOut()} />
      <main className={`stage ${agency ? "with-panel" : ""}`}>
        {loadError && <div className="error-bar">Couldn't load agencies: {loadError}</div>}
        {view === "map" && <MapView agencies={visible} total={agencies.length} selected={selected} onSelect={(id) => { setBuildingId(null); setSelected(id); }} onSelectBuilding={(aid, bid) => { setBuildingId(bid); setSelected(aid); }} />}
        {view === "graph" && <GraphView agencies={visible} selected={selected} onSelect={(id) => { setBuildingId(null); setSelected(id); }}
          onSelectBuilding={(aid, bid) => { setBuildingId(bid); setSelected(aid); }}
          onOpenSignal={(s) => setSource({ signal: s, document: s.documents })} />}
        {view === "portfolio" && <Portfolio agencies={visible} onSelect={setSelected} />}
        {view === "buildings" && <BuildingsView agencies={agencies} visible={visible} onOpen={(aid, bid) => { setBuildingId(bid); setSelected(aid); }} />}
        {view === "review" && <ReviewQueue agencies={agencies} visible={visible} onOpenSource={setSource} onChange={reload} />}
        {agency && <AgencyPanel key={`${agency.id}-${buildingId}`} agency={agency} initialBuildingId={buildingId} onClose={() => { setSelected(null); setBuildingId(null); }} onOpenSource={setSource} onChange={reload} />}
      </main>
      {source && <SourceViewer {...source} onClose={() => setSource(null)} />}
    </div>
  );
}
