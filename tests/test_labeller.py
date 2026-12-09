"""Unit tests for the labelling rules. Run with:  python -m pytest"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from labeller import label_hc_outcome, label_lifecycle, label_well_category, review_checks  # noqa: E402


def test_well_category():
    assert label_well_category("WILDCAT")[0] == "EXPLORATION_WILDCAT"
    assert label_well_category("APPRAISAL-CCS")[0] == "CCS"
    assert label_well_category("SHALLOW GAS")[0] == "SHALLOW_GEOTECHNICAL"
    assert label_well_category(None)[0] == "UNCLASSIFIED"


def test_hc_outcome():
    assert label_hc_outcome("OIL/GAS/CONDENSATE")[0] == "OIL_AND_GAS"
    assert label_hc_outcome("GAS/CONDENSATE")[0] == "GAS"
    assert label_hc_outcome("OIL/GAS SHOWS")[0] == "SHOWS_ONLY"   # shows must win over OIL/GAS
    assert label_hc_outcome("WATER/GAS")[0] == "WATER"
    assert label_hc_outcome(None)[0] == "UNKNOWN"


def test_lifecycle():
    assert label_lifecycle("P&A")[0] == "ABANDONED"
    assert label_lifecycle("ONLINE/OPERATIONAL")[0] == "ACTIVE"
    assert label_lifecycle("WILL NEVER BE DRILLED")[0] == "PLANNED_OR_CANCELLED"
    assert label_lifecycle("")[0] == "UNKNOWN"


def test_review_flags_discovery_without_hydrocarbons():
    w = {"well_type": "EXPLORATION", "purpose": "WILDCAT", "content": "WATER",
         "is_discovery": True, "completed_date": "2020-01-01", "utm_northing_m": 1}
    assert [c for c, _ in review_checks(w)] == ["RV01_DISCOVERY_WITHOUT_HC"]


def test_review_clean_record_has_no_flags():
    w = {"well_type": "EXPLORATION", "purpose": "WILDCAT", "content": "OIL",
         "is_discovery": True, "completed_date": "2020-01-01", "utm_northing_m": 1}
    assert review_checks(w) == []
