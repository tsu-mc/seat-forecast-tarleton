-- =====================================================================================
-- Fall Seat Forecast in SQL (Databricks SQL / Spark SQL; also runs unchanged in DuckDB)
--
-- Reads two tables or views, named exactly:
--     terms     one row per term            (docs/DATA_CONTRACT.md, table 1)
--     sections  one row per section per term (docs/DATA_CONTRACT.md, table 2)
-- Point them at your own data first, e.g.
--     CREATE OR REPLACE TEMPORARY VIEW sections AS SELECT ... FROM main.registrar.course_sections;
--
-- Builds these views, each one step of docs/METHOD.md:
--     sf_settings          the knobs (edit the numbers here)
--     sf_term_window       the three Falls the forecast reads, t = 0 (oldest) .. 2 (latest)
--     sf_population        the sections it counts                       (METHOD section 1)
--     sf_forecast_lines    one row per course + section type              (sections 2-4)
--     sf_forecast_places   one row per place, for lines taught in 2+ places (section 5)
--     sf_forecast_totals   the headline figures
--
-- Scope: this is the forecast for everything, at the settings in sf_settings. The page's
-- filters (college, department, campus, ...) change each line's history, so a filtered
-- forecast is the same steps run over a filtered sf_population: in the app, run the Python
-- reference (python/seat_forecast) on sf_population, or add WHERE clauses to sf_pop_selected.
--
-- Matches expected/default/ exactly on the sample data (python/tests/test_sql.py).
-- Rounding is written out (FLOOR(x + 0.5)) because SQL engines round halves differently.
-- =====================================================================================


-- ---- the knobs -----------------------------------------------------------------------
CREATE OR REPLACE TEMPORARY VIEW sf_settings AS
SELECT
  'Fall'                AS season,
  CAST(0.85 AS DOUBLE)  AS fill,       -- fill target: seats to offer = expected / fill
  CAST(0.0  AS DOUBLE)  AS growth,     -- enrollment growth on top of the trend
  CAST(0.10 AS DOUBLE)  AS bump,       -- section size increase used for sections needed
  'recent'              AS trend,      -- 'recent' (weights 1,2,3) or 'equal'
  CAST(0.25 AS DOUBLE)  AS max_swing,  -- trend held within +/- this share of the latest Fall
  TRUE                  AS labs;       -- FALSE hides LAB sections (LLB always shows)
-- Keep the CASTs: a bare 0.85 is an exact DECIMAL, and the page divides in floating point,
-- which can move a rounded-up seat count by one (at a 70% fill, 21 / 0.7 is 30 as a decimal but
-- 30.000000000000004 as a double, so the page offers 31).


-- ---- 1a. which Falls -----------------------------------------------------------------
-- A term's main start is the most common section start date (ties: the earlier day).
-- Planned = pulled before its main session began: no enrollment yet, never a year of history.
CREATE OR REPLACE TEMPORARY VIEW sf_term_window AS
WITH starts AS (
  SELECT term, start_date, COUNT(*) AS n
  FROM sections WHERE start_date IS NOT NULL
  GROUP BY term, start_date
), main_start AS (
  SELECT term, start_date AS main_start FROM (
    SELECT term, start_date,
           ROW_NUMBER() OVER (PARTITION BY term ORDER BY n DESC, start_date ASC) AS rk
    FROM starts) s
  WHERE rk = 1
), roles AS (
  SELECT t.term, t.year,
         CASE WHEN t.data_as_of < COALESCE(m.main_start, t.term_start) THEN 'planned'
              WHEN t.data_as_of <= t.term_end THEN 'inSession'
              ELSE 'completed' END AS role
  FROM terms t
  LEFT JOIN main_start m ON m.term = t.term
  WHERE LOWER(t.season) = LOWER((SELECT season FROM sf_settings))
), history AS (
  SELECT term, year, role, ROW_NUMBER() OVER (ORDER BY year DESC, term DESC) AS back
  FROM roles WHERE role <> 'planned'
)
SELECT term, year, role, CAST(3 - back AS INT) AS t
FROM history WHERE back <= 3;


