"""Connect signals to buildings, and signals to each other over time (the 'brain' links)."""
import re

# Only skip names that are generic on their own ("County facilities", "Various sites"), not real
# places that happen to start with those words ("County Farm Central Plant").
GENERIC = re.compile(r"^(various|multiple|all|countywide|citywide|districtwide)\b|"
                     r"^(the )?(county|city|district|college|school)( (facilities|buildings|sites|wide))?$|^n/?a$", re.I)
MATCH_THRESHOLD = 0.6   # 0.45 merged "Norco College F2 Central Plant" into "Central Plant F-1"


def match_buildings(db, agency_id: int, create_stubs=True):
    """Attach unmatched signals to a building by fuzzy name match. If no building is close
    enough, create a stub building (source='documents') so the map grows from the documents."""
    sigs = db.select("signals", {"select": "id,site_text", "agency_id": f"eq.{agency_id}",
                                 "building_id": "is.null", "site_text": "not.is.null", "limit": 10000})
    made = 0
    for s in sigs:
        site = (s["site_text"] or "").strip()
        if len(site) < 4 or GENERIC.search(site):
            continue
        bid = db.rpc("match_building", {"p_agency_id": agency_id, "p_site_text": site, "p_threshold": MATCH_THRESHOLD})
        if not bid and create_stubs:
            row = db.insert("buildings", {"agency_id": agency_id, "name": site[:200], "source": "documents",
                                          "data_confidence": "low",
                                          "notes": "Created from a document mention; location and details unknown."})
            bid = row[0]["id"]
            made += 1
        if bid:
            db.update("signals", {"id": s["id"]}, {"building_id": bid})
    return made


def link_over_time(db, agency_id: int):
    """For each building + measure, link each signal to the next later one ('follows_up'),
    e.g. a 2019 CIP line -> 2022 minutes deferring it -> 2024 contract award."""
    sigs = db.select("signals", {"select": "id,building_id,measure,created_at,document_id,"
                                           "documents(meeting_date)",
                                 "agency_id": f"eq.{agency_id}", "building_id": "not.is.null",
                                 "review_status": "neq.rejected", "limit": 20000})
    groups = {}
    for s in sigs:
        d = (s.get("documents") or {}).get("meeting_date") or s["created_at"][:10]
        groups.setdefault((s["building_id"], s["measure"]), []).append((d, s["id"]))
    links = []
    for items in groups.values():
        items.sort()
        for (d1, a), (d2, b) in zip(items, items[1:]):
            links.append({"from_type": "signal", "from_id": a, "to_type": "signal", "to_id": b,
                          "relation": "follows_up"})
    for i in range(0, len(links), 500):
        db.insert("links", links[i:i + 500], on_conflict="from_type,from_id,to_type,to_id,relation",
                  ignore_duplicates=True, returning=False)
    return len(links)
