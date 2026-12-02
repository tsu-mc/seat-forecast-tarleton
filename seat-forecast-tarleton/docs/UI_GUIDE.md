# The screen

`ui_reference/seat-forecast-demo.html` is the **production page**, rendered by the production
code from the invented sample data. Open it in a browser. Everything works offline, including
the sliders, filters, sorting and CSV download. Build to match it.

Users are department heads and deans planning next Fall's schedule, most of them not analysts.
The page's purpose is one question: *how many seats should each course offer next Fall?*

## From top to bottom

1. **Masthead.** Title "Fall 2027 Seat Forecast" (the term comes from the data). Data line: each
   term that can still change, with the day its data is from (e.g. "Fall 2026 enrollment as of
   6 Nov 2026 · Fall 2024 and Fall 2025 are final"), then when the page was refreshed. Light/dark toggle.
2. **Filters.** College, Department, Campus, Modality, Level, and Clear. Each list only offers
   values that exist under the other choices.
3. **Assumptions.**
   - *Enrollment growth* slider, 0 to 10%, hint "Added on top of each course's trend."
   - *Fill seats to* slider, 60 to 100%, hint "Major courses usually 75–85%; gen ed courses 85–90%."
   - *Include lab sections* checkbox; *Show each campus and online* checkbox.
   - *Trend*: "Recent Falls weighted more" (default) / "All Falls weighted equally".
4. **The answer**, in large type, updated live:
   "[Scope] filled **17,678** seats in Fall 2026. For Fall 2027, offer about **21,514** total seats."
   Scope is the department, else the college, else the university, plus campus/modality/level if
   chosen. Under it, one sentence on how it was worked out, and: "It is a starting point: it does
   not know about program changes, new faculty, or a course a degree plan now requires."
5. **Table bar.** "Find a course" search (course code or title), a row count, **Download CSV**.
6. **Table**, one row per line, sortable by every column:
   course and title · type · seats filled in each of the three Falls · avg enrolled per section
   (with the in-person / online split and section counts) · **total seats** for next Fall (expected
   students under it) · **sections needed** (with the section size used). The *Raise section size*
   slider (0 to 20%, default 10%) sits in that column's header, beside the figures it changes.
   - Lines in 2+ places expand into a row per place under the course.
   - Lines not offered last Fall are grey, with the note, and are not in the total.
7. **"How total seats are worked out"**, collapsed: the notes in plain language. Their content is
   METHOD.md, in the words users see.

## The CSV download

Named `fall-2027-seat-forecast[-department].csv`. Columns: Course, Title, Type, Where, College,
Department, one "seats filled" column per Fall, Avg enrolled per section (latest Fall), Sections
(latest Fall), In person: avg enrolled (sections), Online: avg enrolled (sections), Avg enrolled
from, Projected seat need for Fall 2027 (with the fill, growth and trend in the heading),
Enrolled per section (+bump%), Sections needed, Note. A course in several places is an
"All (total)" row followed by one row per place, so summing a column over every row would count
it twice.

## Requirements carried over

- **Accessibility: WCAG 2.1 AA** is required (public university web content, behind a login or not):
  contrast 4.5:1 in both themes, every control labelled, sortable headers as buttons with
  `aria-sort`, the answer in an `aria-live` region, visible focus, usable at 320px wide with the
  table in its own labelled scroll region.
- **Speed.** Sliders and filters update the answer at once (the reference recomputes everything
  in the browser in milliseconds for ~2,300 sections; real data is a few times larger).
- **No student-level data** and no instructor names on the page or in the CSV.