-- ---- 1b. seats for sections printed with none --------------------------------------
-- Older exports print a maximum of 0 on some sections that ran. A cross-listed one takes its
-- share (by enrollment) of the group's unclaimed seats, never fewer than its enrollment; any
-- other takes its enrollment. Python's round() (half to even) is written out by hand.
CREATE OR REPLACE TEMPORARY VIEW sf_sections_filled AS
WITH base AS (
  SELECT s.*, w.t,
         COALESCE(s.max_enrolment, 0) AS cap0,
         COALESCE(s.enrolled, 0)      AS enr,
         NULLIF(TRIM(CAST(s.cross_list AS STRING)), '') AS xl
  FROM sections s JOIN sf_term_window w ON w.term = s.term
), grouped AS (
  SELECT b.*,
         MAX(COALESCE(cross_list_max_enrolment, 0)) OVER (PARTITION BY term, xl) AS xl_limit,
         SUM(cap0) OVER (PARTITION BY term, xl) AS xl_claimed,
         SUM(CASE WHEN cap0 = 0 AND enr > 0 THEN enr ELSE 0 END) OVER (PARTITION BY term, xl) AS xl_pool
  FROM base b
), shares AS (
  SELECT g.*, CAST(xl_limit - xl_claimed AS DOUBLE) * enr / NULLIF(xl_pool, 0) AS share
  FROM grouped g
)
SELECT shares.*,
  CASE
    WHEN cap0 > 0 OR enr <= 0 THEN cap0
    WHEN xl IS NOT NULL AND xl_limit > 0 AND xl_limit - xl_claimed > 0 AND xl_pool > 0 THEN
      GREATEST(enr, CAST(CASE
        WHEN share - FLOOR(share) > 0.5 THEN FLOOR(share) + 1
        WHEN share - FLOOR(share) < 0.5 THEN FLOOR(share)
        WHEN FLOOR(share) % 2 = 0 THEN FLOOR(share)
        ELSE FLOOR(share) + 1 END AS INT))
    ELSE enr
  END AS cap
FROM shares;


-- ---- 1c. the population --------------------------------------------------------------
-- Organised class sections (LEC, SEM, LAB, LLB, PRA) with seats; then PRA and two colleges
-- left out; online and two-way video folded into one campus. `ord` is the canonical row order
-- (subject, course number, section, call number), used only to break ties.
CREATE OR REPLACE TEMPORARY VIEW sf_universe AS
SELECT
  t,
  COALESCE(NULLIF(TRIM(college), ''), 'Not stated')    AS col,
  COALESCE(NULLIF(TRIM(department), ''), 'Not stated') AS dep,
  CONCAT(TRIM(CAST(subject AS STRING)), '-', TRIM(CAST(course_number AS STRING))) AS crs,
  COALESCE(NULLIF(TRIM(title), ''), 'Not stated')      AS title_row,
  COALESCE(NULLIF(TRIM(inst_type), ''), 'Not stated')  AS typ,
  COALESCE(NULLIF(TRIM(lec_method), ''), 'Not stated') AS mod,
  COALESCE(NULLIF(TRIM(campus), ''), 'Not stated')     AS campus_printed,
  CASE REGEXP_EXTRACT(COALESCE(CAST(course_number AS STRING), ''), '^[^0-9]*([0-9])', 1)
    WHEN '1' THEN 'Lower-division (1000-2000)' WHEN '2' THEN 'Lower-division (1000-2000)'
    WHEN '3' THEN 'Upper-division (3000-4000)' WHEN '4' THEN 'Upper-division (3000-4000)'
    WHEN '5' THEN 'Graduate (5000+)' WHEN '6' THEN 'Graduate (5000+)'
    WHEN '7' THEN 'Graduate (5000+)' WHEN '8' THEN 'Graduate (5000+)'
    ELSE 'Other' END AS lvl,
  CASE
    WHEN LOWER(COALESCE(part_of_term, '')) LIKE 'full%' THEN 'Full term (16 week)'
    WHEN LOWER(part_of_term) LIKE '1st%' AND LOWER(part_of_term) LIKE '%8 week%' THEN '1st 8 week'
    WHEN LOWER(part_of_term) LIKE '2nd%' AND LOWER(part_of_term) LIKE '%8 week%' THEN '2nd 8 week'
    ELSE 'Other session' END AS ses,
  enr, cap,
  CONCAT_WS(CHR(1), COALESCE(CAST(subject AS STRING), ''), COALESCE(CAST(course_number AS STRING), ''), COALESCE(CAST(section AS STRING), ''), COALESCE(CAST(crn AS STRING), '')) AS ord
FROM sf_sections_filled
WHERE COALESCE(NULLIF(TRIM(inst_type), ''), 'Not stated') IN ('LEC', 'SEM', 'LAB', 'LLB', 'PRA')
  AND cap > 0;

-- A course's title is the one its newest section prints (newest term, last in canonical order).
CREATE OR REPLACE TEMPORARY VIEW sf_titles AS
SELECT crs, title_row AS ttl FROM (
  SELECT crs, title_row, ROW_NUMBER() OVER (PARTITION BY crs ORDER BY t DESC, ord DESC) AS rk
  FROM sf_universe) x
