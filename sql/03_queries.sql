-- 03_queries.sql
-- Example analysis queries. Open this file in pgAdmin's Query Tool, select one
-- query (highlight it) and press F5 to run only that query.
-- Each query lists the SQL concepts it practises.

-- Q1. How many wellbores per main area and well type?          [GROUP BY, ORDER BY]
SELECT main_area, well_type, COUNT(*) AS wellbores
FROM clean.wellbore
GROUP BY main_area, well_type
ORDER BY main_area, wellbores DESC;

-- Q2. Wildcat success rate per area: share of wildcats that are discoveries.
--                                                          [FILTER, ROUND, NULLIF]
SELECT main_area,
       COUNT(*)                                   AS wildcats,
       COUNT(*) FILTER (WHERE is_discovery)       AS discoveries,
       ROUND(100.0 * COUNT(*) FILTER (WHERE is_discovery) / NULLIF(COUNT(*), 0), 1) AS success_pct
FROM clean.wellbore
WHERE purpose = 'WILDCAT'
GROUP BY main_area
ORDER BY success_pct DESC;

-- Q3. Discoveries per decade, split by hydrocarbon outcome label.  [JOIN, date functions]
SELECT (EXTRACT(YEAR FROM w.entered_date)::int / 10) * 10 AS decade,
       l.label                                              AS outcome,
       COUNT(*)                                             AS discoveries
FROM clean.wellbore w
JOIN label.wellbore_label l
  ON l.wellbore_name = w.wellbore_name AND l.label_set = 'hc_outcome'
WHERE w.is_discovery
GROUP BY decade, outcome
ORDER BY decade, discoveries DESC;

-- Q4. Ten most active operator groups (all time) and their first/last well.  [MIN, MAX, LIMIT]
SELECT operator_group,
       COUNT(*)            AS wellbores,
       MIN(entered_date)   AS first_spud,
       MAX(entered_date)   AS last_spud
FROM clean.wellbore
WHERE operator_group IS NOT NULL
GROUP BY operator_group
ORDER BY wellbores DESC
LIMIT 10;

-- Q5. Label distribution: how many wellbores got each label, as a percentage
--     of its label set.                                       [window function]
SELECT label_set, label, COUNT(*) AS n,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY label_set), 1) AS pct
FROM label.wellbore_label
GROUP BY label_set, label
ORDER BY label_set, n DESC;

-- Q6. Data-quality scorecard: share of missing values per key column after cleaning.
--                                                          [COUNT(col) ignores NULLs]
SELECT COUNT(*)                                              AS total_rows,
       ROUND(100.0 * (COUNT(*) - COUNT(content))        / COUNT(*), 1) AS pct_missing_content,
       ROUND(100.0 * (COUNT(*) - COUNT(status))         / COUNT(*), 1) AS pct_missing_status,
       ROUND(100.0 * (COUNT(*) - COUNT(entered_date))   / COUNT(*), 1) AS pct_missing_entered_date,
       ROUND(100.0 * (COUNT(*) - COUNT(total_depth_md_m)) / COUNT(*), 1) AS pct_missing_depth,
       ROUND(100.0 * (COUNT(*) - COUNT(utm_northing_m)) / COUNT(*), 1) AS pct_missing_location
FROM clean.wellbore;

-- Q7. What did cleaning change? One line per issue type.        [GROUP BY on a log table]
SELECT issue_type, column_name, COUNT(*) AS rows_affected
FROM clean.dq_log
GROUP BY issue_type, column_name
ORDER BY rows_affected DESC;

-- Q8. Review queue: wellbores the labeller could not label with confidence.
SELECT q.check_id, q.wellbore_name, q.reason, w.factpage_url
FROM label.review_queue q
JOIN clean.wellbore w USING (wellbore_name)
ORDER BY q.check_id, q.wellbore_name;

-- Q9. Deepest well per area (measured depth).                 [DISTINCT ON - PostgreSQL only]
SELECT DISTINCT ON (main_area)
       main_area, wellbore_name, operator_group, total_depth_md_m, entered_date
FROM clean.wellbore
WHERE total_depth_md_m IS NOT NULL
ORDER BY main_area, total_depth_md_m DESC;

-- Q10. Fields with the most active producing/injecting wells today.  [CTE (WITH)]
WITH active AS (
    SELECT w.field, w.wellbore_name
    FROM clean.wellbore w
    JOIN label.wellbore_label l
      ON l.wellbore_name = w.wellbore_name
     AND l.label_set = 'lifecycle' AND l.label = 'ACTIVE'
    WHERE w.field IS NOT NULL
)
SELECT field, COUNT(*) AS active_wellbores
FROM active
GROUP BY field
ORDER BY active_wellbores DESC
LIMIT 10;

-- Q11. Average water depth and drilled depth by area for exploration wells.  [AVG, CASE]
SELECT main_area,
       ROUND(AVG(water_depth_m))      AS avg_water_depth_m,
       ROUND(AVG(total_depth_md_m))   AS avg_total_depth_md_m,
       CASE WHEN AVG(water_depth_m) > 300 THEN 'deep water' ELSE 'shelf' END AS setting
FROM clean.wellbore
WHERE well_type = 'EXPLORATION'
GROUP BY main_area
ORDER BY avg_water_depth_m DESC;

-- ===== Documents (needs data/wellbore_documents.xlsx, see src/extract_documents_excel.py) =====

-- Q12. How many documents of each type, and how many were left UNCLASSIFIED?
SELECT l.label AS document_type, COUNT(*) AS documents,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct
FROM label.document_label l
GROUP BY l.label
ORDER BY documents DESC;

-- Q13. Discovery wellbores that have a PVT / fluid report - useful when looking for fluid data.
SELECT w.field, w.wellbore_name, d.document_name, d.document_url
FROM clean.wellbore w
JOIN clean.document d        ON d.npdid_wellbore = w.npdid_wellbore
JOIN label.document_label l  ON l.document_url = d.document_url
WHERE w.is_discovery AND l.label = 'PVT_FLUID'
ORDER BY w.field NULLS LAST, w.wellbore_name;

-- Q14. Documentation gaps: completed exploration wellbores with no completion report.  [NOT EXISTS]
SELECT w.wellbore_name, w.operator_group, w.completed_date
FROM clean.wellbore w
WHERE w.well_type = 'EXPLORATION'
  AND w.completed_date IS NOT NULL
  AND NOT EXISTS (
        SELECT 1
        FROM clean.document d
        JOIN label.document_label l ON l.document_url = d.document_url
        WHERE d.npdid_wellbore = w.npdid_wellbore
          AND l.label = 'COMPLETION_REPORT')
ORDER BY w.completed_date DESC;

-- Q15. PDF quality check: which PDFs need OCR, and where do name and content disagree?
SELECT file_name, expected_wellbore, pages, needs_ocr, wellbore_found,
       label_from_name, label_from_text, labels_agree
FROM clean.pdf_extract
ORDER BY needs_ocr DESC, labels_agree NULLS FIRST;
