"""Step 6 - Profile and validate the data with pandas.

This step shows Python and SQL working together:
  * SQL (through SQLAlchemy) pulls the raw and clean tables out of PostgreSQL
  * pandas profiles them (missing values, unique values, data types) and compares
    raw vs clean, so we can *prove* what cleaning changed
  * pandas runs validation rules (ranges, dates, formats, coverage) on the clean data
  * results go back into PostgreSQL (clean.validation_result) and to CSV files

Run on its own with:  python src/profile_and_validate.py
"""
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

from db import sqlalchemy_url

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"


# ---------------------------------------------------------------------------
# 1. Get the data out of PostgreSQL into pandas DataFrames
# ---------------------------------------------------------------------------
def load_tables(engine):
    raw = pd.read_sql("SELECT * FROM raw.wellbore", engine)
    clean = pd.read_sql("SELECT * FROM clean.wellbore", engine,
                        parse_dates=["entered_date", "completed_date"])
    labels = pd.read_sql("SELECT wellbore_name, label_set, label FROM label.wellbore_label", engine)
    return raw, clean, labels


# ---------------------------------------------------------------------------
# 2. Profiling: describe every column, before and after cleaning
# ---------------------------------------------------------------------------
def profile(df, treat_empty_as_missing=False):
    """Return one row per column: data type, % missing, number of distinct values, an example."""
    if treat_empty_as_missing:
        # in the raw table everything is text and "missing" is written as ''
        df = df.replace("", pd.NA)
    rows = []
    for col in df.columns:
        s = df[col]
        non_null = s.dropna()
        rows.append({
            "column": col,
            "dtype": str(s.dtype),
            "missing_pct": round(100 * s.isna().mean(), 1),
            "distinct_values": s.nunique(dropna=True),
            "example": non_null.iloc[0] if len(non_null) else None,
        })
    return pd.DataFrame(rows)


def compare_raw_vs_clean(raw, clean):
    """Side-by-side profile of the columns that exist in both tables."""
    # a few columns were renamed during cleaning; give them the same name so they line up
    raw = raw.rename(columns={"total_depth_md": "total_depth_md_m", "water_depth": "water_depth_m",
                              "operator": "operator_raw", "discovery_wellbore": "is_discovery"})
    p_raw = profile(raw, treat_empty_as_missing=True)
    p_clean = profile(clean)
    merged = p_raw.merge(p_clean, on="column", how="inner", suffixes=("_raw", "_clean"))
    merged["missing_change_pct"] = (merged["missing_pct_clean"] - merged["missing_pct_raw"]).round(1)
    return merged[["column", "dtype_raw", "dtype_clean", "missing_pct_raw", "missing_pct_clean",
                   "missing_change_pct", "distinct_values_raw", "distinct_values_clean"]]


# ---------------------------------------------------------------------------
# 3. Validation rules
#    Each rule is a function that returns a True/False Series: True = row FAILS.
#    ERROR   = the value is impossible, must be fixed
#    WARNING = the value is possible but unusual, worth a human look
# ---------------------------------------------------------------------------
def build_rules(clean, labels):
    today = pd.Timestamp.today().normalize()
    label_counts = labels.groupby("wellbore_name").size()          # labels per wellbore
    n_labels = clean["wellbore_name"].map(label_counts).fillna(0)

    return [
        ("V01", "ERROR", "wellbore_name is unique",
         clean["wellbore_name"].duplicated(keep=False)),
        ("V02", "ERROR", "wellbore_name follows the quadrant/block pattern (e.g. 15/9-F-12)",
         ~clean["wellbore_name"].str.match(r"^\d+/\d+")),
        ("V03", "ERROR", "entered_date is not in the future",
         clean["entered_date"] > today),
        ("V04", "ERROR", "completed_date is on or after entered_date",
         clean["completed_date"] < clean["entered_date"]),
        ("V05", "ERROR", "total depth is between 0 and 12,500 m",
         ~clean["total_depth_md_m"].dropna().between(0, 12_500).reindex(clean.index, fill_value=True)),
        ("V06", "ERROR", "water depth is between 0 and 3,500 m",
         ~clean["water_depth_m"].dropna().between(0, 3_500).reindex(clean.index, fill_value=True)),
        ("V07", "ERROR", "UTM northing lies on the Norwegian shelf (6,000,000 to 9,000,000 m)",
         ~clean["utm_northing_m"].dropna().between(6_000_000, 9_000_000).reindex(clean.index, fill_value=True)),
        ("V08", "ERROR", "UTM zone is between 29 and 37",
         ~clean["utm_zone"].dropna().between(29, 37).reindex(clean.index, fill_value=True)),
        ("V09", "ERROR", "well_type is one of EXPLORATION / DEVELOPMENT / OTHER",
         ~clean["well_type"].isin(["EXPLORATION", "DEVELOPMENT", "OTHER"])),
        ("V10", "ERROR", "every wellbore has exactly 3 labels (one per label set)",
         n_labels != 3),
        ("V11", "WARNING", "drilling took at most one year (entered -> completed)",
         (clean["completed_date"] - clean["entered_date"]).dt.days > 365),
        ("V12", "WARNING", "total depth (MD) is deeper than the water depth",
         clean["total_depth_md_m"] < clean["water_depth_m"]),
    ]


def validate(clean, labels):
    """Run every rule. Returns (summary per rule, one row per failing wellbore)."""
    summary, failures = [], []
    for rule_id, severity, description, failed in build_rules(clean, labels):
        failed = failed.fillna(False).astype(bool)
        bad = clean.loc[failed, "wellbore_name"]
        summary.append({
            "rule_id": rule_id, "severity": severity, "rule": description,
            "rows_checked": len(clean), "rows_failed": int(failed.sum()),
            "pass_pct": round(100 * (1 - failed.mean()), 2),
            "examples": ", ".join(bad.head(3)),
        })
        failures.append(pd.DataFrame({"wellbore_name": bad, "rule_id": rule_id,
                                      "severity": severity, "rule": description}))
    return pd.DataFrame(summary), pd.concat(failures, ignore_index=True)


# ---------------------------------------------------------------------------
# 4. Save results: CSV for Excel users, and back into PostgreSQL for SQL users
# ---------------------------------------------------------------------------
def main():
    engine = create_engine(sqlalchemy_url())
    raw, clean, labels = load_tables(engine)

    comparison = compare_raw_vs_clean(raw, clean)
    summary, failures = validate(clean, labels)

    OUTPUT.mkdir(exist_ok=True)
    comparison.to_csv(OUTPUT / "profile_raw_vs_clean.csv", index=False)
    summary.to_csv(OUTPUT / "validation_report.csv", index=False)
    failures.to_csv(OUTPUT / "validation_failures.csv", index=False)

    # pandas can write a DataFrame straight into a database table
    failures.to_sql("validation_result", engine, schema="clean", if_exists="replace", index=False)

    print(f"Profiled {len(comparison)} columns -> output/profile_raw_vs_clean.csv")
    print("Validation results:")
    for r in summary.itertuples():
        mark = "OK  " if r.rows_failed == 0 else ("FAIL" if r.severity == "ERROR" else "WARN")
        print(f"   [{mark}] {r.rule_id} {r.rule:<70} failed: {r.rows_failed}")


if __name__ == "__main__":
    main()
