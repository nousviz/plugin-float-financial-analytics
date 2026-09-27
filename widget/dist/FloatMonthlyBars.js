// FloatMonthlyBars.tsx
import { useEffect, useMemo, useState } from "/api/widget-runtime/react.js";
import { jsx, jsxs } from "/api/widget-runtime/react-jsx-runtime.js";
function asNumber(x) {
  if (typeof x === "number" && Number.isFinite(x)) return x;
  if (typeof x === "string") {
    const n = Number(x);
    return Number.isFinite(n) ? n : 0;
  }
  return 0;
}
function fmtMoney(n) {
  return n.toLocaleString(void 0, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function fmtAxis(n) {
  const a = Math.abs(n);
  if (a >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${(n / 1e3).toFixed(a >= 1e4 ? 0 : 1)}k`;
  return Math.round(n).toString();
}
function monthLabel(p) {
  const [y, m] = p.split("-");
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const i = Number(m) - 1;
  return i >= 0 && i < 12 ? `${names[i]} ${y.slice(2)}` : p;
}
function Chart({ series }) {
  const [hover, setHover] = useState(null);
  const W = 640;
  const H = 180;
  const padL = 44;
  const padB = 22;
  const padT = 8;
  const innerW = W - padL - 8;
  const innerH = H - padB - padT;
  const max = Math.max(0, ...series.values);
  const min = Math.min(0, ...series.values);
  const span = max - min || 1;
  const n = series.values.length;
  const slot = innerW / Math.max(n, 1);
  const barW = Math.max(2, slot * 0.7);
  const y = (v) => padT + (max - v) / span * innerH;
  const labelEvery = Math.max(1, Math.ceil(n / 8));
  const latest = series.values[n - 1] ?? 0;
  return /* @__PURE__ */ jsxs("div", { style: { minWidth: 0 }, children: [
    /* @__PURE__ */ jsxs("div", { style: { display: "flex", alignItems: "baseline", gap: 8, marginBottom: 4 }, children: [
      /* @__PURE__ */ jsx("span", { style: { fontWeight: 600, color: "hsl(var(--foreground))" }, children: series.key }),
      /* @__PURE__ */ jsx("span", { style: { fontSize: 12, color: "hsl(var(--muted-foreground))" }, children: hover !== null ? `${monthLabel(series.periods[hover])}: ${fmtMoney(series.values[hover])}` : `Latest ${monthLabel(series.periods[n - 1] ?? "")}: ${fmtMoney(latest)}` })
    ] }),
    /* @__PURE__ */ jsxs("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": `Monthly totals in ${series.key}`, children: [
      [max, (max + min) / 2, min].map((v, i) => /* @__PURE__ */ jsxs("g", { children: [
        /* @__PURE__ */ jsx("line", { x1: padL, x2: W - 8, y1: y(v), y2: y(v), stroke: "hsl(var(--border))", strokeWidth: 1 }),
        /* @__PURE__ */ jsx("text", { x: padL - 6, y: y(v) + 4, textAnchor: "end", fontSize: 10, fill: "hsl(var(--muted-foreground))", children: fmtAxis(v) })
      ] }, i)),
      series.values.map((v, i) => {
        const x = padL + i * slot + (slot - barW) / 2;
        const top = Math.min(y(v), y(0));
        const h = Math.max(1, Math.abs(y(v) - y(0)));
        return /* @__PURE__ */ jsxs("g", { onMouseEnter: () => setHover(i), onMouseLeave: () => setHover(null), children: [
          /* @__PURE__ */ jsx("rect", { x: padL + i * slot, y: padT, width: slot, height: innerH, fill: "transparent" }),
          /* @__PURE__ */ jsx(
            "rect",
            {
              x,
              y: top,
              width: barW,
              height: h,
              rx: 2,
              fill: "hsl(var(--primary))",
              opacity: hover === null || hover === i ? 1 : 0.45
            }
          ),
          i % labelEvery === 0 && /* @__PURE__ */ jsx("text", { x: x + barW / 2, y: H - 6, textAnchor: "middle", fontSize: 10, fill: "hsl(var(--muted-foreground))", children: monthLabel(series.periods[i]) })
        ] }, series.periods[i]);
      })
    ] })
  ] });
}
function FloatMonthlyBars(props) {
  const config = props.config;
  const {
    query,
    title,
    period_key = "month",
    series_key = "currency",
    value_key = "total",
    engine = "postgres",
    empty_text = "No data yet. Run a sync from the Settings tab."
  } = config;
  const [rows, setRows] = useState([]);
  const [error, setError] = useState(null);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let cancelled = false;
    if (!query) {
      setError("No query configured");
      setLoaded(true);
      return;
    }
    window.NousViz.widgets.apiFetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql: query, engine })
    }).then(async (r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    }).then((data) => {
      if (cancelled) return;
      const dataRows = data?.rows ?? (Array.isArray(data) ? data : []);
      setRows(dataRows);
      setLoaded(true);
    }).catch((e) => {
      if (cancelled) return;
      setError(e.message);
      setLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, [query, engine]);
  const series = useMemo(() => {
    const groups = /* @__PURE__ */ new Map();
    for (const r of rows) {
      const k = String(r[series_key] ?? "");
      const p = String(r[period_key] ?? "");
      if (!k || !p) continue;
      if (!groups.has(k)) groups.set(k, /* @__PURE__ */ new Map());
      const g = groups.get(k);
      g.set(p, (g.get(p) ?? 0) + asNumber(r[value_key]));
    }
    return Array.from(groups.entries()).map(([key, g]) => {
      const periods = Array.from(g.keys()).sort();
      return { key, periods, values: periods.map((p) => g.get(p) ?? 0) };
    }).sort((a, b) => a.key.localeCompare(b.key));
  }, [rows, period_key, series_key, value_key]);
  return /* @__PURE__ */ jsxs("div", { className: "bg-card border border-border rounded-lg p-4", style: { colorScheme: "light dark" }, children: [
    title && /* @__PURE__ */ jsx("div", { className: "text-sm font-medium mb-3 text-foreground", children: title }),
    !loaded && /* @__PURE__ */ jsx("div", { className: "text-xs text-muted-foreground", children: "Loading\u2026" }),
    loaded && error && /* @__PURE__ */ jsxs("div", { className: "text-xs", style: { color: "hsl(var(--destructive))" }, children: [
      "Query failed: ",
      error
    ] }),
    loaded && !error && series.length === 0 && /* @__PURE__ */ jsx("div", { className: "text-xs text-muted-foreground", children: empty_text }),
    loaded && !error && series.length > 0 && /* @__PURE__ */ jsx("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }, children: series.map((s) => /* @__PURE__ */ jsx(Chart, { series: s }, s.key)) })
  ] });
}
export {
  FloatMonthlyBars as default
};
