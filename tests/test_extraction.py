"""Tests for Excel and PDF extraction, using small files made on the fly (no real Sodir files needed)."""
import sys
from pathlib import Path

import pandas as pd
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from extract_documents_excel import label_documents, read_excel, tidy  # noqa: E402
from extract_pdfs import analyse_pdf  # noqa: E402


def make_excel(path):
    rows = [
        ["Wellbore documents export", None, None, None, None, None, None, None],   # title row
        [None] * 8,
        ["Wellbore", "Document type", "Document name", "Document URL", "Document format",
         "Document size [MB]", "NPDID wellbore", "Date updated"],
        ["1/2-1", "REPORTED BY LICENSEE", "1382_1_2_1_COMPLETION_LOG", "https://x/a.pdf", "pdf", "1,5", "1382", "2020-02-01 10:00:00"],
        ["1/2-1", "REPORTED BY LICENSEE", "1382_1_2_1_COMPLETION_LOG", "https://x/a.pdf", "pdf", "1,5", "1382", "2020-02-01 10:00:00"],
        ["1/2-1", "GEOCHEMICAL INFORMATION", "1382_2", "https://x/b.pdf", "pdf", "0.2", "1382", None],
    ]
    pd.DataFrame(rows).to_excel(path, header=False, index=False)


def test_excel_header_detection_and_tidy(tmp_path):
    f = tmp_path / "docs.xlsx"
    make_excel(f)
    df, notes = tidy(read_excel(f))
    assert notes["duplicate_urls_dropped"] == 1
    assert len(df) == 2
    assert df["size_kb"].tolist() == [1.5, 0.2]          # comma decimal fixed
    df = label_documents(df)
    assert df["label"].tolist() == ["WELL_LOG", "GEOCHEMISTRY"]


def make_pdf(path, lines):
    c = canvas.Canvas(str(path))
    y = 800
    for line in lines:
        c.drawString(50, y, line)
        y -= 16
    c.save()


def test_pdf_text_label_and_wellbore_check(tmp_path):
    f = tmp_path / "5192_1_2_2_CORE_ANALYSIS.pdf"
    make_pdf(f, ["WELL 1/2-2  Conventional core analysis",
                 "Plug porosity and permeability were measured.",
                 "Porosity ranges 18-25 %, permeability up to 900 mD.",
                 "Grain density 2.65 g/cc."])
    r = analyse_pdf(f, {5192: "1/2-2"})
    assert r["needs_ocr"] is False
    assert r["wellbore_found"] is True
    assert r["label_from_name"] == "CORE_ANALYSIS"
    assert r["label_from_text"] == "CORE_ANALYSIS" and r["labels_agree"]


def test_pdf_without_text_is_flagged_for_ocr(tmp_path):
    f = tmp_path / "1382_01_WDSS_General_Information.pdf"
    make_pdf(f, [])                                       # blank page = like a scan
    r = analyse_pdf(f, {1382: "1/2-1"})
    assert r["needs_ocr"] is True and r["label_from_text"] == "NEEDS_OCR"
