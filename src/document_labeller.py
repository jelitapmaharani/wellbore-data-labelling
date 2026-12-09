"""Rule-based labelling of oil and gas documents into a fixed list of document types.

Two independent ways to label the same document:
  1. label_from_name(...)  - from the file name and the publisher's coarse category
  2. label_from_text(...)  - from the words inside the document (used for PDFs)
Comparing the two is a cheap quality check: when they disagree, a human should look.

Rules are checked top to bottom and the FIRST match wins, so the order matters:
"DRILLING COMPLETION REPORT" must be caught as a drilling report before the general
"COMPLETION REPORT" rule sees it.
"""
import re

# (label, rule_id, keywords). A document matches if its name contains ANY keyword.
NAME_RULES = [
    ("GEOCHEMISTRY",      "DN01_GEOCHEM",      ["GEOCHEM", "SOURCE ROCK", "HYDROCARBON SOURCE"]),
    ("PVT_FLUID",         "DN02_PVT",          ["PVT", "RESERVOIR FLUID", "FLUID ANALYSIS", "FLUID SAMPLE", "FLUID STUDY",
                                                "WATER SAMPLE", "WATER ANALYSIS", "THERMODYNAMIC", "SAMPLING REPORT",
                                                "OIL ANALYSIS", "GAS ANALYSIS"]),
    ("CORE_ANALYSIS",     "DN03_CORE",         ["CORE", "SIDEWALL CORE", "SIDE WALL CORE", "SCAL", "KJERNE",
                                                "GRAIN SIZE", "SIEVE ANALYSIS", "FORMATION RESISTIVITY FACTOR"]),
    ("BIOSTRATIGRAPHY",   "DN04_BIOSTRAT",     ["BIOSTRAT", "PALEO", "PALYNOLOG", "MICROPAL", "STRATIGRAPH"]),
    ("WELL_TEST",         "DN05_TEST",         ["WELL TEST", "TEST REPORT", "DST", "DRILL STEM", "FORMATION TEST",
                                                "PRESSURE SURVEY", "PRODUCTION TEST", "HIGH ACC"]),
    ("PRESSURE_DATA",     "DN06_PRESSURE",     ["FORMATION PRESSURE", "PORE PRESSURE", "PRESSURE PREDICTION",
                                                "FORMASJONSTRYKK", "FRACTURE GRADIENT"]),
    ("SITE_SURVEY",       "DN07_SITE_SURVEY",  ["SHALLOW GAS", "SITE SURVEY"]),
    ("DRILLING_REPORT",   "DN08_DRILLING",     ["DRILLING", "MUD PROGRAM", "MUD OPERATION", "CASING", "CEMENT"]),
    ("WELL_PROGNOSIS",    "DN09_PROGNOSIS",    ["PROGNOSIS", "PROPOSAL"]),
    ("GEOLOGICAL_REPORT", "DN10_GEOLOGICAL",   ["GEOLOGICAL"]),
    ("PETROPHYSICS",      "DN11_PETROPHYSICS", ["PETROPHYS", "PETROFYSISK", "SONIC CALIBRATION", "LOG INTERPRETATION",
                                                "COMPUTER PROCESSED INTERPRETATION", "CPI", "COMPLEX LITHOLOGY",
                                                "WELL LOG STUDY"]),
    ("COMPLETION_REPORT", "DN12_COMPLETION",   ["COMPLETION REPORT", "COMPLETIONREPORT", "FINAL WELL REPORT",
                                                "FINAL REPORT", "END OF WELL REPORT", "DISCOVERY EVALUATION",
                                                "POST WELL AUDIT"]),
    ("WELL_LOG",          "DN13_LOG",          ["COMPLETION LOG", "COMPLETIONLOG", "COMPOSITE LOG", "COMPOSITE WELL LOG",
                                                "COMPOSITE PLOT", "LITHLOG", "LITHOLOG", "MUD LOG"]),
    ("WELL_SUMMARY",      "DN14_SUMMARY",      ["GENERAL INFORMATION", "WELL RESUME", "RESUME OF", "WELL SUMMARY",
                                                "INDIVIDUAL WELL RECORD"]),
]

# When the name says nothing useful, the publisher's own coarse category can decide.
CATEGORY_FALLBACK = {
    "GEOCHEMICAL INFORMATION": ("GEOCHEMISTRY", "DC01_CATEGORY_GEOCHEM"),
    "PRESSURE PLOT": ("PRESSURE_DATA", "DC02_CATEGORY_PRESSURE"),
    "WELLBORE PRESS RELEASES": ("PRESS_RELEASE", "DC03_CATEGORY_PRESS_RELEASE"),
    "NPD PAPER": ("PUBLICATION", "DC04_CATEGORY_PAPER"),
    "COMPOSITE LOG": ("WELL_LOG", "DC05_CATEGORY_COMPOSITE_LOG"),
}


