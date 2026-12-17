Applied to the Supabase project in this order (migration history is in the project):
1. core_schema               -> 01_core_schema.sql
2. seed agencies             -> 02_seed_agencies.sql
3. pipeline_and_map_support  -> agencies.lat/lng, signals.quote_verified, document_pages.keyword_hits, scrape_runs, agency_summary view
4. building_matching         -> documents.note, buildings.source, match_building() fuzzy matcher
