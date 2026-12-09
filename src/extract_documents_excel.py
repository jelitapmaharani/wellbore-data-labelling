"""Step 8 - Extract from Excel: read Sodir's list of wellbore documents and label each one.

Input : data/wellbore_documents.xlsx  (Excel export from FactPages > Wellbore > Table view > With documents)
Output: clean.document, label.document_label, output/document_labels.csv,
        output/document_review_queue.csv

What it shows:
  * reading an Excel file whose real header is not on the first row
  * tidying column names, types and duplicates with pandas
  * labelling each document with a fixed taxonomy (src/document_labeller.py)
  * linking the documents to the wellbore table in PostgreSQL
"""
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

from db import sqlalchemy_url
from document_labeller import label_from_name

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = ROOT / "data" / "wellbore_documents.xlsx"

# Excel header (lower-cased) -> our column name
COLUMNS = {
    "wellbore": "wellbore_name",
    "document type": "publisher_category",
    "document name": "document_name",
    "document url": "document_url",
    "document format": "document_format",
    # The header says MB, but the numbers are kilobytes: 1382_2.pdf is listed as 3408
    # and the downloaded file is 3,490,198 bytes = 3,408 KB. So we store it as size_kb.
    "document size [mb]": "size_kb",
    "npdid wellbore": "npdid_wellbore",
    "date updated": "date_updated",
}


def read_excel(path):
    """Read the sheet, find the row that holds the column names, and return a tidy DataFrame."""
    sheet = pd.read_excel(path, header=None, dtype=str)
    # exports often start with a title row or two; look for the row whose first cell is "Wellbore"
    header_rows = sheet.index[sheet.iloc[:, 0].str.strip().str.lower() == "wellbore"]
    if len(header_rows) == 0:
        sys.exit(f"Could not find a 'Wellbore' header row in {path}")
    h = header_rows[0]
    df = sheet.iloc[h + 1:].copy()
    df.columns = [str(c).strip().lower() for c in sheet.iloc[h]]
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        sys.exit(f"Missing expected columns in {path}: {missing}")
    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    return df


def tidy(df):
    """Fix types, trim spaces, drop empty and duplicate rows. Returns (df, notes)."""
    notes = {"rows_read": len(df)}
    for col in ["wellbore_name", "publisher_category", "document_name", "document_url", "document_format"]:
        df[col] = df[col].str.strip()
    df = df.dropna(subset=["document_url"])
    notes["rows_without_url_dropped"] = notes["rows_read"] - len(df)
    before = len(df)
    df = df.drop_duplicates(subset=["document_url"])
    notes["duplicate_urls_dropped"] = before - len(df)
    df["size_kb"] = pd.to_numeric(df["size_kb"].str.replace(",", "."), errors="coerce")
    df["npdid_wellbore"] = pd.to_numeric(df["npdid_wellbore"], errors="coerce").astype("Int64")
    df["date_updated"] = pd.to_datetime(df["date_updated"], errors="coerce").dt.date
    notes["rows_kept"] = len(df)
    return df, notes


def label_documents(df):
    labels = df.apply(lambda r: label_from_name(r["document_name"], r["publisher_category"]), axis=1)
    df["label"] = [lab for lab, _ in labels]
    df["rule_id"] = [rule for _, rule in labels]
    return df


def main(path=DEFAULT_FILE):
    path = Path(path)
    if not path.exists():
        print(f"   (skipped: {path.name} not found in data/)")
        return
    df, notes = tidy(read_excel(path))
    df = label_documents(df)

    engine = create_engine(sqlalchemy_url())
    with engine.begin() as conn:
        known = pd.read_sql("SELECT npdid_wellbore FROM clean.wellbore", conn)["npdid_wellbore"]
        df["in_wellbore_table"] = df["npdid_wellbore"].isin(known)
        conn.execute(text("TRUNCATE clean.document CASCADE"))
        doc_cols = ["document_url", "wellbore_name", "npdid_wellbore", "publisher_category", "document_name",
                    "document_format", "size_kb", "date_updated", "in_wellbore_table"]
        df[doc_cols].to_sql("document", conn, schema="clean", if_exists="append", index=False)
        df[["document_url", "label", "rule_id"]].to_sql("document_label", conn, schema="label",
                                                         if_exists="append", index=False)

    (ROOT / "output").mkdir(exist_ok=True)
    df.to_csv(ROOT / "output" / "document_labels.csv", index=False)
    # documents no rule could label go to a review queue, like the wellbore review queue
    unclassified = df[df["label"] == "UNCLASSIFIED"]
    unclassified[["wellbore_name", "publisher_category", "document_name", "document_url"]].to_csv(
        ROOT / "output" / "document_review_queue.csv", index=False)
    print(f"   read {notes['rows_read']} rows, kept {notes['rows_kept']} "
          f"(no URL: {notes['rows_without_url_dropped']}, duplicates: {notes['duplicate_urls_dropped']})")
    print(f"   linked to a wellbore: {df['in_wellbore_table'].sum()} of {len(df)}")
    print(f"   unclassified (sent to output/document_review_queue.csv): {len(unclassified)} "
          f"({100 * len(unclassified) / len(df):.1f}%)")
    print("   labels:", df["label"].value_counts().to_dict())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FILE)
