"""Step 3 - Label: apply the rule-based labeller to every clean wellbore.

Writes label.wellbore_label (one label per label set per wellbore) and
label.review_queue (wellbores needing a human check), then exports the review
queue to output/review_queue.csv so it can be opened in Excel.
"""
import csv
from pathlib import Path

from psycopg2.extras import RealDictCursor, execute_values

from db import connect
from labeller import label_hc_outcome, label_lifecycle, label_well_category, review_checks


def main():
    conn = connect()
    with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT * FROM clean.wellbore ORDER BY wellbore_name")
        wellbores = cur.fetchall()

        labels, reviews = [], []
        for w in wellbores:
            name = w["wellbore_name"]
            for label_set, (label, rule) in (
                ("well_category", label_well_category(w["purpose"])),
                ("hc_outcome", label_hc_outcome(w["content"])),
                ("lifecycle", label_lifecycle(w["status"])),
            ):
                labels.append((name, label_set, label, rule))
            for check_id, reason in review_checks(w):
                reviews.append((name, check_id, reason))

        cur.execute("TRUNCATE label.wellbore_label, label.review_queue")
        execute_values(cur, "INSERT INTO label.wellbore_label VALUES %s", labels)
        execute_values(cur, "INSERT INTO label.review_queue VALUES %s ON CONFLICT DO NOTHING", reviews)

        cur.execute("""
            SELECT q.wellbore_name, q.check_id, q.reason, w.well_type, w.purpose,
                   w.content, w.status, w.factpage_url
            FROM label.review_queue q JOIN clean.wellbore w USING (wellbore_name)
            ORDER BY q.check_id, q.wellbore_name""")
        rows = cur.fetchall()

    out = Path(__file__).resolve().parent.parent / "output" / "review_queue.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["wellbore_name"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Labelled {len(wellbores)} wellbores ({len(labels)} labels); "
          f"{len(rows)} review items -> output/review_queue.csv")


if __name__ == "__main__":
    main()
