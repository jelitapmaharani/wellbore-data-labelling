-- 02_clean.sql
-- Step 2 - Transform: turn raw text into typed, corrected data.
-- Rule of thumb used here: never silently change a value. Every correction is
-- first written to clean.dq_log (what, where, before, after), then applied.
-- Expects clean.operator_map to be loaded already (see src/run_pipeline.py).

TRUNCATE clean.wellbore CASCADE;   -- CASCADE also empties labels built on top of it
DELETE FROM clean.dq_log WHERE issue_type <> 'BLANK_ROW_SKIPPED';

-- ---------------------------------------------------------------
-- A. Log the issues
-- ---------------------------------------------------------------

-- A1. Empty strings mean "missing" -> store as NULL
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT r.source_row, r.wellbore_name, c.col, 'EMPTY_STRING_TO_NULL', '', NULL
FROM raw.wellbore r
CROSS JOIN LATERAL (VALUES
    ('well_type', r.well_type), ('operator', r.operator), ('purpose', r.purpose),
    ('status', r.status), ('content', r.content), ('field', r.field),
    ('entered_date', r.entered_date), ('completed_date', r.completed_date),
    ('total_depth_md', r.total_depth_md), ('geodetic_datum', r.geodetic_datum)
) AS c(col, val)
WHERE c.val = '';

-- A2. Placeholder values that really mean "unknown"
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT source_row, wellbore_name, 'purpose', 'PLACEHOLDER_TO_NULL', purpose, NULL
FROM raw.wellbore WHERE purpose = 'NOT AVAILABLE'
UNION ALL
SELECT source_row, wellbore_name, 'content', 'PLACEHOLDER_TO_NULL', content, NULL
FROM raw.wellbore WHERE content = 'NOT AVAILABLE';

-- A3. Coordinates of 0.00 are placeholders (the Norwegian shelf is not at 0 m north).
--     If either coordinate is 0, the whole position is unknown.
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT source_row, wellbore_name, 'utm_northing_m/utm_easting_m/utm_zone',
       'PLACEHOLDER_COORDINATES_TO_NULL',
       utm_northing_m || ' / ' || utm_easting_m || ' / zone ' || utm_zone, NULL
FROM raw.wellbore
WHERE utm_northing_m::numeric = 0 OR utm_easting_m::numeric = 0;

-- A4. UTM zone 0 does not exist; coordinates are kept but the zone is unknown.
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT source_row, wellbore_name, 'utm_zone', 'INVALID_UTM_ZONE_TO_NULL', utm_zone, NULL
FROM raw.wellbore
WHERE utm_zone = '0' AND utm_northing_m::numeric <> 0 AND utm_easting_m::numeric <> 0;

-- A5. Typos in the geodetic datum (60ED50, 61ED50 -> ED50)
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT source_row, wellbore_name, 'geodetic_datum', 'TYPO_FIXED', geodetic_datum, 'ED50'
FROM raw.wellbore
WHERE geodetic_datum ~ '^\d+ED50$';

-- A6. Water depth of 0 m is impossible offshore -> unknown
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT source_row, wellbore_name, 'water_depth', 'ZERO_DEPTH_TO_NULL', water_depth, NULL
FROM raw.wellbore
WHERE water_depth::numeric = 0;

-- A7. Operator names written in different ways (case, "(OLD)" vs "(old)", missing space)
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT r.source_row, r.wellbore_name, 'operator', 'SPELLING_NORMALISED', r.operator, m.operator_normalised
FROM raw.wellbore r
JOIN clean.operator_map m ON m.operator_raw = r.operator
WHERE m.operator_raw <> m.operator_normalised;

-- A8. Kept as-is but flagged: negative eastings (valid maths, wells lie west of
--     the zone's false origin, but worth a second look before mapping).
INSERT INTO clean.dq_log (source_row, wellbore_name, column_name, issue_type, original_value, new_value)
SELECT source_row, wellbore_name, 'utm_easting_m', 'FLAG_NEGATIVE_EASTING', utm_easting_m, utm_easting_m
FROM raw.wellbore
WHERE utm_easting_m::numeric < 0;

-- ---------------------------------------------------------------
-- B. Build the clean table, applying exactly the fixes logged above
-- ---------------------------------------------------------------
INSERT INTO clean.wellbore
SELECT
    r.wellbore_name,
    r.well_name,
    NULLIF(r.well_type, ''),
    NULLIF(r.operator, ''),
    m.operator_normalised,
    m.operator_group,
    NULLIF(NULLIF(r.purpose, ''), 'NOT AVAILABLE'),
    NULLIF(r.status, ''),
    NULLIF(NULLIF(r.content, ''), 'NOT AVAILABLE'),
    NULLIF(r.field, ''),
    (r.discovery_wellbore = 'YES'),
    TO_DATE(NULLIF(r.entered_date, ''), 'DD.MM.YYYY'),
    TO_DATE(NULLIF(r.completed_date, ''), 'DD.MM.YYYY'),
    NULLIF(r.total_depth_md, '')::numeric,
    NULLIF(r.water_depth::numeric, 0),
    r.main_area,
    CASE WHEN bad_xy THEN NULL ELSE r.utm_northing_m::numeric END,
    CASE WHEN bad_xy THEN NULL ELSE r.utm_easting_m::numeric  END,
    CASE WHEN bad_xy OR r.utm_zone = '0' THEN NULL ELSE r.utm_zone::smallint END,
    CASE WHEN r.geodetic_datum ~ '^\d+ED50$' THEN 'ED50' ELSE NULLIF(r.geodetic_datum, '') END,
    r.factpage_url,
    SUBSTRING(r.factpage_url FROM '(\d+)$')::int,     -- NPDID = the number at the end of the URL
    r.source_row
FROM raw.wellbore r
LEFT JOIN clean.operator_map m ON m.operator_raw = r.operator
CROSS JOIN LATERAL (
    SELECT (r.utm_northing_m::numeric = 0 OR r.utm_easting_m::numeric = 0) AS bad_xy
) x;
