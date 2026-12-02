/* Fall Seat Forecast: the model, exactly as the production page runs it.
   Copied from the live page's script with its comments removed (they cite real courses and
   figures); the code is unchanged. docs/METHOD.md explains every step and why.

   Use in node:   const FP = require("./fall_planner_calc.js");
   Needs section_size_calc.js beside it (for `project`, the trend). Checked by run_check.js. */
(function (root) {
  const SS = typeof module !== "undefined" && module.exports ? require("./section_size_calc.js") : root.SS;
  const sum = (a, f) => a.reduce((n, x) => n + f(x), 0);

  const ONLINE = "Online (any campus)";
  const REMOTE = ["Internet", "Two-Way Interactive Video"];
  const onlineCampus = rows => rows.map(r => (REMOTE.includes(r.mod) ? { ...r, cmp: ONLINE } : r));

  const place = r => (REMOTE.includes(r.mod) || r.mod === "Face-to-face" || !r.mod ? r.cmp : r.cmp + ", " + r.mod);

  const RECENT = n => Array.from({ length: n }, (_, i) => i + 1);

  const split = p => (p.sections ? { size: p.enrolled / p.sections, n: p.sections } : null);

  function lines(byTerm) {
    const key = r => r.crs + "|" + r.typ;
    const per = byTerm.map(rows => {
      const m = new Map();
      rows.forEach(r => {
        const o = m.get(key(r)) || { crs: r.crs, ttl: r.ttl, typ: r.typ, col: r.col, dep: r.dep, enrolled: 0, seats: 0, sections: 0,
          inPerson: { enrolled: 0, sections: 0 }, online: { enrolled: 0, sections: 0 }, at: new Map() };
        o.enrolled += r.enr;
        o.seats += r.cap;
        o.sections++;
        const w = place(r), p = o.at.get(w) || { enrolled: 0, seats: 0, sections: 0 };
        p.enrolled += r.enr; p.seats += r.cap; p.sections++;
        o.at.set(w, p);
        const part = REMOTE.includes(r.mod) ? o.online : o.inPerson;
        part.enrolled += r.enr;
        part.sections++;
        m.set(key(r), o);
      });
      return m;
    });
    const base = per[per.length - 1] || new Map();
    const keys = new Set();
    per.forEach(m => m.forEach((_, k) => keys.add(k)));
    return [...keys].map(k => {
      const seen = per.map(m => m.get(k) || null);
      const latest = seen.filter(Boolean).pop();
      const from = seen.lastIndexOf(latest);
      const now = seen[seen.length - 1];
      return {
        key: k, crs: latest.crs, ttl: latest.ttl, typ: latest.typ, col: latest.col, dep: latest.dep,
        hist: seen.map(x => (x ? x.enrolled : null)),
        offeredLast: !!now,

        sizeLast: latest.enrolled / latest.sections, sectionsLast: latest.sections, sizeFrom: from,

        inPerson: split(latest.inPerson), online: split(latest.online),
        elsewhere: now ? null : [...base.values()].filter(x => x.crs === latest.crs).map(x => x.typ),
        places: places(seen),
      };
    });
  }

  function places(seen) {
    const names = new Set();
    seen.forEach(x => x && x.at.forEach((_, w) => names.add(w)));
    const now = seen[seen.length - 1];
    return [...names].map(where => {
      const at = seen.map(x => (x && x.at.get(where)) || null);
      const latest = at.filter(Boolean).pop();
      const p = now && now.at.get(where);
      return {
        where, hist: at.map(x => (x ? x.enrolled : null)), offeredLast: !!p,
        enrolledLast: p ? p.enrolled : 0, seatsLast: p ? p.seats : 0,
        sizeLast: latest.enrolled / latest.sections, sectionsLast: latest.sections, sizeFrom: at.lastIndexOf(latest),
      };
    }).sort((a, b) => b.enrolledLast - a.enrolledLast || b.sectionsLast - a.sectionsLast || a.where.localeCompare(b.where));
  }

  function apportion(total, weights) {
    const w = weights.some(x => x > 0) ? weights : weights.map(() => 1);
    const all = sum(w, x => x);
    const raw = w.map(x => (total * x) / all);
    const out = raw.map(Math.floor);
    let left = total - sum(out, x => x);
    raw.map((x, i) => [x - out[i], i]).sort((a, b) => b[0] - a[0] || a[1] - b[1])
      .forEach(([, i]) => { if (left > 0) { out[i]++; left--; } });
    return out;
  }

  function plan(list, S) {
    const swing = S.maxSwing == null ? 0.25 : S.maxSwing;
    return list.map(c => {
      const trend = Math.round(SS.project(c.hist, swing, S.trend === "equal" ? null : RECENT(c.hist.length)));
      const expected = Math.round(trend * (1 + S.growth));
      const toOffer = Math.ceil(expected / S.fill);
      const at = byPlace(c, expected, toOffer, S.bump || 0);
      const sections = at
        ? { size: null, n: sum(at.filter(p => p.offeredLast), p => p.sections.n) }
        : sectionsFor(expected, c.sizeLast, S.bump || 0);
      return { ...c, trend, expected, grown: expected - trend, toOffer, sections, places: at || c.places };
    });
  }

  function byPlace(c, expected, toOffer, bump) {
    const on = c.places.filter(p => p.offeredLast);
    if (on.length < 2) return null;
    const by = on.some(p => p.enrolledLast > 0) ? on.map(p => p.enrolledLast) : on.map(p => p.seatsLast);
    const e = apportion(expected, by), o = apportion(toOffer, by);
    return c.places.map(p => {
      const i = on.indexOf(p);
      return i < 0 ? { ...p, expected: null, toOffer: null, sections: null }
        : { ...p, expected: e[i], toOffer: o[i], sections: sectionsFor(e[i], p.sizeLast, bump) };
    });
  }

  function sectionsFor(students, avg, bump) {
    const size = Math.max(1, Math.round(avg * (1 + bump)));
    return { size, n: Math.ceil(students / size) };
  }

  function totals(planned) {
    const on = planned.filter(c => c.offeredLast);
    return {
      lines: on.length,
      notLast: planned.length - on.length,
      filled: sum(on, c => c.hist[c.hist.length - 1]),
      trend: sum(on, c => c.trend),
      expected: sum(on, c => c.expected),
      grown: sum(on, c => c.grown),
      toOffer: sum(on, c => c.toOffer),
    };
  }

  const FP = { lines, plan, totals, onlineCampus, ONLINE, place, apportion };
  if (typeof module !== "undefined" && module.exports) module.exports = FP;
  else root.FP = FP;
})(typeof window !== "undefined" ? window : globalThis);
