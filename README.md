# Wellbore Data Labelling

I graduated in Geophysical Engineering from ITS (Institut Teknologi Sepuluh Nopember) in 2026. I built this project
to learn how data labelling works in practice, and to learn how Python and PostgreSQL work together. I am still a
beginner in both, so this was a learning project first.

The data is public: 9,894 offshore wellbores and 10,569 well documents from the Norwegian Offshore Directorate
(Sodir) FactPages.

## What the project does

1. **Load** the wellbore CSV into PostgreSQL with Python, without changing anything (`raw` schema).
2. **Clean** it with SQL. Every fix is written to a log table first, so you can see what changed and why.
3. **Label** every wellbore from a fixed list of labels: well category, hydrocarbon result, and status.
   Wellbores where the source fields contradict each other go to a review list instead of getting a forced label.
4. **Validate** the clean data with pandas (12 rules, for example "completed date is not before the entered date").
5. **Label documents**: read the document list from an Excel export, give each document a type
   (completion report, PVT/fluid, core analysis, well test, ...), and link it to its wellbore.
6. **Check PDFs**: extract the text from a few reports and check that the wellbore name and document type match the file name.
7. **Query** the result with SQL and plot a few charts in a notebook.

```mermaid
flowchart LR
    A[CSV] --> B[(raw)] --> C[(clean + dq_log)] --> D[(labels + review list)]
    X[Excel document list] --> E[(documents + document labels)]
    P[PDF reports] --> F[(pdf checks)]
    E -.-> C
    F -.-> C
```

## Numbers

| | |
|---|---|
| Wellbores loaded | 9,894 (5 empty rows skipped) |
| Fixes logged during cleaning | 17 types of issue |
| Wellbores sent to review | 63 |
| Documents labelled | 10,569 into 17 types, 578 (5.5%) left for manual review |
| PDFs checked | 6, one of them a scan that needs OCR |
| Tests | 29 passing |

## Things I noticed in the data

- **Placeholders that look like real values.** 63 wellbores have coordinates of `0.00` and 236 have a water depth
  of `0 m`. Offshore, neither is possible, so they really mean "unknown". I changed them to NULL so they do not pull
  averages down.
- **Small typos.** The geodetic datum is `ED50` everywhere except four rows written `60ED50` or `61ED50`.
- **Depth shorter than the water depth.** 62 wellbores have a total depth smaller than the water depth. 60 of them
  are shallow soil borings, where depth is probably measured from the seabed and not from the rig floor. I flagged
  them instead of "fixing" them, because they are probably correct.
- **A column with the wrong unit.** The Excel column is called `Document size [MB]`, but the values are in KB
  (a 3.4 MB file is listed as 3408).
- **File name vs. content.** One report is named *geological completion report*, but its cover page says
  *End of Well Report*. The first version labelled documents by counting keywords and got one report wrong; reading
  the cover title first fixed it.

![Wellbores started per year](docs/wells_per_year.png)
![Wildcat success rate by decade](docs/wildcat_success.png)

## How to run it

You need PostgreSQL (I use pgAdmin) and Python 3.10+.

1. In pgAdmin, create an empty database called `wellbore`.
2. Install the libraries: `pip install -r requirements.txt`
3. Open `notebooks/00_jalankan_langkah_demi_langkah.ipynb` in JupyterLab and run the cells from top to bottom.
   It asks for your PostgreSQL password and builds everything.
   (Or run `python src/run_pipeline.py` after setting `DATABASE_URL`.)
4. Look at the results in `notebooks/01_analysis.ipynb`, or run the queries in `sql/03_queries.sql` in pgAdmin.

The PDF reports are not included in this repository. `data/pdfs/SOURCES.md` has the download links.

## Files

| Folder | What is inside |
|---|---|
| `sql/` | table definitions, the cleaning script, example queries |
| `src/` | Python scripts for loading, labelling, validation, Excel and PDF extraction |
| `taxonomy/` | the fixed label list and the operator name mapping |
| `notebooks/` | step-by-step run and analysis with charts |
| `tests/` | tests for the labelling and extraction rules |
| `output/` | review lists and reports produced by the pipeline |

## Data source

Wellbore data and documents © Norwegian Offshore Directorate (Sodir), [FactPages](https://factpages.sodir.no),
published under the Norwegian Licence for Open Government Data (NLOD 2.0).
