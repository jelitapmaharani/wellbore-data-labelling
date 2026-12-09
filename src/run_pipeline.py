"""Run the whole pipeline end to end:

    python src/run_pipeline.py

1. create schemas and tables        (sql/01_schema.sql)
2. load lookup files                 (taxonomy/*.csv)
3. extract CSV into raw.wellbore     (src/load_raw.py)
4. clean + data-quality log          (sql/02_clean.sql)
5. rule-based labelling              (src/label_wellbores.py)
6. data-quality summary              (output/dq_summary.csv)
7. pandas profiling + validation     (src/profile_and_validate.py)
8. Excel document list -> labels     (src/extract_documents_excel.py, needs data/wellbore_documents.xlsx)
9. PDF text extraction + checks      (src/extract_pdfs.py, needs PDFs in data/pdfs/)
"""
import csv
from pathlib import Path

import label_wellbores
import load_raw
import extract_documents_excel
import extract_pdfs
import profile_and_validate
from db import connect, run_sql_file

ROOT = Path(__file__).resolve().parent.parent


def load_lookup(conn, csv_path, table):
    with open(csv_path, encoding="utf-8") as f, conn.cursor() as cur:
        cur.copy_expert(f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER true)", f)
    conn.commit()


def main():
    conn = connect()
    print("1. Creating schemas ...")
    run_sql_file(conn, ROOT / "sql/01_schema.sql")
    print("2. Loading taxonomy and operator map ...")
    load_lookup(conn, ROOT / "taxonomy/label_taxonomy.csv", "label.taxonomy")
    load_lookup(conn, ROOT / "taxonomy/operator_map.csv", "clean.operator_map")
    print("3. Loading raw CSV ...")
    load_raw.main(ROOT / "data/wellbore_factpages.csv")
    print("4. Cleaning ...")
    run_sql_file(conn, ROOT / "sql/02_clean.sql")
    print("5. Labelling ...")
    label_wellbores.main()

    with conn.cursor() as cur:
        cur.execute("""SELECT issue_type, column_name, COUNT(*) AS n
                       FROM clean.dq_log GROUP BY 1, 2 ORDER BY n DESC""")
        rows = cur.fetchall()
    with open(ROOT / "output/dq_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["issue_type", "column_name", "rows_affected"])
        w.writerows(rows)
    print("6. Data-quality summary:")
    for issue, col, n in rows:
        print(f"   {issue:<34} {col:<40} {n:>6}")
    conn.close()

    print("7. Profiling and validating with pandas ...")
    profile_and_validate.main()

    print("8. Extracting and labelling the document list (Excel) ...")
    extract_documents_excel.main()
    print("9. Extracting text from PDFs ...")
    extract_pdfs.main()


if __name__ == "__main__":
    main()
