"""Tests for the pandas validation rules, using a tiny hand-made DataFrame."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from profile_and_validate import profile, validate  # noqa: E402


def make_wellbores():
    return pd.DataFrame({
        "wellbore_name": ["15/9-1", "15/9-2", "bad-name"],
        "well_type": ["EXPLORATION", "DEVELOPMENT", "OTHER"],
        "entered_date": pd.to_datetime(["2000-01-01", "2010-01-01", "2010-01-01"]),
        "completed_date": pd.to_datetime(["2000-03-01", "2009-01-01", None]),   # 2nd ends before it starts
        "total_depth_md_m": [3000.0, 99999.0, None],                              # 2nd is too deep
        "water_depth_m": [100.0, 120.0, None],
        "utm_northing_m": [6_500_000.0, 6_500_000.0, None],
        "utm_zone": [31.0, 31.0, None],
    })


def make_labels(names):
    return pd.DataFrame([(n, s, "X") for n in names for s in ("a", "b", "c")],
                        columns=["wellbore_name", "label_set", "label"])


def test_validation_catches_bad_rows():
    wb = make_wellbores()
    summary, failures = validate(wb, make_labels(wb["wellbore_name"]))
    failed = summary.set_index("rule_id")["rows_failed"]
    assert failed["V02"] == 1     # bad-name
    assert failed["V04"] == 1     # completed before entered
    assert failed["V05"] == 1     # 99,999 m
    assert failed["V01"] == 0
    assert set(failures.loc[failures.rule_id == "V04", "wellbore_name"]) == {"15/9-2"}


def test_missing_values_are_not_errors():
    wb = make_wellbores()
    summary, _ = validate(wb, make_labels(wb["wellbore_name"]))
    failed = summary.set_index("rule_id")["rows_failed"]
    assert failed["V07"] == 0 and failed["V08"] == 0   # unknown position is allowed


def test_profile_counts_empty_strings_as_missing():
    p = profile(pd.DataFrame({"x": ["a", "", "b", ""]}), treat_empty_as_missing=True)
    assert p.loc[0, "missing_pct"] == 50.0
