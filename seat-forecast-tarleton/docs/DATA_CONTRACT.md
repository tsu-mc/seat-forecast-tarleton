# Data contract

The forecast reads two tables. The sample files in `sample_data/` are in exactly this shape, so
the quickest check of a mapping is to load your data into the same columns and run the tests.

Names here are the names the SQL and Python expect. Map your source columns to them in a view.

## Table 1: `terms` (one row per term)

| Column | Type | Required | Meaning |
|---|---|---|---|
| `term` | string | yes | Term name, `"<Season> <Year>"`, e.g. `Fall 2026`. Joins to `sections.term`. |
| `season` | string | yes | `Fall`, `Spring` or `Summer`. Only `Fall` is read. |
| `year` | int | yes | e.g. `2026`. |
| `term_start` | date | yes | First day of the term. Used only if no section in the term has a start date. |
| `term_end` | date | yes | Last day of the term. |
| `data_as_of` | date | yes | The day the term's section data was pulled from the source system. For a live feed, the day of the latest refresh. |

`data_as_of` decides whether a term is planned, in session or completed (see METHOD 1a). With a
live feed, the in-session Fall's `data_as_of` is the refresh date and its enrollment is that
day's. A finished Fall's data should be its final (end of term) state.

Include at least the three most recent Falls with enrollment. More is fine: older terms are
ignored. Include the planned Fall too if you have it. It is recognised and left out.

## Table 2: `sections` (one row per section per term)

One row per section (call number / CRN) per term, in its latest state. If your source keeps
daily snapshots, take the newest snapshot of each term.

**Required by the forecast**

| Column | Type | Meaning | Example |
|---|---|---|---|
| `term` | string | Term name as in `terms.term` | `Fall 2026` |
| `subject` | string | Subject code | `BHVR` |
| `course_number` | **string** | Catalog number. Text, not a number. | `1010` |
| `section` | **string** | Section code. Text: `001` is not `1`. | `001`, `501` |
| `crn` | **string** | Call number, unique within the term | `71234` |
| `title` | string | Course title as printed on the section | `Why People Do What They Do` |
| `college` | string | College offering the section | `Education & Behavioral Sciences` |
| `department` | string | Department | `Behavioral Sciences` |
| `campus` | string | Campus as recorded | `Main Campus` |
| `lec_method` | string | Modality / instruction method | `Face-to-face`, `Internet`, `Hybrid`, `Two-Way Interactive Video` |
| `inst_type` | string | Instruction (schedule) type code | `LEC`, `LAB`, `LLB`, `SEM`, `PRA`, `IND` |
| `max_enrolment` | int | Seats offered (maximum enrollment / cap) | `40` |
| `enrolled` | int | Students enrolled now (final count for a finished term) | `37` |
| `start_date` | date | Section start date (used to find the term's main start) | `2026-08-24` |

**Used if present**

| Column | Type | Meaning |
|---|---|---|
| `cross_list` | string | Cross-list group code, blank if not cross-listed. Used only to give seats to zero-seat sections (METHOD 1b). |
| `cross_list_max_enrolment` | int | The cross-list group's combined maximum. |
| `part_of_term` | string | Part of term label, e.g. `Full 16 week term`, `1st 8 week`. Feeds the session field only. |

**In the sample file but not read by the forecast** (they come from the same export and help
other tools): `building_code`, `room_code`, `end_date`, `days`, `start_min`, `end_min`,
`room_capacity`, `available_seats`, `instructor`, `link_identifier`, `status`, `approval`,
`meeting_pattern_1` to `_5`, `credit_hours`, `sch_generated`. Instructor is blank in the sample. The
forecast never needs it, and it should not be brought into the app.

## Values the rules depend on

These literal values appear in the method. If your source spells them differently, map them in
the view, or change the settings and the SQL in one place:

| Where | Values |
|---|---|
| `inst_type` counted | `LEC`, `SEM`, `LAB`, `LLB`, `PRA` (then `PRA` is left out) |
| `lec_method` treated as online | `Internet`, `Two-Way Interactive Video` |
| `lec_method` treated as plain in-person | `Face-to-face` |
| `college` left out | `Not stated` (blank), `Graduate Studies` |
| `season` | `Fall` |

## What is not in the data, on purpose

- **No student records.** Every figure is a count per section. Nothing identifies a student.
- **No instructor names are needed.**
- Schedule data, not census-certified counts. The in-session Fall moves until the term ends.

## Sample data

`sample_data/` holds an **invented** university ("Example State University"): 3 completed or
in-session Falls (2024 to 2026) and a planned Fall 2027, 3,214 sections in all (2,281 of them
are counted by the forecast). Colleges,
departments, subjects, courses, titles and campuses are made up. Subject codes were checked
against the real data to make sure none is a real one. It has the cases the method handles: courses
in several places, a course not offered last Fall, a lecture that became a combined lecture-lab,
practicums and independent study that are left out, a "Not stated" college, sections printed
with zero seats, a cross-listed pair, and a planned term with nobody enrolled.
