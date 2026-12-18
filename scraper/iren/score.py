"""Turn signals into scored leads, one per building and program.

Score (0-100) = signal points x utility fit. Points come from the five signals plus a champion bonus;
a recent completed upgrade of the same kind subtracts. Fit is 1.0 when the building's utility makes
the measure's fuel eligible, 0.6 when the utility is not yet known, and 0 when no fuel counts.
"""
from datetime import date

from . import config

SCOPE_WEIGHT = {"replacement": 1.0, "unknown": 0.6, "repair": 0.5, "study": 0.5, "new_construction": 0.0}
POINTS = {"budgeted": 30, "pain": 20, "timing": 15, "old_equipment": 15, "deferred": 10, "champion": 5}


def eligible_fuels(b: dict) -> set:
    out = set()
    if b.get("electric_eligible"):
        out.add("electric")
    if b.get("gas_eligible"):
        out.add("gas")
    return out


def fit_factor(b: dict, measures: set) -> float:
    if not b.get("electric_utility") and not b.get("gas_utility"):
        return 0.6
    need = set().union(*(config.MEASURE_FUELS.get(m, set()) for m in measures)) if measures else {"electric", "gas"}
    return 1.0 if need & eligible_fuels(b) else 0.0


def score_building(b: dict, sigs: list[dict], today: date = None) -> dict:
    today = today or date.today()
    # Only replacements/retrofits of existing equipment count. New construction is ignored; repairs,
    # studies and unclear items count at a discount until someone confirms them.
    live = [s for s in sigs if s["review_status"] != "rejected" and s.get("measure") != "solar_storage"
            and s.get("project_scope") != "new_construction"]
    if not live:
        return None
    by_type = {}
    for s in live:
        w = float(s.get("confidence") or 0.5) * (1.3 if s["review_status"] == "confirmed" else 1.0)
        if s["review_status"] != "confirmed":
            w *= SCOPE_WEIGHT.get(s.get("project_scope") or "unknown", 0.6)
        by_type[s["signal_type"]] = max(by_type.get(s["signal_type"], 0), min(w, 1.0))
    breakdown = {t: round(POINTS[t] * by_type.get(t, 0), 1) for t in POINTS}
    if b.get("year_built") and b["year_built"] < 2000 and breakdown["old_equipment"] < 10:
        breakdown["old_equipment"] = 10.0
    if "completed_upgrade" in by_type:
        breakdown["recent_upgrade"] = -25.0 * by_type["completed_upgrade"]
    measures = {s["measure"] for s in live if s.get("measure")}
    program = "sports_lighting" if measures == {"sports_lighting"} or b.get("site_kind") == "sports_field" else "nmec"
    fit = fit_factor(b, measures)
    if program == "nmec" and b.get("four_walls") is False:
        fit = 0.0
    breakdown["utility_fit"] = fit
    raw = sum(v for k, v in breakdown.items() if k != "utility_fit")
    return {"program": program, "score": round(max(0, min(100, raw * fit)), 1),
            "score_breakdown": breakdown, "eligible_fuels": sorted(eligible_fuels(b)), "measures": sorted(measures)}


def score_agency(db, agency_id: int):
    buildings = db.select("buildings", {"select": "*", "agency_id": f"eq.{agency_id}", "limit": 10000})
    sigs = db.select("signals", {"select": "id,building_id,signal_type,measure,confidence,review_status,project_scope",
                                 "agency_id": f"eq.{agency_id}", "building_id": "not.is.null", "limit": 50000})
    existing = {(l["building_id"], l["program"]): l for l in
                db.select("leads", {"select": "id,building_id,program", "agency_id": f"eq.{agency_id}", "limit": 10000})}
    n = 0
    for b in buildings:
        res = score_building(b, [s for s in sigs if s["building_id"] == b["id"]])
        if not res:
            # Nothing qualifying left (e.g. only new construction): zero out any old lead, keep its history.
            for (bid, _prog), lead in existing.items():
                if bid == b["id"]:
                    db.update("leads", {"id": lead["id"]}, {"score": 0, "score_breakdown": {"note": "no replacement signals"}})
            continue
        key = (b["id"], res["program"])
        vals = {"score": res["score"], "score_breakdown": res["score_breakdown"], "eligible_fuels": res["eligible_fuels"]}
        if key in existing:
            db.update("leads", {"id": existing[key]["id"]}, vals)   # keep status/owner set by the team
        else:
            title = f"{b['name']}: {', '.join(res['measures']) or 'energy project'}"
            db.insert("leads", {"agency_id": agency_id, "building_id": b["id"], "program": res["program"],
                                "title": title[:200], **vals}, returning=False)
        n += 1
    return n
