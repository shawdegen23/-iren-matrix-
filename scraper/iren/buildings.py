"""Build the building inventory from public statewide data.

Sources
  1. CDE school directory: every active school site for the I-REN school districts (address, coordinates).
  2. CEC Building Energy Benchmarking (public disclosure): buildings 50,000+ sq ft with measured electricity
     and gas use, floor area, year built, ENERGY STAR score. K-12 rows are merged into the matching school;
     other rows are kept only when their name clearly belongs to an I-REN agency.
  3. CEC utility service territories: the real electric and gas utility at each building's location.

Run
  python -m iren.buildings --dry-run          # writes buildings_preview.csv and unmatched_public.csv
  python -m iren.buildings                    # upserts into Supabase (needs SUPABASE_* env vars)
"""
import argparse
import io
import logging
import math
import re
import time

import httpx
import pandas as pd

from .db import DB

log = logging.getLogger("iren.buildings")

# CDE public schools as an ArcGIS feature service (same CDS codes as the CDE directory, plus enrollment).
SCHOOLS_URL = "https://services3.arcgis.com/fdvHcZVgB2QSRNkL/arcgis/rest/services/SchoolSites2526/FeatureServer/0/query"
BENCH_PAGE = "https://www.energy.ca.gov/benchmarking/"
BENCH_MEDIA = "https://www.energy.ca.gov/media/13355"     # 2025 data year page; the .xlsx link is read from it
ARCGIS = "https://services3.arcgis.com/bWPjFyq029ChCGur/arcgis/rest/services"
COUNTIES = ("Riverside", "San Bernardino")

# CDE district name -> agency name in our table
DISTRICTS = {
    "Apple Valley Unified": "Apple Valley USD", "Beaumont Unified": "Beaumont USD",
    "Colton Joint Unified": "Colton Joint USD", "Corona-Norco Unified": "Corona-Norco USD",
    "Desert Sands Unified": "Desert Sands USD", "Hemet Unified": "Hemet USD",
    "Menifee Union": "Menifee Union SD", "Moreno Valley Unified": "Moreno Valley USD",
    "Murrieta Valley Unified": "Murrieta Valley USD", "Temecula Valley Unified": "Temecula Valley USD",
    "Upland Unified": "Upland USD", "Yucaipa-Calimesa Joint Unified": "Yucaipa-Calimesa Joint USD",
}
CHARTERS = {"Provisional Accelerated Learning Academy": "Provisional Accelerated Learning Academy"}

# Benchmarking property types that are never public agency buildings in practice.
PRIVATE_TYPES = re.compile(r"distribution|warehouse|multifamily|self-storage|retail|manufactur|hotel|supermarket|"
                           r"strip mall|wholesale|senior living|dealership|mall|movie|worship|residential care|"
                           r"lifestyle|hospital|medical office|bank|restaurant|data center|courthouse", re.I)
COLLEGES = [
    (r"norco college|riverside city college|moreno valley college|riverside community college|riverside ccd", "Riverside Community College District"),
    (r"mt\.? san jacinto|msjc|^temecula valley campus$|^menifee valley (center|campus)$", "Mt. San Jacinto Community College District"),
    (r"college of the desert", "College of the Desert"),
    (r"cal(ifornia)? state(,)? (university,? )?san bernardino|csusb|csu san bernardino", "CSU San Bernardino"),
    (r"crafton hills|san bernardino valley college|sbccd", "San Bernardino Community College District"),
    (r"barstow (community )?college|^barstow ccd$", "Barstow Community College District"),
    # Riverside County facilities that report under their own names
    (r"\bruhs\b|riverside university health|southwest justice center|^jjbdc$|john j\.? benoit|^rpdc$|robert presley|"
     r"downtown law building|^rustin mental health$|^riverside centre$|^rcit$|larson justice|smith correctional|"
     r"blaisdell|cois byrd", "Riverside County"),
]
JUDICIAL_CODE = re.compile(r"\b[a-z]{3}\d{3}\b")   # Judicial Council court ids like vic001: state, not county


def haversine_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def agency_patterns(agencies):
    """Regex -> agency name, for matching benchmarking property names to agencies."""
    pats = []
    for a in agencies:
        n = a["name"]
        t = a["agency_type"]
        if t == "city":
            c = re.sub(r"\s*\(city\)\s*", "", n, flags=re.I).lower()
            pats.append((rf"\bcity of {re.escape(c)}\b|\b{re.escape(c)} (city hall|civic center|public library|police|fire station|"
                         rf"community center|senior center|aquatic|corporate yard|public works)", n))
        elif t == "county":
            c = n.lower().replace(" county", "")
            pats.append((rf"county of {re.escape(c)}|{re.escape(c)} county(?! (office of education|superintendent|schools))"
                         rf"|^county administrative center", n))
        elif t in ("water", "special_district", "cog", "tribal"):
            pats.append((re.escape(n.lower()), n))
    pats += COLLEGES
    return [(re.compile(p, re.I), n) for p, n in pats]


