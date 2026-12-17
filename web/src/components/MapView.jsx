import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import { supabase, FIT, TYPE_LABEL } from "../lib.js";

// CARTO Dark Matter without labels: free, no key. We add our own quiet town names.
const STYLE = "https://basemaps.cartocdn.com/gl/dark-matter-nolabels-gl-style/style.json";
const LABELS = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
const INK = "#0D1726";

const fitColor = ["match", ["get", "fit"], "both", FIT.both.color, "electric", FIT.electric.color,
                  "gas", FIT.gas.color, FIT.none.color];
const weight = ["+", 1, ["min", 6, ["+", ["get", "open_leads"], ["/", ["get", "signal_count"], 4]]]];

function toGeo(agencies) {
  return {
    type: "FeatureCollection",
    features: agencies.filter((a) => a.lat).map((a) => ({
      type: "Feature", id: a.id,
      geometry: { type: "Point", coordinates: [a.lng, a.lat] },
      properties: { id: a.id, name: a.name, type: a.agency_type, fit: a.fit, pilot: a.is_pilot,
                    open_leads: a.open_leads || 0, signal_count: a.signal_count || 0 },
    })),
  };
}

// Everything outside the two service counties gets a dark veil, so the territory reads as lit.
function veil(counties) {
  const holes = [];
  for (const f of counties.features.filter((f) => f.properties.role === "service")) {
    const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
    polys.forEach((p) => holes.push(p[0]));
  }
  return { type: "Feature", geometry: { type: "Polygon",
    coordinates: [[[-130, 20], [-100, 20], [-100, 45], [-130, 45], [-130, 20]], ...holes] } };
}

// California county outlines (public, Code for Germany). Keep the two service counties and their neighbours.
const COUNTIES_URL = "https://raw.githubusercontent.com/codeforgermany/click_that_hood/main/public/data/california-counties.geojson";
const SERVICE = ["Riverside", "San Bernardino"];
async function loadCounties() {
  try {
    const all = await (await fetch(COUNTIES_URL)).json();
    return { type: "FeatureCollection", features: all.features
      .filter((f) => SERVICE.includes(f.properties.name))
      .map((f) => ({ ...f, properties: { name: f.properties.name, role: "service" } })) };
  } catch {
    return { type: "FeatureCollection", features: [] };
  }
}

const lamps = (fit) =>
  `<span class="lamps"><i class="e ${fit === "both" || fit === "electric" ? "on" : ""}"></i><i class="g ${fit === "both" || fit === "gas" ? "on" : ""}"></i></span>`;

