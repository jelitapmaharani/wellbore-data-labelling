# Norwegian Wellbore Data Labelling Pipeline

A small, end-to-end data pipeline that takes a raw public export of **9,894 Norwegian offshore wellbores**
(Sodir FactPages), loads it into **PostgreSQL** with **Python**, cleans it with a full **data-quality audit
log**, and assigns every wellbore labels from a **predefined taxonomy** using transparent, rule-based
labelling, with a **review queue** for records a human should check.

It then does the same for **documents**: it extracts the list of **10,569 well documents** from an **Excel**
export, classifies each one into **17 document types**, links them to the wellbores, and extracts text from
sample **PDF** reports to check that each file's name, title and wellbore agree.

It mirrors a typical data-hub workflow in the oil and gas industry: *extract → clean → label against a fixed
list of terms → check consistency → query*.

```mermaid
flowchart LR
    A[CSV export<br/>wellbore_factpages.csv] -->|Python: load_raw.py| B[(raw.wellbore<br/>all TEXT)]
    B -->|SQL: 02_clean.sql| C[(clean.wellbore<br/>typed + fixed)]
    B -.->|every change| D[(clean.dq_log)]
    C -->|Python: label_wellbores.py<br/>+ taxonomy CSV| E[(label.wellbore_label)]
    C -->|consistency checks| F[(label.review_queue)<br/>+ review_queue.csv]
    C -->|pandas: profile_and_validate.py| H[(clean.validation_result)<br/>+ profile & validation CSVs]
    E --> G[SQL analysis<br/>03_queries.sql]
    E --> N[Jupyter notebook<br/>SQL + pandas + charts]
    X[Excel: document list] -->|pandas: extract_documents_excel.py| D2[(clean.document<br/>+ label.document_label)]
    P[PDF reports] -->|pdfplumber: extract_pdfs.py| P2[(clean.pdf_extract)]
    D2 -.->|NPDID| C
    P2 -.->|NPDID + wellbore name in text| C
```

## Results at a glance

| | |
|---|---|
| Rows loaded | 9,894 wellbores (5 blank trailing rows skipped and logged) |
| Corrections logged | 17 issue types, every change traceable to source row, before and after value |
| Labels assigned | 29,682 (3 label sets × 9,894 wellbores), each with the rule that produced it |
| Flagged for human review | 63 wellbores across 5 consistency checks |
| Documents labelled (Excel) | 10,569 documents into 17 types; 94.5% labelled by rules, 578 (5.5%) sent to a review queue |
| PDFs checked | 6 reports: 1 scan flagged for OCR, wellbore name found in all 5 text documents, file name and cover title agree in 4 of 5 |
| Validation rules (pandas) | 12 rules: 10 hard checks all pass, 2 warnings route 271 unusual records for review |
| Unit tests | 29 passing (`pytest`) |

Example findings from `sql/03_queries.sql`:

* Wildcat success rate is highest in the **Barents Sea (48.1%)**, then Norwegian Sea (44.1%) and North Sea (41.9%).
* Equinor and its predecessors (Statoil, StatoilHydro, Den norske stats oljeselskap) operated **4,088** of the wellbores.
* 17.8% of wellbores have no recorded content (result), most of them non-exploration wells.

## How Python and SQL share the work

| Task | Tool | Why |
|---|---|---|
| Read and check the CSV file, load it into the database | Python (`csv`, `psycopg2`) | File handling and header checks are easier in Python |
| Fix values and log every fix | SQL | Set-based updates on the whole table, close to the data |
| Apply labelling rules | Python | Rules are plain, unit-tested functions |
| Profile raw vs clean, run validation rules, write results back to PostgreSQL | Python (`pandas`, `SQLAlchemy`) | Column-by-column statistics and rule checks are concise in pandas |
| Analysis and charts | SQL query → pandas DataFrame → matplotlib | SQL filters and aggregates; pandas reshapes (`pivot`, `merge`) and plots |

![Wellbores started per year](docs/wells_per_year.png)
![Wildcat success rate by decade](docs/wildcat_success.png)

### Validation rules (pandas)

`src/profile_and_validate.py` pulls the clean table into pandas and checks it against 12 rules, for example
*completed date is on or after the entered date*, *UTM northing lies on the Norwegian shelf*, *every wellbore has exactly
3 labels*. All 10 hard rules pass after cleaning. The 2 warnings are kept for review rather than "fixed":

