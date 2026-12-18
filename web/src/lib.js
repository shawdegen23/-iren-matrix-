import { createClient } from "@supabase/supabase-js";

// Public values (safe in the browser; data is protected by sign-in and row-level security).
const SB_URL = import.meta.env.VITE_SUPABASE_URL || "https://bgvbsjjpapsvkvlweecc.supabase.co";
const SB_KEY = import.meta.env.VITE_SUPABASE_KEY || "sb_publishable_naHSYukG5Fq8YTAvXLJBVQ_NMxZmOVD";
export const supabase = createClient(SB_URL, SB_KEY);

// Which fuels count for I-REN: SCE electric, SoCalGas gas.
export function fuelFit(electricList = [], gasList = []) {
  const e = electricList.includes("SCE");
  const g = gasList.includes("SoCalGas");
  if (e && g) return "both";
  if (e) return "electric";
  if (g) return "gas";
  return "none";
}

export const FIT = {
  both: { color: "#EFE7D4", label: "Electric and gas count" },
  electric: { color: "#F2B84B", label: "Electric only (SCE)" },
  gas: { color: "#62AEF7", label: "Gas only (SoCalGas)" },
  none: { color: "#5F6C85", label: "Neither fuel counts" },
};

export const TYPE_LABEL = {
  county: "County", city: "City", k12: "School district", college: "College",
  water: "Water district", special_district: "Special district", tribal: "Tribal nation", cog: "Council of governments",
};

export const SIGNAL_LABEL = {
  budgeted: "Money set aside", pain: "Equipment trouble", timing: "Planned window",
  old_equipment: "Old equipment", completed_upgrade: "Already upgraded", deferred: "Deferred",
  champion: "Champion", other: "Other",
};

export const SCOPE_LABEL = {
  replacement: "Replacement", new_construction: "New construction · doesn't count",
  repair: "Repair only", study: "Study or plan", unknown: "Scope unclear",
};

export const MEASURE_LABEL = {
  hvac: "HVAC", lighting: "Lighting", sports_lighting: "Sports field lighting", controls: "Controls",
  pool: "Pool", water_heating: "Water heating", envelope: "Envelope", kitchen: "Kitchen",
  solar_storage: "Solar / storage", other: "Other",
};

export const fmtDate = (d) =>
  d ? new Date(d + (d.length === 10 ? "T12:00:00" : "")).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "Undated";

export const fmtMoney = (n) =>
  n == null ? null : n >= 1e6 ? `$${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `$${Math.round(n / 1e3)}k` : `$${n}`;

export async function signedUrl(path) {
  const { data, error } = await supabase.storage.from("source-docs").createSignedUrl(path, 3600);
  if (error) throw error;
  return data.signedUrl;
}