export default function MapView({ agencies, total: totalCount, selected, onSelect, onSelectBuilding }) {
  const box = useRef(null);
  const map = useRef(null);
  const ready = useRef(false);
  const latest = useRef(agencies);
  latest.current = agencies;
  const selRef = useRef(selected);
  selRef.current = selected;
  const prev = useRef(null);

  const buildings = useRef([]);
  const total = useRef(0);
  total.current = totalCount || 0;

  // Buildings follow the same filters as agencies. When the filter narrows things down,
  // zoom to what's left (the agencies plus their buildings).
  const applyFilter = (list, fly) => {
    const m = map.current;
    const ids = list.map((a) => a.id);
    const filtered = list.length < total.current;
    const f = filtered ? ["in", ["get", "agency_id"], ["literal", ids]] : null;
    ["bldg", "bldg-names"].forEach((l) => m.getLayer(l) && m.setFilter(l, f));
    if (!fly || !filtered || !list.length || list.length > 25) return;
    const pts = [...list.filter((a) => a.lat).map((a) => [a.lng, a.lat]),
                 ...buildings.current.filter((b) => ids.includes(b.agency_id)).map((b) => [b.lng, b.lat])];
    if (!pts.length) return;
    const b = new maplibregl.LngLatBounds();
    pts.forEach((p) => b.extend(p));
    m.fitBounds(b, { padding: { top: 90, bottom: 90, left: 90, right: selRef.current ? 500 : 90 }, maxZoom: 13, duration: 900 });
  };

  const focus = (id, instant) => {
    const m = map.current;
    if (prev.current != null) m.setFeatureState({ source: "agencies", id: prev.current }, { selected: false });
    const a = latest.current.find((x) => x.id === id);
    m.getSource("selected")?.setData({ type: "FeatureCollection", features: a ? [{ type: "Feature", geometry: { type: "Point", coordinates: [a.lng, a.lat] } }] : [] });
    if (a) {
      m.setFeatureState({ source: "agencies", id }, { selected: true });
      m.flyTo({ center: [a.lng, a.lat], zoom: Math.max(m.getZoom(), 9.6), padding: { right: 460 }, duration: instant ? 0 : 1100, essential: true });
    }
    prev.current = id;
  };

  useEffect(() => {
    const m = new maplibregl.Map({
      container: box.current, style: STYLE, center: [-116.6, 34.0], zoom: 7.3,
      minZoom: 6, maxZoom: 15, attributionControl: { compact: true }, fadeDuration: 0,
    });
    map.current = m;
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");

    m.on("load", async () => {
      for (const layer of m.getStyle().layers) {
        if (layer.id === "background") m.setPaintProperty(layer.id, "background-color", INK);
        // Flatten land cover, parks and buildings into the base colour so the map reads as one surface.
        if (layer.type === "fill" && !/water/.test(layer.id)) m.setLayoutProperty(layer.id, "visibility", "none");
        if (layer.type === "fill" && /water/.test(layer.id)) m.setPaintProperty(layer.id, "fill-color", "#0A1320");
        if (layer.type === "line" && /road|bridge|tunnel|rail/.test(layer.id)) m.setPaintProperty(layer.id, "line-opacity", 0.3);
      }
      const counties = await loadCounties();
      m.addSource("veil", { type: "geojson", data: veil(counties) });
      m.addLayer({ id: "veil", type: "fill", source: "veil", paint: { "fill-color": "#060B14", "fill-opacity": 0.62 } });
      m.addSource("counties", { type: "geojson", data: counties });
      m.addLayer({ id: "county-edge-glow", type: "line", source: "counties", filter: ["==", ["get", "role"], "service"],
                   paint: { "line-color": "#62AEF7", "line-width": 6, "line-blur": 6, "line-opacity": 0.12 } });
      m.addLayer({ id: "county-edge", type: "line", source: "counties", filter: ["==", ["get", "role"], "service"],
                   paint: { "line-color": "#4A6796", "line-width": 1.1 } });

      try {
        const labelStyle = await (await fetch(LABELS)).json();
        labelStyle.layers.filter((l) => /^place_city/.test(l.id)).forEach((l) => {
          m.addLayer({ ...l, id: `lbl-${l.id}`, paint: { "text-color": "#56678A", "text-halo-color": INK, "text-halo-width": 1.2 } });
        });
      } catch { /* town names are optional */ }

      m.addSource("agencies", { type: "geojson", data: toGeo(latest.current) });
      m.addSource("selected", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "glow", type: "circle", source: "agencies", paint: {
        "circle-color": fitColor, "circle-blur": 1,
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, ["*", 12, weight], 11, ["*", 26, weight]],
        "circle-opacity": 0.5,
      } });
      m.addLayer({ id: "core", type: "circle", source: "agencies", paint: {
        "circle-color": fitColor,
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, 2.8, 11, 6],
        "circle-stroke-color": INK, "circle-stroke-width": 1,
      } });
      m.addLayer({ id: "pilot-ring", type: "circle", source: "agencies", filter: ["==", ["get", "pilot"], true], paint: {
        "circle-color": "transparent", "circle-stroke-color": "rgba(232,238,247,.75)", "circle-stroke-width": 1,
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, 5.5, 11, 10.5],
      } });
      m.addLayer({ id: "selected-ring", type: "circle", source: "selected", paint: {
        "circle-color": "transparent", "circle-stroke-color": "#FFFFFF", "circle-stroke-width": 1.6,
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, 9, 11, 15],
      } });
      m.addLayer({ id: "names", type: "symbol", source: "agencies", minzoom: 9.2, layout: {
        "text-field": ["get", "name"], "text-size": 11.5, "text-offset": [0, 1.15], "text-anchor": "top",
        "text-font": ["Montserrat Regular", "Open Sans Regular"], "text-max-width": 10,
      }, paint: { "text-color": "#C3CEE0", "text-halo-color": INK, "text-halo-width": 1.4 } });

      // Buildings: small dots from zoom 9.5, coloured by which fuels count at that address, sized by energy use.
      const { data: bl } = await supabase.from("buildings").select("id,agency_id,name,lat,lng,electric_eligible,gas_eligible,est_eui_kbtu_sf").not("lat", "is", null).limit(5000);
      buildings.current = bl || [];
      m.addSource("buildings", { type: "geojson", data: { type: "FeatureCollection", features: (bl || []).map((b) => ({
        type: "Feature", geometry: { type: "Point", coordinates: [b.lng, b.lat] },
        properties: { id: b.id, agency_id: b.agency_id, name: b.name, eui: b.est_eui_kbtu_sf || 0,
                      fit: b.electric_eligible && b.gas_eligible ? "both" : b.electric_eligible ? "electric" : b.gas_eligible ? "gas" : "none" } })) } });
      m.addLayer({ id: "bldg", type: "circle", source: "buildings", minzoom: 9.5, paint: {
        "circle-color": fitColor, "circle-opacity": 0.85,
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9.5, 2.2, 14, ["+", 4, ["min", 6, ["/", ["get", "eui"], 25]]]],
        "circle-stroke-color": INK, "circle-stroke-width": 0.8,
      } }, "glow");
      m.addLayer({ id: "bldg-names", type: "symbol", source: "buildings", minzoom: 12.5, layout: {
        "text-field": ["get", "name"], "text-size": 10.5, "text-offset": [0, 0.9], "text-anchor": "top",
        "text-font": ["Montserrat Regular", "Open Sans Regular"], "text-max-width": 9,
      }, paint: { "text-color": "#9FB0C9", "text-halo-color": INK, "text-halo-width": 1.2 } });
      m.on("click", "bldg", (e) => onSelectBuilding?.(e.features[0].properties.agency_id, e.features[0].properties.id));
      m.on("mouseenter", "bldg", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "bldg", () => (m.getCanvas().style.cursor = ""));

      const pop = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12, className: "tip" });
      m.on("mousemove", "core", (e) => {
        const p = e.features[0].properties;
        m.getCanvas().style.cursor = "pointer";
        pop.setLngLat(e.features[0].geometry.coordinates)
           .setHTML(`<b>${p.name.replace(/</g, "&lt;")}</b><span>${TYPE_LABEL[p.type]}</span>${lamps(p.fit)}`).addTo(m);
      });
      m.on("mouseleave", "core", () => { m.getCanvas().style.cursor = ""; pop.remove(); });
      m.on("click", "core", (e) => onSelect(e.features[0].properties.id));
      m.on("click", (e) => { if (!m.queryRenderedFeatures(e.point, { layers: ["core", "bldg"] }).length) onSelect(null); });

      ready.current = true;
      applyFilter(latest.current, false);
      const pts = latest.current.filter((a) => a.lat);
      if (pts.length) {
        const b = new maplibregl.LngLatBounds();
        pts.forEach((a) => b.extend([a.lng, a.lat]));
        m.fitBounds(b, { padding: { top: 70, bottom: 70, left: 70, right: 70 }, duration: 0 });
      }
      if (selRef.current != null) focus(selRef.current, true);
    });
    return () => m.remove();
  }, []);

  useEffect(() => {
    if (!ready.current) return;
    map.current.getSource("agencies")?.setData(toGeo(agencies));
    applyFilter(agencies, true);
  }, [agencies]);
  useEffect(() => { if (map.current && ready.current) focus(selected); }, [selected]);

  return <div ref={box} className="map" />;
}
