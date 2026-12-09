"""Tests for the document-type rules. Names are real examples from the Sodir document list."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from document_labeller import label_from_name, label_from_text, wellbore_pattern  # noqa: E402


@pytest.mark.parametrize("name, category, expected", [
    ("5192_1_2_2_DRILLING_COMPLETION_REPORT", "REPORTED BY LICENSEE", "DRILLING_REPORT"),
    ("5192_1_2_2_GEOLOGICAL_COMPLETION_REPORT", "REPORTED BY LICENSEE", "GEOLOGICAL_REPORT"),
    ("1382_1_2_1_COMPLETION_REPORT", "REPORTED BY LICENSEE", "COMPLETION_REPORT"),
    ("1382_1_2_1_COMPLETION_LOG", "REPORTED BY LICENSEE", "WELL_LOG"),
    ("x_Completion_Report_and_Completion_log", "REPORTED BY LICENSEE", "COMPLETION_REPORT"),
    ("x_PVT_Study_Report_DST2", "REPORTED BY LICENSEE", "PVT_FLUID"),
    ("x_Pressure_Survey-DST-2", "REPORTED BY LICENSEE", "WELL_TEST"),
    ("x_Special_Core_Analysis", "REPORTED BY LICENSEE", "CORE_ANALYSIS"),
    ("x_Geological_Prognosis", "REPORTED BY LICENSEE", "WELL_PROGNOSIS"),
    ("x_Paleo and strat_final report", "REPORTED BY LICENSEE", "BIOSTRATIGRAPHY"),
    ("1382_01_WDSS_General_Information", "OLD NPD WDSS", "WELL_SUMMARY"),
    ("1382_Formation_pressure_(Formasjonstrykk)", "PRESSURE PLOT", "PRESSURE_DATA"),
    ("1382_2", "GEOCHEMICAL INFORMATION", "GEOCHEMISTRY"),
    ("x_Analyst_report", "REPORTED BY LICENSEE", "UNCLASSIFIED"),
])
def test_label_from_name(name, category, expected):
    assert label_from_name(name, category)[0] == expected


def test_label_from_text_needs_enough_evidence():
    assert label_from_text("The porosity and permeability of each plug ... porosity")[0] == "CORE_ANALYSIS"
    assert label_from_text("one mention of porosity")[0] == "UNCLASSIFIED"


def test_text_keywords_respect_word_boundaries():
    # 'sandstone' contains the letters 'dst' but is not a drill stem test
    assert label_from_text("sandstone sandstone sandstone sandstone")[0] != "WELL_TEST"


def test_wellbore_pattern_matches_different_spellings():
    p = wellbore_pattern("1/2-2")
    assert p.search("WELL: 1/2-2") and p.search("Paladin 1-2-2 chart")
    assert not p.search("well 1/2-21") and not p.search("well 11/2-2") and not p.search("122")
    s = wellbore_pattern("34/10-43 S")
    assert s.search("34/10-43S") and s.search("dyp 0034/10-043S;8")     # real spellings from a report


def test_names_seen_in_the_real_export():
    assert label_from_name("x_COMPLETIONREPORT_AND_COMPLETIONLOG")[0] == "COMPLETION_REPORT"
    assert label_from_name("x_RESERVOIR_FLUID_STUDY")[0] == "PVT_FLUID"
    assert label_from_name("x_SOURCE_ROCK_EVALUATION")[0] == "GEOCHEMISTRY"
    assert label_from_name("x_PETROFYSISK_EVALUERING")[0] == "PETROPHYSICS"
    assert label_from_name("x_SEDIMENTOLOGI_AV_KJERNE")[0] == "CORE_ANALYSIS"
    assert label_from_name("x_SHALLOW_GAS_STUDY_ENCL_3")[0] == "SITE_SURVEY"
