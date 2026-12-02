# How the forecast works

This is the specification. Every number the Seat Forecast shows comes from the steps below, in
this order. Each rule has a reason. If you change a rule, the figures will stop matching the
current page, so please raise it with us first.

The three implementations in this repository follow these steps exactly and are tested against
the production page's own output (see [VALIDATION.md](VALIDATION.md)):

| Step | Python | SQL | JavaScript (production) |
|---|---|---|---|
| 1. Population | `python/seat_forecast/population.py` | `sf_term_window` to `sf_population` | (done in Python before the page) |
| 2. Lines | `model.lines` | `sf_lines` | `FP.lines` |
| 3. Trend | `model.project` | `sf_lines` (`projected`) | `SS.project` |
| 4. Seats to offer | `model.plan` | `sf_line_offer` | `FP.plan` |
| 5. Sections and places | `model.plan`, `_by_place` | `sf_forecast_places`, `sf_forecast_lines` | `FP.plan`, `byPlace` |
| 6. Totals | `model.totals` | `sf_forecast_totals` | `FP.totals` |

---

## 1. Which sections count

### 1a. Which terms

- **The newest three Falls with enrollment.** For a forecast of Fall 2027, that is Fall 2024,
  Fall 2025 and Fall 2026. Spring and summer are never mixed in: Fall enrollment is compared
  with Fall enrollment only.
- **A term in session counts.** Fall 2026 is in session when the forecast is built, and its
  enrollment is read as of the latest data pull. The page says so.
- **A planned term never counts.** The next Fall's schedule (Fall 2027) is usually loaded months
  ahead, with seats and no students. Reading it as a year of history would draw a cliff, so it
  is left out.
- **The term's role** is worked out from the day the data was pulled, never from today's date:
  - *planned* if the data was pulled before the term's main session started;
  - *in session* if pulled on or before the term's last day;
  - *completed* otherwise.
- **The main session start** is the most common section start date in that term (on a tie, the
  earlier day). The term's earliest start date is not used, because a few sections start weeks
  early and would make a planned term look as if it were in session.
- **The forecast is for the Fall after the newest of the three.**

### 1b. Seats for sections printed with none

Older exports sometimes show a maximum enrollment of 0 on a section that had students (for
example, cross-listed sections whose seats were set on the group). Dropping them would shrink
earlier Falls and make growth look larger than it was. So, for a section with 0 seats and at
least one student:

- **Cross-listed** (it has a cross-list group code, and the group has a group maximum): the group's
  unclaimed seats are its group maximum minus the seats its members do have. The section gets its
  share of those, in proportion to its enrollment among the group's zero-seat members, rounded
  half to even, and never fewer than its own enrollment.
- **Otherwise**, its seats are its enrollment.

A section with 0 seats and 0 students is left as it is. It did not run, and the next rule drops it.

### 1c. Which sections

1. **Organised class sections with seats.** Instruction types `LEC` (lecture), `SEM` (seminar),
   `LAB` (lab), `LLB` (combined lecture and lab) and `PRA` (practicum), with more than 0 seats.
   Individual instruction (independent study, thesis, dissertation) averages one to four
   students and is not something anyone plans seats for.
2. **Practicums are then left out** (`PRA`: practicum, internship, field placement, clinical
   teaching). They are kept until this point only so that a course's title can come from them.
3. **Two colleges are left out:** `Not stated` (rows with no college) and `Graduate Studies`.
   Each had one tiny section across three Falls.
4. **Online is one campus.** Sections whose modality is `Internet` or `Two-Way Interactive Video`
   get the campus `Online (any campus)`, whatever campus the data names. In real data, online
   sections were coded to the campus that ran them until Fall 2025 and to a single distance
   campus from Fall 2026. Folding them keeps the history comparable.
5. **Blank values** in college, department, title, type, modality or campus read as `Not stated`.

Each counted section then carries:

| Field | Meaning |
|---|---|
| course | `SUBJ-NNNN`, subject and course number joined by a hyphen |
| title | the title the course's **newest** section prints (newest term, then last in the order below) |
| level | from the first digit of the course number: 1-2 Lower-division, 3-4 Upper-division, 5-8 Graduate, otherwise Other |
| session | part of term grouped: `Full term (16 week)`, `1st 8 week`, `2nd 8 week`, `Other session` |
| enrolled, seats | students enrolled; seats offered (maximum enrollment, after 1b) |

**Row order.** Where order matters (it only breaks ties), sections are sorted by subject, course
number, section and call number (CRN), all as text.

---

## 2. Lines: one per course and section type

The forecast's unit is a **line**: a course and section type, such as `BHVR-1010 LEC` or
`CHMS-1030 LAB`. A course with lectures and labs has two lines, because they are planned
separately.

For each line and each of the three Falls: students enrolled (summed over sections), seats and
number of sections. A line that did not run in a Fall has no value (null), not zero.

- **History**: the line's enrollment in each of the three Falls, oldest first, e.g. `[300, 360, 330]`.
- **Offered last Fall**: whether it ran in the newest Fall. Lines that did not are listed (in
  grey on the page) and left out of every total. If the course ran last Fall as a different section
  type, the note says so ("Fall 2026: ran as LLB"), because several courses moved from separate
  lectures and labs to combined lecture-labs.
