-- 01_schema.sql
-- Creates three schemas that mirror the stages of the pipeline:
--   raw   : the CSV exactly as delivered (every column is TEXT, nothing fixed)
--   clean : typed, corrected data + a log of every correction
--   label : the label taxonomy and the labels assigned to each wellbore
-- Running this file again drops and rebuilds everything, so the pipeline is repeatable.

DROP SCHEMA IF EXISTS label CASCADE;
DROP SCHEMA IF EXISTS clean CASCADE;
DROP SCHEMA IF EXISTS raw   CASCADE;

CREATE SCHEMA raw;
CREATE SCHEMA clean;
CREATE SCHEMA label;

-- ---------- RAW ----------
CREATE TABLE raw.wellbore (
    source_row          INTEGER PRIMARY KEY,   -- line number in the CSV, for traceability
    wellbore_name       TEXT,
    well_name           TEXT,
    well_type           TEXT,
    operator            TEXT,
    purpose             TEXT,
    status              TEXT,
    content             TEXT,
    field               TEXT,
    discovery_wellbore  TEXT,
    entered_date        TEXT,
    completed_date      TEXT,
    total_depth_md      TEXT,
    water_depth         TEXT,
    main_area           TEXT,
    utm_northing_m      TEXT,
    utm_easting_m       TEXT,
    utm_zone            TEXT,
    geodetic_datum      TEXT,
    factpage_url        TEXT
);

-- ---------- CLEAN ----------
-- Lookup: maps each raw operator name to a normalised name and a company group.
CREATE TABLE clean.operator_map (
    operator_raw        TEXT PRIMARY KEY,
    operator_normalised TEXT NOT NULL,
    operator_group      TEXT NOT NULL
);

CREATE TABLE clean.wellbore (
    wellbore_name       TEXT PRIMARY KEY,
    well_name           TEXT NOT NULL,
    well_type           TEXT,
    operator_raw        TEXT,
    operator_normalised TEXT,
    operator_group      TEXT,
    purpose             TEXT,
    status              TEXT,
    content             TEXT,
    field               TEXT,
    is_discovery        BOOLEAN,
    entered_date        DATE,
    completed_date      DATE,
    total_depth_md_m    NUMERIC(8,1),
    water_depth_m       NUMERIC(7,1),
    main_area           TEXT,
    utm_northing_m      NUMERIC(12,2),
    utm_easting_m       NUMERIC(12,2),
    utm_zone            SMALLINT,
    geodetic_datum      TEXT,
    factpage_url        TEXT,
    npdid_wellbore      INTEGER UNIQUE,      -- Sodir's numeric id, taken from the end of factpage_url
    source_row          INTEGER NOT NULL
);

-- Every correction made during cleaning is written here, one row per changed value.
CREATE TABLE clean.dq_log (
    log_id          SERIAL PRIMARY KEY,
    source_row      INTEGER,
    wellbore_name   TEXT,
    column_name     TEXT NOT NULL,
    issue_type      TEXT NOT NULL,
    original_value  TEXT,
    new_value       TEXT,
    logged_at       TIMESTAMPTZ DEFAULT now()
);

-- Documents listed in the Sodir "wellbore documents" Excel export (src/extract_documents_excel.py)
CREATE TABLE clean.document (
    document_url        TEXT PRIMARY KEY,
    wellbore_name       TEXT,
    npdid_wellbore      INTEGER,
    publisher_category  TEXT,            -- Sodir's own coarse "Document type"
    document_name       TEXT NOT NULL,
    document_format     TEXT,
    size_kb             NUMERIC(12,1),   -- Sodir labels this column MB, but the values are KB
    date_updated        DATE,
    in_wellbore_table   BOOLEAN          -- can we link it to clean.wellbore?
);

-- Text extracted from PDF files (src/extract_pdfs.py)
CREATE TABLE clean.pdf_extract (
    file_name           TEXT PRIMARY KEY,
    npdid_wellbore      INTEGER,
    expected_wellbore   TEXT,
    pages               INTEGER,
    chars_extracted     INTEGER,
    needs_ocr           BOOLEAN,         -- almost no text = scanned image
    wellbore_found      BOOLEAN,         -- does the expected wellbore name appear in the text?
    label_from_name     TEXT,
    label_from_text     TEXT,
    text_method         TEXT,            -- 'cover title' or 'keywords'
    text_score          INTEGER,
    labels_agree        BOOLEAN,
    first_text          TEXT             -- first 500 characters, for a quick look
);

-- ---------- LABEL ----------
CREATE TABLE label.taxonomy (
    label_set   TEXT NOT NULL,     -- e.g. well_category
    label       TEXT NOT NULL,     -- e.g. EXPLORATION_WILDCAT
    definition  TEXT NOT NULL,
    PRIMARY KEY (label_set, label)
);

CREATE TABLE label.wellbore_label (
    wellbore_name   TEXT NOT NULL REFERENCES clean.wellbore(wellbore_name),
    label_set       TEXT NOT NULL,
    label           TEXT NOT NULL,
    rule_id         TEXT NOT NULL,   -- which rule produced the label (auditability)
    PRIMARY KEY (wellbore_name, label_set),
    FOREIGN KEY (label_set, label) REFERENCES label.taxonomy(label_set, label)
);

CREATE TABLE label.document_label (
    document_url    TEXT PRIMARY KEY REFERENCES clean.document(document_url),
    label_set       TEXT NOT NULL DEFAULT 'document_type',
    label           TEXT NOT NULL,
    rule_id         TEXT NOT NULL,
    FOREIGN KEY (label_set, label) REFERENCES label.taxonomy(label_set, label)
);

-- Wellbores a human should look at: the rules disagree with each other or data is missing.
CREATE TABLE label.review_queue (
    wellbore_name   TEXT NOT NULL REFERENCES clean.wellbore(wellbore_name),
    check_id        TEXT NOT NULL,
    reason          TEXT NOT NULL,
    PRIMARY KEY (wellbore_name, check_id)
);