# ---------------- sources ----------------
def load_cde(http):
    feats, offset = [], 0
    while True:
        d = http.get(SCHOOLS_URL, params={
            "where": "CountyName IN ('Riverside','San Bernardino') AND Status='Active'",
            "outFields": "CDSCode,DistrictName,SchoolName,SchoolType,SchoolLevel,Charter,Virtual,Street,City,Zip,"
                         "Latitude,Longitude,EnrollTotal,StaffTotal",
            "returnGeometry": "false", "resultOffset": offset, "resultRecordCount": 1000, "f": "json"}).json()
        batch = [f["attributes"] for f in d.get("features", [])]
        feats += batch
        if not d.get("exceededTransferLimit") and len(batch) < 1000:
            break
        offset += len(batch)
    rows = []
    for x in feats:
        agency = DISTRICTS.get(x["DistrictName"]) if x.get("Charter") != "Y" else None
        agency = agency or next((v for k, v in CHARTERS.items() if k.lower() in str(x["SchoolName"]).lower()), None)
        if not agency or x.get("Virtual") == "F" or not x.get("Latitude"):
            continue
        enroll = x.get("EnrollTotal")
        rows.append({
            "external_id": f"cde:{x['CDSCode']}", "agency": agency, "name": x["SchoolName"].strip(),
            "site_kind": "campus", "building_type": f"school ({(x.get('SchoolLevel') or x.get('SchoolType') or '').lower()})",
            "address": f"{x['Street']}, {x['City']}, CA {str(x['Zip'])[:5]}", "lat": float(x["Latitude"]),
            "lng": float(x["Longitude"]), "four_walls": True, "source": "cde", "data_confidence": "medium",
            "benchmarked": False,
            "notes": f"Enrollment {enroll} (CDE 2025-26)." if enroll else None,
        })
    log.info("Schools: %d active sites in the two counties, %d for I-REN districts", len(feats), len(rows))
    return rows


def load_benchmarking(http):
    page = http.get(BENCH_MEDIA).text
    m = re.search(r'href="([^"]+\.xlsx)"', page)
    if not m:
        raise RuntimeError("Benchmarking download link not found on " + BENCH_MEDIA)
    url = "https://www.energy.ca.gov" + m.group(1) if m.group(1).startswith("/") else m.group(1)
    df = pd.read_excel(io.BytesIO(http.get(url).content), header=2)
    df.columns = [c.strip() for c in df.columns]
    df = df[df["County from Geocoding"].astype(str).str.contains("|".join(COUNTIES), case=False, na=False)]
    year = int(str(df["Year Ending"].dropna().iloc[0])[:4]) if len(df) else None
    log.info("Benchmarking: %d buildings in Riverside/San Bernardino counties (%s)", len(df), year)
    return df, year


def bench_fields(x, year):
    num = lambda v: None if pd.isna(v) else float(v)
    elec = num(x.get("Electricity Use - Grid Purchase (kBtu)"))
    gas = num(x.get("Natural Gas Use (kBtu)"))
    yb = num(x.get("Year Built"))
    es = num(x.get("ENERGY STAR Score"))
    return {
        "sq_ft": int(x["Property GFA - Calculated (Buildings) (ft²)"]) if not pd.isna(x["Property GFA - Calculated (Buildings) (ft²)"]) else None,
        "year_built": int(yb) if yb and 1800 < yb < 2100 else None,
        "est_eui_kbtu_sf": num(x.get("Weather Normalized Site EUI (kBtu/ft²)")),
        "est_source": f"Measured: CEC benchmarking {year}",
        "annual_kwh": round(elec / 3.412) if elec else None,
        "annual_therms": round(gas / 100) if gas else None,
        "energy_star_score": int(es) if es else None,
        "benchmark_year": year, "benchmarked": True, "data_confidence": "high",
    }


def merge(cde_rows, bench, year, agencies):
    pats = agency_patterns(agencies)
    by_id = {r["external_id"]: r for r in cde_rows}
    out, unmatched = list(cde_rows), []
    ptype = "Primary Property Type - Portfolio Manager-Calculated"
    for _, x in bench.iterrows():
        name = str(x["Property Name"]).strip()
        t = str(x[ptype])
        lat, lng = x.get("Latitude"), x.get("Longitude")
        if pd.isna(lat) or pd.isna(lng):
            continue
        fields = bench_fields(x, year)
        if t == "K-12 School":
            best = min(cde_rows, key=lambda r: haversine_m((lat, lng), (r["lat"], r["lng"])), default=None)
            if best and haversine_m((lat, lng), (best["lat"], best["lng"])) < 350:
                by_id[best["external_id"]].update(fields)
                by_id[best["external_id"]]["benchmark_name"] = name
            continue
        if PRIVATE_TYPES.search(t) or JUDICIAL_CODE.search(name.lower()):
            continue
        agency = next((n for rx, n in pats if rx.search(name)), None)
        if not agency:
            if re.search(r"public services|education|college|police|fire|library|office|utility|recreation|social|"
                         r"prison|incarceration|parking|stadium|pool|fitness", t, re.I):
                unmatched.append({"name": name, "type": t, "city": x["City"], "sq_ft": fields["sq_ft"], "lat": lat, "lng": lng})
            continue
        out.append({"external_id": f"espm:{int(x['Portfolio Manager Property ID'])}", "agency": agency, "name": name.title(),
                    "site_kind": "building", "building_type": t.lower(), "address": f"{str(x['Address 1']).title()}, {str(x['City']).title()}, CA",
                    "lat": float(lat), "lng": float(lng), "four_walls": True, "source": "benchmarking", **fields})
    log.info("Merged: %d buildings (%d with measured energy); %d public-looking buildings not matched to an agency",
             len(out), sum(1 for r in out if r.get("benchmarked")), len(unmatched))
    return out, unmatched


