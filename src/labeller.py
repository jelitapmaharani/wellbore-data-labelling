"""Rule-based labeller: assigns each wellbore one label per label set from a fixed taxonomy.

Each rule function returns (label, rule_id). The rule_id is stored with the label so
anyone can trace *why* a wellbore got a label - the same idea as a labelling guideline
that a team of human labellers follows.

Pure Python (no database) so the rules can be unit-tested in tests/test_labeller.py.
"""

HYDROCARBON_CONTENT = {"OIL", "GAS", "OIL/GAS", "GAS/CONDENSATE", "OIL/GAS/CONDENSATE"}


def label_well_category(purpose):
    p = (purpose or "").upper()
    if p.endswith("-CCS"):
        return "CCS", "WC01_PURPOSE_CCS"
    mapping = {
        "WILDCAT": ("EXPLORATION_WILDCAT", "WC02_PURPOSE_WILDCAT"),
        "APPRAISAL": ("EXPLORATION_APPRAISAL", "WC03_PURPOSE_APPRAISAL"),
        "PRODUCTION": ("DEVELOPMENT_PRODUCTION", "WC04_PURPOSE_PRODUCTION"),
        "INJECTION": ("DEVELOPMENT_INJECTION", "WC05_PURPOSE_INJECTION"),
        "OBSERVATION": ("DEVELOPMENT_OBSERVATION", "WC06_PURPOSE_OBSERVATION"),
        "SOIL DRILLING": ("SHALLOW_GEOTECHNICAL", "WC07_PURPOSE_SOIL"),
        "SHALLOW GAS": ("SHALLOW_GEOTECHNICAL", "WC08_PURPOSE_SHALLOW_GAS"),
        "SCIENTIFIC": ("SCIENTIFIC_STRATIGRAPHIC", "WC09_PURPOSE_SCIENTIFIC"),
        "STRATIGRAPHIC": ("SCIENTIFIC_STRATIGRAPHIC", "WC10_PURPOSE_STRATIGRAPHIC"),
        "PILOT": ("PILOT", "WC11_PURPOSE_PILOT"),
    }
    return mapping.get(p, ("UNCLASSIFIED", "WC99_NO_PURPOSE"))


def label_hc_outcome(content):
    c = (content or "").upper()
    if not c:
        return "UNKNOWN", "HC99_NO_CONTENT"
    if c in ("OIL/GAS", "OIL/GAS/CONDENSATE"):
        return "OIL_AND_GAS", "HC01_OIL_AND_GAS"
    if c == "OIL":
        return "OIL", "HC02_OIL"
    if c in ("GAS", "GAS/CONDENSATE"):
        return "GAS", "HC03_GAS"
    if "SHOWS" in c:                      # SHOWS, OIL SHOWS, GAS SHOWS, OIL/GAS SHOWS
        return "SHOWS_ONLY", "HC04_SHOWS"
    if c == "DRY":
        return "DRY", "HC05_DRY"
    if c.startswith("WATER"):             # WATER, WATER/GAS
        return "WATER", "HC06_WATER"
    if c == "CO2":
        return "CO2", "HC07_CO2"
    if c in ("NOT APPLICABLE", "CUTTINGS"):
        return "NOT_APPLICABLE", "HC08_NOT_APPLICABLE"
    return "UNKNOWN", "HC98_UNRECOGNISED_CONTENT"


def label_lifecycle(status):
    s = (status or "").upper()
    mapping = {
        "PRODUCING": "ACTIVE", "INJECTING": "ACTIVE", "PRODUCING/INJECTING": "ACTIVE",
        "ONLINE/OPERATIONAL": "ACTIVE", "DRILLING": "ACTIVE",
        "SUSPENDED": "SUSPENDED",
        "CLOSED": "CLOSED",
        "P&A": "ABANDONED", "PLUGGED": "ABANDONED", "JUNKED": "ABANDONED", "BLOWOUT": "ABANDONED",
        "RE-CLASS TO DEV": "RECLASSIFIED", "RE-CLASS TO TEST": "RECLASSIFIED",
        "PREDRILLED": "PLANNED_OR_CANCELLED", "WILL NEVER BE DRILLED": "PLANNED_OR_CANCELLED",
    }
    if not s:
        return "UNKNOWN", "LC99_NO_STATUS"
    if s in mapping:
        return mapping[s], "LC01_STATUS_" + s.replace(" ", "_").replace("/", "_").replace("&", "")
    return "UNKNOWN", "LC98_UNRECOGNISED_STATUS"


def review_checks(w):
    """Return a list of (check_id, reason) for a wellbore dict that needs a human look.

    These are the cases where a labeller would stop and ask a colleague: the source
    fields contradict each other, or key information is missing.
    """
    issues = []
    wt, purpose, content = w.get("well_type"), w.get("purpose"), w.get("content")
    if w.get("is_discovery") and (content or "").upper() not in HYDROCARBON_CONTENT:
        issues.append(("RV01_DISCOVERY_WITHOUT_HC",
                       f"Flagged as discovery wellbore but content is '{content}'"))
    if wt == "OTHER" and purpose in ("WILDCAT", "APPRAISAL"):
        issues.append(("RV02_TYPE_PURPOSE_MISMATCH",
                       f"well_type is OTHER but purpose is {purpose} (expected EXPLORATION)"))
    if wt == "DEVELOPMENT" and purpose in ("WILDCAT", "APPRAISAL"):
        issues.append(("RV02_TYPE_PURPOSE_MISMATCH",
                       f"well_type is DEVELOPMENT but purpose is {purpose}"))
    if wt in ("EXPLORATION", "DEVELOPMENT") and purpose in (None, "UNKNOWN"):
        issues.append(("RV03_MISSING_PURPOSE", f"{wt} well with no purpose recorded"))
    if wt == "EXPLORATION" and w.get("completed_date") and not content:
        issues.append(("RV04_EXPLORATION_NO_RESULT",
                       "Completed exploration well with no content (result) recorded"))
    if w.get("utm_northing_m") is None and w.get("status") != "WILL NEVER BE DRILLED":
        issues.append(("RV05_NO_LOCATION", "No usable coordinates"))
    return issues
