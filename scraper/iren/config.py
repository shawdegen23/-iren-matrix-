"""Settings, keyword lists and model choices for the I-REN Matrix scraper."""
import os
import re

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

BUCKET = "source-docs"
USER_AGENT = os.environ.get(
    "SCRAPER_USER_AGENT",
    "I-REN-Matrix research bot (public records; contact: energy coalition I-REN team)",
)
REQUEST_DELAY_S = float(os.environ.get("REQUEST_DELAY_S", "1.0"))  # politeness delay per host
MAX_DOC_MB = 150   # master plans and budget books can be big
# Largest file we keep a copy of in Supabase Storage (its per-file limit is 50 MB by default).
# Bigger files keep their full page text and a link to the agency's original instead.
STORAGE_MAX_MB = float(os.environ.get("STORAGE_MAX_MB", "49"))

# Two-stage AI review: a cheap model reads every keyword hit, a stronger one checks what it flagged.
TRIAGE_MODEL = os.environ.get("TRIAGE_MODEL", "claude-haiku-5-5")
VERIFY_MODEL = os.environ.get("VERIFY_MODEL", "claude-sonnet-5-5")

# Flags below this confidence are dropped (both models tend to report weak maybes at 0.1-0.2).
MIN_CONFIDENCE = float(os.environ.get("MIN_CONFIDENCE", "0.3"))

# USD per million tokens (input, output). Used only for the cost estimate in scrape_runs.
# Check current pricing and override with env vars if these differ.
PRICES = {
    TRIAGE_MODEL: (float(os.environ.get("TRIAGE_PRICE_IN", "1")), float(os.environ.get("TRIAGE_PRICE_OUT", "5"))),
    VERIFY_MODEL: (float(os.environ.get("VERIFY_PRICE_IN", "3")), float(os.environ.get("VERIFY_PRICE_OUT", "15"))),
}

# ---------------------------------------------------------------------------
# Keyword screen. Wide on purpose: the AI does the narrowing, so a missed keyword
# (false negative) costs more than an extra page sent to the cheap model.
# ---------------------------------------------------------------------------
MEASURE_PATTERNS = {
    "hvac": r"\bhvac\b|chiller|boiler|air[- ]handl|rooftop (?:package )?units?|\brtus?\b|heat pumps?|cooling towers?|"
            r"mechanical (?:system|equipment|upgrade)|air[- ]condition|\bvav\b|variable air volume|evaporative cool",
    "lighting": r"\bled\b|lighting (?:retrofit|upgrade|replacement|project)|fluorescent|light fixtures?|"
                r"lamps? and ballasts?|interior lighting|parking (?:lot|structure) lighting",
    "sports_lighting": r"field lighting|ball ?field|sports? lighting|stadium lights?|musco|athletic field|"
                       r"(?:softball|baseball|soccer|football) (?:field )?lights?|park lighting",
    "controls": r"energy management system|\bems\b|building automation|\bbas\b|\bbms\b|controls? (?:upgrade|system|replacement)",
    "pool": r"pool heat|aquatic|natatorium|swimming pool|pool (?:boiler|equipment|renovation)",
    "water_heating": r"water heaters?|domestic hot water|hot water (?:system|boiler)",
    "envelope": r"re-?roof|roof(?:ing)? replacement|window replacement|insulation|cool roof",
    "kitchen": r"commercial kitchen|kitchen equipment|walk-in (?:cooler|freezer)",
    "general": r"energy efficien|energy savings|energy conservation|energy audit|deferred maintenance|"
               r"facility condition assessment|\bfca\b|end of (?:its |their )?useful life|retrofit|"
               r"proposition 39|\bprop 39\b|electrification|\bkwh\b|\btherms?\b|\bnmec\b|\bi-?ren\b|"
               r"energy service company|\besco\b|utility (?:costs|bills|incentive)",
}
PAIN_PATTERN = r"fail(?:ed|ure|ing)|emergency (?:repair|replacement|purchase)|break ?down|inoperable|not (?:functioning|working)|complaints?"

COMPILED_MEASURES = {k: re.compile(v, re.I) for k, v in MEASURE_PATTERNS.items()}
COMPILED_PAIN = re.compile(PAIN_PATTERN, re.I)

# Words that make an agenda item / attachment worth downloading before we have its text.
TITLE_GATE = re.compile(
    "|".join(MEASURE_PATTERNS.values())
    + r"|capital improvement|\bcip\b|facilit|maintenance|construction|renovat|moderniz|budget|master plan|"
      r"bond|measure [a-z]{1,2}\b|purchase order|contract award|change order|design services|solar|energy|"
      r"lighting|park|pool|gym|library|fire station|civic center|hall",
    re.I,
)

# Which fuels a measure saves, used to decide if a building's utility makes it eligible.
MEASURE_FUELS = {
    "hvac": {"electric", "gas"},
    "lighting": {"electric"},
    "sports_lighting": {"electric"},
    "controls": {"electric", "gas"},
    "pool": {"gas", "electric"},
    "water_heating": {"gas"},
    "envelope": {"electric", "gas"},
    "kitchen": {"gas", "electric"},
    "solar_storage": set(),  # generation, not efficiency: not an NMEC/SFL measure
    "other": {"electric", "gas"},
}