WHERE rk = 1;

CREATE OR REPLACE TEMPORARY VIEW sf_population AS
SELECT u.t, u.col, u.dep, u.crs, n.ttl, u.typ, u.mod,
       CASE WHEN u.mod IN ('Internet', 'Two-Way Interactive Video') THEN 'Online (any campus)' ELSE u.campus_printed END AS cmp,
       u.lvl, u.ses, u.enr, u.cap, u.ord
FROM sf_universe u JOIN sf_titles n ON n.crs = u.crs
WHERE u.typ NOT IN ('PRA')
  AND u.col NOT IN ('Not stated', 'Graduate Studies');

-- The rows the forecast reads: add filters here for a filtered forecast.
CREATE OR REPLACE TEMPORARY VIEW sf_pop_selected AS
SELECT p.*,
       CASE WHEN p.mod IN ('Internet', 'Two-Way Interactive Video') OR p.mod = 'Face-to-face' OR p.mod = ''
            THEN p.cmp ELSE CONCAT(p.cmp, ', ', p.mod) END AS place
FROM sf_population p
WHERE (SELECT labs FROM sf_settings) OR p.typ <> 'LAB';


-- ---- 2-4. lines, trend, seats to offer -------------------------------------------------
CREATE OR REPLACE TEMPORARY VIEW sf_line_term AS
SELECT crs, typ, t,
       SUM(enr) AS enrolled, COUNT(*) AS sections,
       MIN(ord) AS first_ord
FROM sf_pop_selected GROUP BY crs, typ, t;

CREATE OR REPLACE TEMPORARY VIEW sf_lines AS
WITH hist AS (
  SELECT crs, typ,
    MAX(CASE WHEN t = 0 THEN enrolled END) AS h0,
    MAX(CASE WHEN t = 1 THEN enrolled END) AS h1,
    MAX(CASE WHEN t = 2 THEN enrolled END) AS h2,
    MAX(t) AS t_latest
  FROM sf_line_term GROUP BY crs, typ
), latest AS (
  SELECT p.*, lt.enrolled AS enr_latest, lt.sections AS sections_latest, lt.first_ord
  FROM hist p JOIN sf_line_term lt ON lt.crs = p.crs AND lt.typ = p.typ AND lt.t = p.t_latest
), who AS (  -- college, department, title: the line's first section in the latest Fall it ran
  SELECT l.*, s.col, s.dep, s.ttl
  FROM latest l JOIN sf_pop_selected s
    ON s.crs = l.crs AND s.typ = l.typ AND s.t = l.t_latest AND s.ord = l.first_ord
), w AS (
  SELECT who.*,
    -- Weights as DOUBLE: a bare 1.0 is a DECIMAL, and Spark's decimal division keeps only 6 decimal
    -- places, which moved trends sitting on a half (e.g. BLTE-1020 LEC 137 -> 136). Found on the
    -- first Databricks run; DuckDB does not show it.
    CASE WHEN (SELECT trend FROM sf_settings) = 'equal' THEN CAST(1.0 AS DOUBLE) ELSE CAST(1.0 AS DOUBLE) END AS w0,
    CASE WHEN (SELECT trend FROM sf_settings) = 'equal' THEN CAST(1.0 AS DOUBLE) ELSE CAST(2.0 AS DOUBLE) END AS w1,
    CASE WHEN (SELECT trend FROM sf_settings) = 'equal' THEN CAST(1.0 AS DOUBLE) ELSE CAST(3.0 AS DOUBLE) END AS w2,
    CASE WHEN h2 IS NOT NULL THEN h2 WHEN h1 IS NOT NULL THEN h1 ELSE h0 END AS last_val,
    (CASE WHEN h0 IS NULL THEN 0 ELSE 1 END + CASE WHEN h1 IS NULL THEN 0 ELSE 1 END
       + CASE WHEN h2 IS NULL THEN 0 ELSE 1 END) AS npts
  FROM who
), m AS (  -- weighted means, summed oldest first as the page does
  SELECT w.*,
    (CASE WHEN h0 IS NULL THEN 0 ELSE w0 END + CASE WHEN h1 IS NULL THEN 0 ELSE w1 END
       + CASE WHEN h2 IS NULL THEN 0 ELSE w2 END) AS sw
  FROM w
), m2 AS (
  SELECT m.*,
    (CASE WHEN h0 IS NULL THEN 0 ELSE w0 * 0 END + CASE WHEN h1 IS NULL THEN 0 ELSE w1 * 1 END
       + CASE WHEN h2 IS NULL THEN 0 ELSE w2 * 2 END) / sw AS mx,
    (CASE WHEN h0 IS NULL THEN 0 ELSE w0 * h0 END + CASE WHEN h1 IS NULL THEN 0 ELSE w1 * h1 END
       + CASE WHEN h2 IS NULL THEN 0 ELSE w2 * h2 END) / sw AS my
  FROM m
), fit AS (
  SELECT m2.*,
    (CASE WHEN h0 IS NULL THEN 0 ELSE w0 * (0 - mx) * (0 - mx) END
       + CASE WHEN h1 IS NULL THEN 0 ELSE w1 * (1 - mx) * (1 - mx) END
       + CASE WHEN h2 IS NULL THEN 0 ELSE w2 * (2 - mx) * (2 - mx) END) AS sxx,
    (CASE WHEN h0 IS NULL THEN 0 ELSE w0 * (0 - mx) * (h0 - my) END
       + CASE WHEN h1 IS NULL THEN 0 ELSE w1 * (1 - mx) * (h1 - my) END
       + CASE WHEN h2 IS NULL THEN 0 ELSE w2 * (2 - mx) * (h2 - my) END) AS sxy
  FROM m2
), proj AS (
  SELECT fit.*,
    CASE WHEN npts = 1 THEN CAST(last_val AS DOUBLE)
         ELSE GREATEST(0.0, LEAST(last_val * (1 + (SELECT max_swing FROM sf_settings)),
                                  GREATEST(last_val * (1 - (SELECT max_swing FROM sf_settings)),
                                           my + (CASE WHEN sxx <> 0 THEN sxy / sxx ELSE 0 END) * (3 - mx))))
    END AS projected
  FROM fit
)
SELECT crs, typ, col, dep, ttl, h0, h1, h2, (h2 IS NOT NULL) AS offered_last,
       t_latest, enr_latest, sections_latest,
       CAST(enr_latest AS DOUBLE) / sections_latest AS avg_enrolled_per_section,
       CAST(FLOOR(projected + 0.5) AS INT) AS trend