* 209 wellbores took more than a year from entry to completion (possibly re-entries or long pauses; worth checking on the FactPage).
* 62 wellbores have a total depth shorter than the water depth; 60 of them are soil borings, whose depth is
  likely measured from the seabed rather than from the rig floor.

Results go to `output/validation_report.csv`, `output/validation_failures.csv` and the table `clean.validation_result`.
`output/profile_raw_vs_clean.csv` shows, per column, the data type and % missing before and after cleaning.

## Document labelling: Excel and PDF

**Excel.** `src/extract_documents_excel.py` reads Sodir's document list (FactPages > Wellbore > Table view >
With documents > Export > Excel), finds the header row, tidies types and duplicates, and labels each document
from its name (`src/document_labeller.py`). The rules were built from the names actually in the file, which
mix styles (`COMPLETION_LOG`, `Completionlog`, `Core-Report`) and languages (Norwegian *petrofysisk evaluering*,
*kjerne*; French *étude sédimentologique*). Rules are checked in order and the first match wins, so
`DRILLING_COMPLETION_REPORT` becomes a drilling report, not a completion report.

| Document type | Documents | | Document type | Documents |
|---|---:|---|---|---:|
| GEOCHEMISTRY | 2,174 | | WELL_TEST | 370 |
| WELL_LOG | 1,809 | | CORE_ANALYSIS | 314 |
| COMPLETION_REPORT | 1,163 | | DRILLING_REPORT | 174 |
| PUBLICATION | 997 | | BIOSTRATIGRAPHY | 161 |
| PRESSURE_DATA | 913 | | PVT_FLUID | 139 |
| WELL_SUMMARY | 790 | | PETROPHYSICS | 76 |
| PRESS_RELEASE | 774 | | GEOLOGICAL_REPORT | 71 |
| **UNCLASSIFIED** (review queue) | **578** | | WELL_PROGNOSIS / SITE_SURVEY | 44 / 22 |

Two things found while extracting:

* The column header says **Document size [MB]**, but the values are **kilobytes** (`1382_2.pdf` is listed as
  3408 and the downloaded file is 3,490,198 bytes). The column is stored as `size_kb`.
* Linking documents to wellbores with SQL shows **1,081 of 2,150 completed exploration wellbores have no
  document labelled as a completion report** (query Q14), and **18 discovery wellbores have a PVT / fluid
  report** (Q13).

**PDF.** `src/extract_pdfs.py` extracts the text of each report with `pdfplumber` and runs four checks:

| File | Pages | Result |
|---|---:|---|
| 1382_01_WDSS_General_Information.pdf | 8 | Scanned image, no text: flagged `needs_ocr` |
| 1382_2.pdf | 37 | Geochemistry by name and by content; wellbore 1/2-1 found |
| 4247_34_10_43_S_COMPLETION_REPORT.pdf | 98 | Cover title "Final well report"; agree. Wellbore written as `0034/10-043S` in the text, still matched |
| 4386_6608_10_6_R2_COMPLETION_REPORT.pdf | 56 | Completion report by name and title; wellbore 6608/10-6 R2 found |
| 5192_1_2_2_DRILLING_COMPLETION_REPORT.pdf | 35 | Drilling report by name and title ("Drilling optimization end of well report") |
| 5192_1_2_2_GEOLOGICAL_COMPLETION_REPORT | 1 (text) | **Disagree**: named *geological*, but the cover reads "End of Well Report Section A" |

The content label uses the **cover-page title** when one is recognised (the earliest matching phrase wins),
and falls back to **keyword counting** over the first 15 pages. A first version that only counted keywords
labelled the 98-page final well report (34/10-43 S) as a drilling report, because its drilling section is
long; reading the cover title fixed that. The PDFs themselves are not in this repository; `data/pdfs/SOURCES.md` lists the links.

## Data-quality issues found and how they were handled

| Issue | Rows | Handling |
|---|---:|---|
| Empty strings used for missing values | 6,881 values | Converted to `NULL` |
| `NOT AVAILABLE` placeholders in purpose/content | 16 | Converted to `NULL` |
| Coordinates of `0.00` (placeholder position) | 63 | Position set to `NULL` |
| UTM zone `0` (does not exist) | 1 | Zone set to `NULL`, coordinates kept |
| Geodetic datum typos `60ED50`, `61ED50` | 4 | Corrected to `ED50` |
| Water depth of `0 m` offshore | 236 | Set to `NULL` (unknown) |
| Operator name spelled differently (case, `(OLD)` vs `(old)`, missing space) | 19 | Normalised; original kept in `operator_raw` |
| Negative UTM eastings (zone 29) | 3 | Kept, but flagged in the log |

