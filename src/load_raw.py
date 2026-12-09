"""Step 1 - Extract: read the FactPages CSV and load it untouched into raw.wellbore.

What this handles:
  * semicolon delimiter and the UTF-8 byte-order mark (BOM) at the start of the file
  * fully blank rows at the end of the export (skipped and counted)
  * checks the header is what we expect, so a changed export fails loudly
"""
import csv
import sys
from pathlib import Path

from db import connect

EXPECTED_COLUMNS = [
    "wellbore_name", "well_name", "well_type", "operator", "purpose", "status",
    "content", "field", "discovery_wellbore", "entered_date", "completed_date",
    "total_depth_md", "water_depth", "main_area", "utm_northing_m",
    "utm_easting_m", "utm_zone", "geodetic_datum", "factpage_url",
]


def read_rows(csv_path):
    """Return (rows, blank_lines): every non-blank row with its line number, and the blank line numbers."""
    blank_lines = []
    rows = []
    with open(csv_path, encoding="utf-8-sig", newline="") as f:   # utf-8-sig strips the BOM
        reader = csv.reader(f, delimiter=";")
        header = next(reader)
        if header != EXPECTED_COLUMNS:
            sys.exit(f"Unexpected header in {csv_path}:\n{header}")
        for line_no, values in enumerate(reader, start=2):
            if not any(v.strip() for v in values):
                blank_lines.append(line_no)
                continue
            if len(values) != len(EXPECTED_COLUMNS):
                sys.exit(f"Line {line_no} has {len(values)} columns, expected {len(EXPECTED_COLUMNS)}")
            rows.append((line_no, *values))
    return rows, blank_lines


def main(csv_path):
    rows, blank_lines = read_rows(csv_path)
    placeholders = ",".join(["%s"] * (len(EXPECTED_COLUMNS) + 1))
    cols = ",".join(["source_row", *EXPECTED_COLUMNS])
    with connect() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE raw.wellbore")
        cur.executemany(f"INSERT INTO raw.wellbore ({cols}) VALUES ({placeholders})", rows)
        cur.execute("DELETE FROM clean.dq_log WHERE issue_type = 'BLANK_ROW_SKIPPED'")
        cur.executemany(
            "INSERT INTO clean.dq_log (source_row, column_name, issue_type, original_value, new_value) "
            "VALUES (%s, '*', 'BLANK_ROW_SKIPPED', '', NULL)",
            [(n,) for n in blank_lines],
        )
    print(f"Loaded {len(rows)} rows into raw.wellbore (skipped {len(blank_lines)} blank rows)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data" / "wellbore_factpages.csv")