FROM proj;


-- ---- 5. places ---------------------------------------------------------------------------
CREATE OR REPLACE TEMPORARY VIEW sf_place_term AS
SELECT crs, typ, place, t, SUM(enr) AS enrolled, SUM(cap) AS seats, COUNT(*) AS sections
FROM sf_pop_selected GROUP BY crs, typ, place, t;

CREATE OR REPLACE TEMPORARY VIEW sf_places AS
WITH latest AS (
  SELECT crs, typ, place, MAX(t) AS t_latest FROM sf_place_term GROUP BY crs, typ, place
)
SELECT l.crs, l.typ, l.place, l.t_latest,
       CAST(pt.enrolled AS DOUBLE) / pt.sections AS avg_enrolled_per_section,
       pt.sections AS sections_latest,
       COALESCE(cur.enrolled, 0) AS enrolled_last, COALESCE(cur.seats, 0) AS seats_last,
       (cur.t IS NOT NULL) AS offered_last
FROM latest l
JOIN sf_place_term pt ON pt.crs = l.crs AND pt.typ = l.typ AND pt.place = l.place AND pt.t = l.t_latest
LEFT JOIN sf_place_term cur ON cur.crs = l.crs AND cur.typ = l.typ AND cur.place = l.place AND cur.t = 2;


-- ---- the forecast ------------------------------------------------------------------------
CREATE OR REPLACE TEMPORARY VIEW sf_line_need AS
SELECT l.*,
       CAST(FLOOR(l.trend * (1 + s.growth) + 0.5) AS INT) AS expected_students,
       s.fill, s.bump
FROM sf_lines l CROSS JOIN sf_settings s;

CREATE OR REPLACE TEMPORARY VIEW sf_line_offer AS
SELECT n.*, CAST(CEIL(n.expected_students / n.fill) AS INT) AS seats_to_offer
FROM sf_line_need n;