Company renames (e.g. Statoil → Equinor) are **not** treated as errors. The legal operator name is kept,
and a separate `operator_group` column (from the reviewed lookup `taxonomy/operator_map.csv`) groups
predecessor companies for analysis.

## Label taxonomy

Defined in [`taxonomy/label_taxonomy.csv`](taxonomy/label_taxonomy.csv); every label has a written definition,
and the database enforces that only these labels can be used (foreign key).

| Label set | Labels |
|---|---|
| `well_category` | EXPLORATION_WILDCAT, EXPLORATION_APPRAISAL, DEVELOPMENT_PRODUCTION, DEVELOPMENT_INJECTION, DEVELOPMENT_OBSERVATION, CCS, SHALLOW_GEOTECHNICAL, SCIENTIFIC_STRATIGRAPHIC, PILOT, UNCLASSIFIED |
| `hc_outcome` | OIL, GAS, OIL_AND_GAS, SHOWS_ONLY, DRY, WATER, CO2, NOT_APPLICABLE, UNKNOWN |
| `lifecycle` | ACTIVE, SUSPENDED, CLOSED, ABANDONED, RECLASSIFIED, PLANNED_OR_CANCELLED, UNKNOWN |

### Review checks (human-in-the-loop)

| Check | Meaning | Count |
|---|---|---:|
| RV01_DISCOVERY_WITHOUT_HC | Flagged as a discovery, but content is water / not applicable | 5 |
| RV02_TYPE_PURPOSE_MISMATCH | Well type `OTHER` but purpose `APPRAISAL` | 5 |
| RV03_MISSING_PURPOSE | Exploration/development well with no purpose | 26 |
| RV04_EXPLORATION_NO_RESULT | Completed exploration well with no result recorded | 6 |
| RV05_NO_LOCATION | Drilled well with no usable coordinates | 21 |

The queue is exported to `output/review_queue.csv` with a link to each wellbore's FactPage, so a reviewer
can check the source and decide.

## Project structure

```
data/        wellbore_factpages.csv      raw export from Sodir FactPages
             wellbore_documents.xlsx     document list export from Sodir FactPages
             pdfs/SOURCES.md             links to the sample PDF reports
sql/         01_schema.sql               schemas raw / clean / label and all tables
             02_clean.sql                cleaning rules + data-quality log (pure SQL)
             03_queries.sql              15 analysis queries (wellbores and documents)
src/         run_pipeline.py             runs every step in order
             load_raw.py                 CSV -> raw.wellbore
             labeller.py                 labelling rules and review checks (pure Python)
             label_wellbores.py          applies rules, writes labels + review queue
             profile_and_validate.py     pandas profiling + validation rules
             document_labeller.py        document-type rules (file name, cover title, keywords)
             extract_documents_excel.py  Excel document list -> clean.document + labels
             extract_pdfs.py             PDF text extraction and checks -> clean.pdf_extract
notebooks/   00_jalankan_langkah_demi_langkah.ipynb   step-by-step run of the pipeline (Indonesian)
             01_analysis.ipynb           SQL + pandas analysis with charts
taxonomy/    label_taxonomy.csv          the fixed list of labels and definitions
             operator_map.csv            operator name -> normalised name -> company group
output/      dq_summary.csv, review_queue.csv, profile_raw_vs_clean.csv, validation_*.csv,
             document_labels.csv, document_review_queue.csv, pdf_extract.csv
tests/       test_labeller.py, test_validation.py, test_document_labeller.py, test_extraction.py
```

## How to run

Requirements: PostgreSQL 13+ and Python 3.10+.

```bash
pip install -r requirements.txt
createdb wellbore                                  # or create it in pgAdmin
export DATABASE_URL="postgresql://postgres:<password>@localhost:5432/wellbore"
python src/run_pipeline.py
python -m pytest
jupyter notebook notebooks/01_analysis.ipynb
```

Then open `sql/03_queries.sql` in pgAdmin or `psql` to explore.

## Data source and licence

Wellbore data © Norwegian Offshore Directorate (Sodir), [FactPages](https://factpages.sodir.no),
published under the Norwegian Licence for Open Government Data (NLOD 2.0).

## Possible next steps

* Add OCR (e.g. Tesseract) for scanned reports such as the old NPD well data summary sheets.
* Extract specific tables (casing, formation tops, DST results) from the PDF reports and compare them with the CSV.
* Replace the rules with a simple classifier trained on the labels, and compare against the rule-based baseline.
* Add a map of wellbore locations by `well_category`.