def normalise(text):
    """'5192_1_2_2_Core-Report' -> '5192 1 2 2 CORE REPORT' so keywords match regardless of style."""
    return re.sub(r"[\s_\-().]+", " ", str(text or "")).upper().strip()


def label_from_name(document_name, publisher_category=None):
    """Return (label, rule_id) for a document, using its name first and its category second."""
    category = normalise(publisher_category)
    # Geochemistry and press releases are decided by the category: their names are just numbers.
    if category in ("GEOCHEMICAL INFORMATION", "WELLBORE PRESS RELEASES", "NPD PAPER"):
        return CATEGORY_FALLBACK[category]
    name = normalise(document_name)
    for label, rule_id, keywords in NAME_RULES:
        if any(re.search(rf"\b{re.escape(k)}", name) for k in keywords):
            return label, rule_id
    if category in CATEGORY_FALLBACK:
        return CATEGORY_FALLBACK[category]
    return "UNCLASSIFIED", "DN99_NO_RULE"


# Words that typically appear INSIDE each document type. Each hit adds one point.
TEXT_KEYWORDS = {
    "COMPLETION_REPORT": ["completion report", "final well report", "summary of results", "well results"],
    "DRILLING_REPORT": ["drilling fluid", "mud weight", "casing", "bit record", "cementing", "rate of penetration", "bha"],
    "GEOLOGICAL_REPORT": ["lithostratigraph", "lithology", "sandstone", "claystone", "shows", "formation tops"],
    "WELL_TEST": ["drill stem test", "dst", "flow period", "choke", "shut-in", "build-up"],
    "PVT_FLUID": ["pvt", "bubble point", "gas-oil ratio", "gor", "formation volume factor", "viscosity"],
    "CORE_ANALYSIS": ["core analysis", "porosity", "permeability", "grain density", "plug"],
    "BIOSTRATIGRAPHY": ["biostratigraph", "foraminifer", "palynolog", "nannofossil", "zonation"],
    "GEOCHEMISTRY": ["tmax", "toc", "rock-eval", "vitrinite", "hydrogen index", "kerogen"],
    "PRESSURE_DATA": ["pore pressure", "fracture gradient", "formation pressure", "pressure gradient"],
}


def label_from_title(text, n_chars=1500):
    """Find the document title on the cover page (the first characters of the text).

    Uses the same keywords as file names, because a title ("Final well report", "PVT study")
    reads like a good file name. On a cover page the title comes first, so the keyword that
    appears EARLIEST wins (not the first rule in the list). Returns (label, rule_id) or None.
    """
    cover = normalise((text or "")[:n_chars])
    best = None   # (position, label, rule_id)
    for label, rule_id, keywords in NAME_RULES:
        for k in keywords:
            m = re.search(rf"\b{re.escape(k)}", cover)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), label, rule_id)
    return None if best is None else (best[1], best[2])


def label_from_text(text, min_hits=3):
    """Score the text against each label's keywords; return (label, score) or UNCLASSIFIED.

    Requires at least `min_hits` keyword hits so a single passing mention does not decide.
    """
    t = (text or "").lower()
    # \b = word boundary, so "dst" is not found inside "sandstone" and "toc" not inside "stock"
    scores = {label: sum(len(re.findall(rf"\b{re.escape(k)}", t)) for k in words)
              for label, words in TEXT_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    if scores[best] < min_hits:
        return "UNCLASSIFIED", scores[best]
    return best, scores[best]


def wellbore_pattern(wellbore_name):
    """Regex that finds a wellbore name however it is written.

    '34/10-43 S' must also match '34/10-43S' and the zero-padded '0034/10-043S' found in
    real reports, and '1/2-2' must match '1-2-2' but NOT '1/2-21'.
    """
    tokens = re.findall(r"\d+|[A-Za-z]+", wellbore_name)
    pattern = ""
    for i, tok in enumerate(tokens):
        if i > 0:
            both_numbers = tok.isdigit() and tokens[i - 1].isdigit()
            # between two numbers a separator is required; before a letter it is optional
            pattern += r"\s*[/\-_ ]\s*" if both_numbers else r"\s*[/\-_ ]?\s*"
        pattern += ("0*" + tok) if tok.isdigit() else re.escape(tok)
    return re.compile(r"(?<![\d/])" + pattern + r"(?![\dA-Za-z])", re.IGNORECASE)