-- Places of lines taught in 2+ places last Fall share the line's figures by last Fall's
-- enrollment (seats if nobody enrolled), largest remainder, so the parts add back up.
CREATE OR REPLACE TEMPORARY VIEW sf_forecast_places AS
WITH on_places AS (
  SELECT p.*, o.expected_students AS line_expected, o.seats_to_offer AS line_offer, o.bump,
         COUNT(*) OVER (PARTITION BY p.crs, p.typ) AS n_on,
         SUM(p.enrolled_last) OVER (PARTITION BY p.crs, p.typ) AS sum_enr,
         SUM(p.seats_last) OVER (PARTITION BY p.crs, p.typ) AS sum_seats,
         ROW_NUMBER() OVER (PARTITION BY p.crs, p.typ
                            ORDER BY p.enrolled_last DESC, p.sections_latest DESC, LOWER(p.place), p.place) AS idx
  FROM sf_places p JOIN sf_line_offer o ON o.crs = p.crs AND o.typ = p.typ
  WHERE p.offered_last
), weights AS (
  SELECT on_places.*,
         CASE WHEN sum_enr > 0 THEN enrolled_last WHEN sum_seats > 0 THEN seats_last ELSE 1 END AS wt,
         CASE WHEN sum_enr > 0 THEN sum_enr WHEN sum_seats > 0 THEN sum_seats ELSE n_on END AS wt_all
  FROM on_places WHERE n_on >= 2
), raw AS (
  SELECT weights.*,
         (CAST(line_expected AS DOUBLE) * wt) / wt_all AS raw_e,
         (CAST(line_offer AS DOUBLE) * wt) / wt_all AS raw_o
  FROM weights
), floored AS (
  SELECT raw.*,
         line_expected - SUM(FLOOR(raw_e)) OVER (PARTITION BY crs, typ) AS left_e,
         line_offer - SUM(FLOOR(raw_o)) OVER (PARTITION BY crs, typ) AS left_o,
         ROW_NUMBER() OVER (PARTITION BY crs, typ ORDER BY raw_e - FLOOR(raw_e) DESC, idx) AS rk_e,
         ROW_NUMBER() OVER (PARTITION BY crs, typ ORDER BY raw_o - FLOOR(raw_o) DESC, idx) AS rk_o
  FROM raw
), shared AS (
  SELECT floored.*,
         CAST(FLOOR(raw_e) + CASE WHEN rk_e <= left_e THEN 1 ELSE 0 END AS INT) AS expected_students,
         CAST(FLOOR(raw_o) + CASE WHEN rk_o <= left_o THEN 1 ELSE 0 END AS INT) AS seats_to_offer,
         GREATEST(1, CAST(FLOOR(avg_enrolled_per_section * (1 + bump) + 0.5) AS INT)) AS section_size_used
  FROM floored
)
SELECT crs, typ, place, idx, offered_last, enrolled_last, avg_enrolled_per_section, sections_latest, t_latest,
       expected_students, seats_to_offer, section_size_used,
       CAST(CEIL(CAST(expected_students AS DOUBLE) / section_size_used) AS INT) AS sections_needed
FROM shared;

CREATE OR REPLACE TEMPORARY VIEW sf_forecast_lines AS
WITH multi AS (
  SELECT crs, typ, SUM(sections_needed) AS sections_needed FROM sf_forecast_places GROUP BY crs, typ
)
SELECT o.crs AS course, o.typ AS type, o.ttl AS title, o.col AS college, o.dep AS department,
       o.h0 AS filled_t0, o.h1 AS filled_t1, o.h2 AS filled_t2, o.offered_last,
       o.trend, o.expected_students, o.seats_to_offer,
       o.avg_enrolled_per_section, o.sections_latest, o.t_latest AS avg_from_t,
       CASE WHEN m.crs IS NULL THEN GREATEST(1, CAST(FLOOR(o.avg_enrolled_per_section * (1 + o.bump) + 0.5) AS INT)) END
         AS section_size_used,
       COALESCE(CAST(m.sections_needed AS INT),
                CAST(CEIL(CAST(o.expected_students AS DOUBLE)
                          / GREATEST(1, CAST(FLOOR(o.avg_enrolled_per_section * (1 + o.bump) + 0.5) AS INT))) AS INT))
         AS sections_needed,
       (m.crs IS NOT NULL) AS split_by_place
FROM sf_line_offer o LEFT JOIN multi m ON m.crs = o.crs AND m.typ = o.typ;

CREATE OR REPLACE TEMPORARY VIEW sf_forecast_totals AS
SELECT
  SUM(CASE WHEN offered_last THEN 1 ELSE 0 END)                  AS lines,
  SUM(CASE WHEN offered_last THEN 0 ELSE 1 END)                  AS not_offered_last,
  SUM(CASE WHEN offered_last THEN filled_t2 ELSE 0 END)          AS filled,
  SUM(CASE WHEN offered_last THEN trend ELSE 0 END)              AS trend,
  SUM(CASE WHEN offered_last THEN expected_students ELSE 0 END)  AS expected,
  SUM(CASE WHEN offered_last THEN seats_to_offer ELSE 0 END)     AS seats_to_offer
FROM sf_forecast_lines;