- **Average enrolled per section**: enrolled divided by sections in the **latest Fall the line ran**
  (students, not seats). Also split into in-person and online, because one large online section
  can lift the average above anything a classroom holds.
- **College, department**: from the line's first section (in the row order above) in the latest
  Fall it ran.

---

## 3. The trend

The expected students next Fall is a straight line through the line's Falls, carried one year on.

1. Put the Falls at x = 0, 1, 2 (oldest to newest). Use only the Falls the line ran.
2. **Weights**: by default the oldest Fall counts once, the next twice and the newest three times
   ("Recent Falls weighted more"). The other option weights every Fall the same ("All Falls
   weighted equally").
3. Fit a weighted least-squares line: with weights w, mean x̄ = Σwx / Σw, mean ȳ = Σwy / Σw,
   slope = Σw(x - x̄)(y - ȳ) / Σw(x - x̄)², or 0 if the denominator is 0.
4. Read it at x = 3 (one step past the newest Fall): **ŷ = ȳ + slope × (3 - x̄)**.
5. **Hold it within 25% of the latest value** (`maxSwing`): no more than latest × 1.25 and no
   less than latest × 0.75. The latest value is the newest Fall the line ran, not
   necessarily last Fall.
6. **Never below 0.**
7. A line with only one Fall projects that Fall's value.
8. **Round to whole students, halves up** (2.5 becomes 3).

**Why recent-weighted.** Equal weights let an old jump drag the projection. Example:
history 300, 360, 330 (an invented course). Equal weights project **360**, above last Fall, after a
drop. Recent weights project **345**. A course growing by the same amount every year projects the same either way.
A three-year average (lags any growing course) and a curve through three points (went negative
for many courses) were tried and rejected.

**Why the 25% band.** Three points are few. The band stops one unusual year from producing a
forecast nobody would schedule.

---

## 4. Seats to offer

    expected students = round_half_up( trend × (1 + growth) )
    seats to offer    = ceiling( expected students ÷ fill target )

- **Growth** (default 0%, range 0 to 10%) is a single campus-wide assumption added on top of each
  course's own trend.
- **Fill target** (default 85%, range 60 to 100%) leaves headroom: 85 expected students at 85%
  fill need 100 seats. Guidance shown on the page: majors usually 75 to 85%, general education
  85 to 90%.
- Use floating-point division here, not exact decimals. The production page uses doubles, and at
  a 70% fill 21 ÷ 0.7 is 30.000000000000004, which rounds up to 31.

---

## 5. Sections needed, and courses taught in several places

**Section size** = round_half_up( average enrolled per section × (1 + bump) ), at least 1.
**Sections needed** = ceiling( expected students ÷ section size ).

- **Bump** ("Raise section size", default 10%, range 0 to 20%) lets a department plan slightly
  fuller sections than last Fall's average.
- Sections are worked from **expected students**, not from seats to offer. The section size
  counts students, so dividing seats by it would count the fill headroom twice.

**Places.** A line taught in more than one place gets a row per place. A place is the campus
(online already folded into `Online (any campus)`), plus the modality when a campus taught it
other than face to face, e.g. `Metro Center, Hybrid`.

For a line that ran in **two or more places last Fall**:

1. The trend stays the line's own, over all places together, so totals do not change. A place
   with one or two Falls of history is never trended on its own few points.
2. Its expected students and seats to offer are each **shared out over last Fall's places in
   proportion to each place's enrollment last Fall** (by seats if nobody enrolled; equally if
   neither). The shares are whole numbers by largest remainder: round each share down, then
   give the leftover units one at a time to the largest fractional parts (ties to the place
   listed first). The parts always add back to the line's figure.
3. Each place's sections are worked from its own share at **its own** average section size: an
   online section of 50 and a satellite section of 12 are not averaged to 31.
4. The line's sections needed are the **sum of its places'**.
5. Places are listed largest first: by last Fall's enrollment, then by sections, then by name.
   A place not used last Fall is shown and gets nothing.

A line in one place uses its own average section size directly.

---

## 6. Totals

Over lines **offered last Fall** only: number of lines, seats filled last Fall, trend, expected
students, and seats to offer. Each total is the sum of its column. The headline reads:
"[scope] filled **X** seats in Fall 2026. For Fall 2027, offer about **Y** total seats."

Because every line is trended and capped on its own, the sum of line trends is not the same as
one trend through the total. This is intended: the forecast is built up from courses.

---

## Filters

The page filters by college, department, campus, modality and level (exact match), and can hide
`LAB` lines (`LLB` always shows, since hiding it would hide a lecture). **Filters apply to
sections before step 2**, so a filtered line's history is only the filtered sections' history.
Filtering to the online campus, for example, trends online enrollment on its own. This is why
a filtered forecast has to be recomputed rather than taken from the unfiltered table.

## What it does not know

The page says this too: it is a starting point. It does not know about program changes, new
faculty, catalog changes or a course a degree plan now requires. Department heads adjust from it.
