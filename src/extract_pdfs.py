"""Step 9 - Extract from PDF: pull text out of well reports and check them.

Input : every *.pdf (or already-extracted *.txt) in data/pdfs/  (file names as downloaded from Sodir, e.g.
        5192_1_2_2_DRILLING_COMPLETION_REPORT.pdf - the first number is the wellbore's NPDID)
Output: clean.pdf_extract, output/pdf_extract.csv

For each PDF:
  1. extract the text of the first pages with pdfplumber
  2. if there is (almost) no text, the PDF is a scanned image -> flag needs_ocr
  3. look up which wellbore it belongs to (NPDID in the file name -> clean.wellbore)
     and check that this wellbore name really appears in the text
  4. label the document twice: from its file name and from its content (the title on the
     cover page if one is recognised, otherwise keyword counting),
     and record whether the two labels agree
"""
import re
import sys
from pathlib import Path

import pandas as pd
import pdfplumber
from sqlalchemy import create_engine, text

from db import sqlalchemy_url
from document_labeller import label_from_name, label_from_text, label_from_title, wellbore_pattern

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "data" / "pdfs"
MAX_PAGES = 15            # enough for cover, summary and contents; keeps it fast
MIN_CHARS_PER_PAGE = 40   # below this the page is probably a scanned image


def extract_text(pdf_path, max_pages=MAX_PAGES):
    """Return (number_of_pages, text_of_first_pages).

    A .txt file is accepted too (a document that was already converted to text);
    form-feed characters mark page breaks if there are any.
    """
    if pdf_path.suffix.lower() == ".txt":
        pages = pdf_path.read_text(encoding="utf-8", errors="replace").split("\f")
        return len(pages), "\n".join(pages[:max_pages])
    with pdfplumber.open(pdf_path) as pdf:
        pages = pdf.pages[:max_pages]
        text_parts = [(page.extract_text() or "") for page in pages]
        return len(pdf.pages), "\n".join(text_parts)


def npdid_from_filename(name):
    m = re.match(r"^(\d+)_", name)
    return int(m.group(1)) if m else None


def publisher_category_from_path(name):
    """Geochemical PDFs are only numbers (e.g. 1382_2.pdf), so the name alone cannot label them."""
    return "GEOCHEMICAL INFORMATION" if re.fullmatch(r"\d+_\d+\.pdf", name, re.I) else None


def analyse_pdf(pdf_path, wellbore_lookup):
    """Analyse one PDF. wellbore_lookup maps NPDID -> wellbore name."""
    pages, txt = extract_text(pdf_path)
    checked_pages = min(pages, MAX_PAGES) or 1
    chars = len(txt.strip())
    needs_ocr = chars / checked_pages < MIN_CHARS_PER_PAGE

    npdid = npdid_from_filename(pdf_path.name)
    expected = wellbore_lookup.get(npdid)
    found = bool(expected and wellbore_pattern(expected).search(txt)) if not needs_ocr else None

    name_label, _ = label_from_name(pdf_path.stem, publisher_category_from_path(pdf_path.name))
    if needs_ocr:
        text_label, score, method = "NEEDS_OCR", 0, None
    elif title := label_from_title(txt):
        text_label, score, method = title[0], None, "cover title"
    else:
        text_label, score = label_from_text(txt)
        method = "keywords"
    return {
        "file_name": pdf_path.name,
        "npdid_wellbore": npdid,
        "expected_wellbore": expected,
        "pages": pages,
        "chars_extracted": chars,
        "needs_ocr": needs_ocr,
        "wellbore_found": found,
        "label_from_name": name_label,
        "label_from_text": text_label,
        "text_method": method,
        "text_score": score,
        "labels_agree": None if needs_ocr else name_label == text_label,
        "first_text": re.sub(r"\s+", " ", txt)[:500],
    }


def main(pdf_dir=PDF_DIR):
    pdf_dir = Path(pdf_dir)
    files = sorted(p for p in pdf_dir.glob("*") if p.suffix.lower() in (".pdf", ".txt")) if pdf_dir.exists() else []
    if not files:
        print(f"   (skipped: no PDF files in {pdf_dir})")
        return
    engine = create_engine(sqlalchemy_url())
    with engine.begin() as conn:
        wb = pd.read_sql("SELECT npdid_wellbore, wellbore_name FROM clean.wellbore", conn)
        lookup = dict(zip(wb["npdid_wellbore"], wb["wellbore_name"]))
        results = pd.DataFrame([analyse_pdf(p, lookup) for p in files])
        conn.execute(text("TRUNCATE clean.pdf_extract"))
        results.to_sql("pdf_extract", conn, schema="clean", if_exists="append", index=False)

    (ROOT / "output").mkdir(exist_ok=True)
    results.drop(columns="first_text").to_csv(ROOT / "output" / "pdf_extract.csv", index=False)
    for r in results.itertuples():
        status = "SCAN, needs OCR" if r.needs_ocr else (
            f"text: {r.label_from_text:<18} name: {r.label_from_name:<18} "
            f"{'agree' if r.labels_agree else 'DISAGREE'}; wellbore {r.expected_wellbore} "
            f"{'found' if r.wellbore_found else 'NOT found'} in text")
        print(f"   {r.file_name[:45]:<45} {r.pages:>4} p  {status}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else PDF_DIR)