# ---------------- utilities ----------------
ELEC = {"Southern California Edison": "SCE", "City of Riverside": "RPU", "Imperial Irrigation District": "IID",
        "Moreno Valley Utility": "MVU", "Colton Electric Utility Department": "Colton Electric",
        "City of Banning Electric Department": "Banning Electric",
        "Bear Valley Electric Service": "Bear Valley Electric", "City of Colton": "Colton Electric",
        "City of Banning": "Banning Electric", "City of Moreno Valley": "MVU", "City of Corona": "Corona DWP",
        "Rancho Cucamonga Municipal Utility": "RCMU", "City of Victorville": "MVUS"}
GAS = {"SCG": "SoCalGas", "SWGAS": "Southwest Gas"}


def lookup_utilities(http, rows):
    cache = {}
    for r in rows:
        key = (round(r["lat"], 4), round(r["lng"], 4))
        if key not in cache:
            q = {"geometry": f"{r['lng']},{r['lat']}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                 "spatialRel": "esriSpatialRelIntersects", "returnGeometry": "false", "f": "json"}
            e = http.get(f"{ARCGIS}/ElectricLoadServingEntities_IOU_POU/FeatureServer/0/query", params={**q, "outFields": "Utility"}).json()
            g = http.get(f"{ARCGIS}/Natural_Gas_Service_Area/FeatureServer/0/query", params={**q, "outFields": "ABR,SERVICE"}).json()
            eu = [f["attributes"]["Utility"] for f in e.get("features", []) if "Metropolitan Water" not in f["attributes"]["Utility"]]
            # Prefer a municipal utility over SCE where both polygons overlap (munis sit inside SCE's outer boundary).
            eu.sort(key=lambda u: u == "Southern California Edison")
            gu = [f["attributes"]["ABR"] for f in g.get("features", [])]
            cache[key] = (ELEC.get(eu[0], eu[0]) if eu else None, GAS.get(gu[0], gu[0]) if gu else None)
            time.sleep(0.1)
        r["electric_utility"], r["gas_utility"] = cache[key]
        r["utility_checked_at"] = pd.Timestamp.utcnow().isoformat()
    log.info("Utilities: %d locations looked up", len(cache))


# ---------------- main ----------------
class Http:
    def __init__(self):
        self.c = httpx.Client(timeout=180, follow_redirects=True,
                              headers={"User-Agent": "I-REN-Matrix research bot (public records)"})

    def get(self, url, **kw):
        r = self.c.get(url, **kw)
        r.raise_for_status()
        return r


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--agencies-csv", help="(dry run) CSV of agencies with name,agency_type; default: read from Supabase")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    http = Http()
    db = None if a.dry_run else DB()
    agencies = (pd.read_csv(a.agencies_csv).to_dict("records") if a.agencies_csv
                else db.select("agencies", {"select": "id,name,agency_type", "limit": 1000}))
    ids = {x["name"]: x.get("id") for x in agencies}

    cde = load_cde(http)
    bench, year = load_benchmarking(http)
    rows, unmatched = merge(cde, bench, year, agencies)
    lookup_utilities(http, rows)

    if a.dry_run:
        pd.DataFrame(rows).to_csv("buildings_preview.csv", index=False)
        pd.DataFrame(unmatched).to_csv("unmatched_public.csv", index=False)
        log.info("Wrote buildings_preview.csv and unmatched_public.csv")
        return 0
    cols = {"external_id", "name", "notes", "site_kind", "building_type", "address", "lat", "lng", "sq_ft", "year_built",
            "electric_utility", "gas_utility", "four_walls", "est_eui_kbtu_sf", "est_source", "benchmarked",
            "data_confidence", "source", "annual_kwh", "annual_therms", "energy_star_score", "benchmark_year",
            "utility_checked_at"}
    payload = []
    for r in rows:
        if not ids.get(r["agency"]):
            continue
        p = {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in r.items() if k in cols}
        if r.get("benchmark_name"):
            p["notes"] = " ".join(filter(None, [p.get("notes"), f"Benchmarked as '{r['benchmark_name']}'."]))
        payload.append({**p, "agency_id": ids[r["agency"]]})
    # PostgREST bulk upsert needs every row to carry the same keys.
    keys = set().union(*(p.keys() for p in payload))
    payload = [{k: p.get(k) for k in keys} for p in payload]
    for i in range(0, len(payload), 200):
        db.insert("buildings", payload[i:i + 200], on_conflict="external_id", returning=False)
    log.info("Upserted %d buildings", len(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
