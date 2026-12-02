/* `project`, the trend line the Seat Forecast uses, taken unchanged from the production page's
   section_size_calc.js (the rest of that file serves a different tool and is left out).

   project(values, swing, weights): a weighted least-squares line through the values that are not
   null (x = 0, 1, 2 ...), read one step past the last term (x = values.length), then held within
   `swing` of the latest value and never below 0. weights null = every point weighted equally. */
(function (root) {
  const sum = (a, f) => a.reduce((n, x) => n + f(x), 0);

  function project(values, swing = 0.25, weights = null) {
    const pts = values.map((v, i) => [i, v, weights ? weights[i] : 1]).filter(([, v]) => v != null);
    if (!pts.length) return null;
    const last = pts[pts.length - 1][1];
    if (pts.length === 1) return last;
    const sw = sum(pts, p => p[2]);
    const mx = sum(pts, p => p[2] * p[0]) / sw, my = sum(pts, p => p[2] * p[1]) / sw;
    const sxx = sum(pts, p => p[2] * (p[0] - mx) ** 2);
    const slope = sxx ? sum(pts, p => p[2] * (p[0] - mx) * (p[1] - my)) / sxx : 0;
    const next = my + slope * (values.length - mx);
    return Math.max(0, Math.min(last * (1 + swing), Math.max(last * (1 - swing), next)));
  }

  const SS = { project };
  if (typeof module !== "undefined" && module.exports) module.exports = SS;
  else root.SS = SS;
})(typeof window !== "undefined" ? window : globalThis);
