// FloatHome.tsx
import { useCallback, useEffect, useRef, useState } from "/api/widget-runtime/react.js";

// _float_shared.ts
var T = {
  card: "hsl(var(--card))",
  cardForeground: "hsl(var(--card-foreground))",
  foreground: "hsl(var(--foreground))",
  muted: "hsl(var(--muted-foreground))",
  border: "hsl(var(--border))",
  primary: "hsl(var(--primary))"
};
var POSITIVE = "hsl(152 55% 45%)";
var NEGATIVE = "hsl(358 62% 56%)";
var WARN = "hsl(38 80% 48%)";
var SOFT = "hsl(var(--primary) / 0.14)";
var FILL = "hsl(var(--muted-foreground) / 0.12)";
var panelStyle = {
  background: T.card,
  color: T.cardForeground,
  border: `1px solid ${T.border}`,
  borderRadius: "0.5rem",
  padding: "1rem",
  colorScheme: "light dark"
};

// FloatHome.tsx
import { Fragment, jsx, jsxs } from "/api/widget-runtime/react-jsx-runtime.js";
var PAGE = 50;
var PERIOD_LABEL = { 30: "last 30 days", 90: "last 90 days", 365: "last 12 months", 0: "all time" };
var KIND_LABEL = { card: "Card", in: "Money in", out: "Money out", fx: "Converted" };
var KIND_COLOR = { card: NEGATIVE, in: POSITIVE, out: NEGATIVE, fx: T.primary };
var FLAG_LABEL = {
  nofile: "No receipt",
  file: "Has receipt",
  review: "Still in review",
  foreign: "Charged in another currency"
};
var BY_LABEL = { merchant: "Merchant", category: "Category", person: "Person", card: "Card" };
var STAGE_LABEL = { IN_REVIEW: "In review", READY_TO_EXPORT: "Ready to export", EXPORTED: "Exported" };
function money(value, currency, digits = 2) {
  if (value === null || value === void 0 || !Number.isFinite(Number(value))) return "\u2014";
  const n = Number(value);
  try {
    return new Intl.NumberFormat(void 0, {
      // "symbol", not "narrowSymbol": a Canadian and a US dollar must not look alike.
      style: "currency",
      currency: currency ?? "XXX",
      currencyDisplay: "symbol",
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    }).format(n);
  } catch {
    return `${n.toLocaleString(void 0, { minimumFractionDigits: digits, maximumFractionDigits: digits })} ${currency ?? ""}`.trim();
  }
}
function shortDate(iso) {
  if (!iso) return "\u2014";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "\u2014";
  const sameYear = d.getFullYear() === (/* @__PURE__ */ new Date()).getFullYear();
  return d.toLocaleDateString(void 0, sameYear ? { month: "short", day: "numeric" } : { month: "short", day: "numeric", year: "numeric" });
}
function ago(iso) {
  if (!iso) return "never";
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 6e4));
  if (mins < 60) return `${mins} min ago`;
  if (mins < 48 * 60) return `${Math.round(mins / 60)} h ago`;
  return `${Math.round(mins / 1440)} days ago`;
}
var accountName = (a) => a.type === "CREDIT" ? "Credit account" : a.type === "DEBIT" ? "Cash account" : "Account";
var sign = (t) => t.kind === "in" || t.kind === "fx" && t.fx_in ? "+" : "\u2212";
function Trend({ points, now, color }) {
  const w = 200, h = 36, end = Date.now(), start = end - 90 * 864e5;
  const series = points.map((p) => ({ t: Math.max(start, new Date(p.day).getTime()), v: Number(p.value) }));
  if (now !== null) series.push({ t: end, v: now });
  if (series.length < 2) {
    return /* @__PURE__ */ jsx("svg", { viewBox: `0 0 ${w} ${h}`, preserveAspectRatio: "none", className: "fh-spark", "aria-hidden": "true", children: /* @__PURE__ */ jsx("line", { x1: "0", x2: w, y1: h / 2, y2: h / 2, stroke: T.border, strokeWidth: "1.5", strokeDasharray: "4 4", vectorEffect: "non-scaling-stroke" }) });
  }
  const lo = Math.min(...series.map((s) => s.v)), hi = Math.max(...series.map((s) => s.v)), span = hi - lo || 1;
  const x = (t) => (t - start) / (end - start) * w;
  const y = (v) => h - 4 - (v - lo) / span * (h - 10);
  let d = `M${x(series[0].t).toFixed(1)} ${y(series[0].v).toFixed(1)}`;
  for (let i = 1; i < series.length; i++) d += ` H${x(series[i].t).toFixed(1)} V${y(series[i].v).toFixed(1)}`;
  const last = series[series.length - 1];
  return /* @__PURE__ */ jsxs("svg", { viewBox: `0 0 ${w} ${h}`, preserveAspectRatio: "none", className: "fh-spark", "aria-hidden": "true", children: [
    /* @__PURE__ */ jsx("path", { d: `${d} V${h} H${x(series[0].t).toFixed(1)} Z`, fill: color, opacity: "0.12" }),
    /* @__PURE__ */ jsx("path", { d, fill: "none", stroke: color, strokeWidth: "1.6", vectorEffect: "non-scaling-stroke" }),
    /* @__PURE__ */ jsx("circle", { cx: x(last.t) - 2, cy: y(last.v), r: "2.6", fill: color })
  ] });
}
function Flow({ flow, currency }) {
  const months = [];
  const by = new Map(flow.map((f) => [f.month, f]));
  const now = /* @__PURE__ */ new Date();
  for (let k = 11; k >= 0; k--) {
    const d = new Date(now.getFullYear(), now.getMonth() - k, 1);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    const f = by.get(key);
    months.push({ key, label: d.toLocaleDateString(void 0, { month: "short" }), i: Number(f?.money_in ?? 0), o: Number(f?.money_out ?? 0) });
  }
  const max = Math.max(1, ...months.map((m) => Math.max(m.i, m.o)));
  const w = 720, h = 300, mid = 150, step = w / 12, bw = 24, sc = 120 / max;
  const net = months.map((m, i) => `${i ? "L" : "M"}${(i * step + step / 2).toFixed(1)} ${(mid - (m.i - m.o) * sc).toFixed(1)}`).join(" ");
  return /* @__PURE__ */ jsxs("svg", { viewBox: `0 0 ${w} ${h}`, className: "fh-flow", role: "img", "aria-label": `Money in and out by month, in ${currency}`, children: [
    /* @__PURE__ */ jsx("line", { x1: "0", x2: w, y1: mid, y2: mid, stroke: T.border }),
    /* @__PURE__ */ jsxs("text", { x: "0", y: mid - 124, fontSize: "10", fill: T.muted, children: [
      money(max, currency, 0),
      " in"
    ] }),
    /* @__PURE__ */ jsxs("text", { x: "0", y: mid + 132, fontSize: "10", fill: T.muted, children: [
      money(max, currency, 0),
      " out"
    ] }),
    months.map((m, i) => {
      const cx = i * step + step / 2;
      return /* @__PURE__ */ jsxs("g", { children: [
        /* @__PURE__ */ jsx("title", { children: `${m.label}: in ${money(m.i, currency, 0)}, out ${money(m.o, currency, 0)}, net ${money(m.i - m.o, currency, 0)}` }),
        /* @__PURE__ */ jsx("rect", { x: cx - step / 2, y: "0", width: step, height: h, fill: "transparent" }),
        /* @__PURE__ */ jsx("rect", { x: cx - bw / 2, y: mid - m.i * sc, width: bw, height: m.i * sc, rx: "2", fill: POSITIVE, opacity: "0.85" }),
        /* @__PURE__ */ jsx("rect", { x: cx - bw / 2, y: mid, width: bw, height: m.o * sc, rx: "2", fill: NEGATIVE, opacity: "0.85" }),
        /* @__PURE__ */ jsx("text", { x: cx, y: h - 6, textAnchor: "middle", fontSize: "11", fill: T.muted, children: m.label })
      ] }, m.key);
    }),
    /* @__PURE__ */ jsx("path", { d: net, fill: "none", stroke: T.primary, strokeWidth: "2" }),
    months.map((m, i) => /* @__PURE__ */ jsx("circle", { cx: i * step + step / 2, cy: mid - (m.i - m.o) * sc, r: i === 11 ? 4 : 2.5, fill: T.primary }, m.key))
  ] });
}
var CSS = `
.fh { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; color: ${T.foreground}; font-size: 14px; }
.fh * { box-sizing: border-box; }
.fh-num { font-variant-numeric: tabular-nums; font-feature-settings: "tnum"; }
.fh-muted { color: ${T.muted}; }
.fh-small { font-size: 12.5px; }
.fh-h { font-size: 14px; font-weight: 600; margin: 0; }
.fh-head { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: baseline; justify-content: space-between; }
.fh-summary { display: grid; gap: 12px; grid-template-columns: minmax(240px, 1.3fr) repeat(4, minmax(140px, 1fr)); }
.fh-big { font-size: 32px; font-weight: 500; line-height: 1.15; margin: 6px 0 4px; letter-spacing: -0.01em; }
.fh-tile-v { font-size: 20px; margin: 6px 0 2px; }
.fh-accounts { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); }
.fh-spark { display: block; width: 100%; height: 36px; margin-top: 8px; }
.fh-two { display: grid; gap: 12px; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); align-items: start; }
.fh-flow { display: block; width: 100%; height: auto; margin-top: 8px; }
.fh-legend { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 6px; }
.fh-legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
.fh-attn { display: grid; gap: 8px; margin-top: 12px; }
.fh-attn button { display: flex; justify-content: space-between; gap: 12px; align-items: center; width: 100%; text-align: left; font: inherit;
  color: inherit; background: ${FILL}; border: 1px solid ${T.border}; border-left: 3px solid ${WARN}; border-radius: 8px; padding: 9px 12px; cursor: pointer; }
.fh-bars { display: grid; gap: 9px; margin-top: 12px; }
.fh-bars .row { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 12px; }
.fh-bars .row > span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fh-bars .t { height: 5px; grid-column: 1 / -1; background: ${FILL}; border-radius: 3px; }
.fh-bars .t i { display: block; height: 100%; background: ${T.primary}; border-radius: 3px; }
.fh-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 12px 0 10px; }
.fh-search { flex: 1 1 260px; min-width: 200px; font: inherit; padding: 8px 12px; border-radius: 8px; border: 1px solid ${T.border};
  background: transparent; color: inherit; }
.fh-seg { display: inline-flex; flex-wrap: wrap; border: 1px solid ${T.border}; border-radius: 8px; overflow: hidden; }
.fh-seg button { font: inherit; font-size: 13px; padding: 5px 10px; border: 0; background: none; color: ${T.muted}; cursor: pointer; }
.fh-seg button + button { border-left: 1px solid ${T.border}; }
.fh-seg button[aria-pressed="true"], .fh-chip[aria-pressed="true"] { background: ${SOFT}; color: ${T.primary}; font-weight: 500; }
.fh-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.fh-chip { font: inherit; font-size: 13px; padding: 4px 10px; border-radius: 999px; border: 1px solid ${T.border}; background: none; color: ${T.muted}; cursor: pointer; }
.fh-chip[aria-pressed="true"] { border-color: ${T.primary}; }
.fh button:focus-visible, .fh input:focus-visible, .fh tr:focus-visible, .fh a:focus-visible { outline: 2px solid ${T.primary}; outline-offset: 2px; }
.fh-scroll { overflow-x: auto; margin-top: 10px; }
.fh-headtools { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.fh-menu { margin-top: 10px; border: 1px solid ${T.border}; border-radius: 8px; overflow: hidden; }
.fh-menu button { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 2px 12px; width: 100%; text-align: left; font: inherit; font-size: 13px; padding: 8px 12px; border: 0; border-top: 1px solid ${T.border}; background: none; color: ${T.foreground}; cursor: pointer; }
.fh-menu button:first-child { border-top: 0; }
.fh-menu button:hover:not(:disabled) { background: ${FILL}; }
.fh-menu button:disabled { opacity: 0.6; cursor: default; }
.fh-menu-note { padding: 8px 12px; border-top: 1px solid ${T.border}; }
.fh table { width: 100%; border-collapse: collapse; min-width: 760px; }
.fh th { text-align: left; font-size: 12px; font-weight: 500; color: ${T.muted}; padding: 8px 10px; border-bottom: 1px solid ${T.border}; white-space: nowrap; }
.fh td { padding: 10px; border-bottom: 1px solid ${T.border}; vertical-align: top; }
.fh .r { text-align: right; }
.fh tbody tr.pick { cursor: pointer; }
.fh tbody tr.pick:hover, .fh tbody tr.sel { background: ${FILL}; }
.fh-pill { font-size: 12px; padding: 1px 8px; border-radius: 999px; border: 1px solid currentColor; white-space: nowrap; }
.fh-mark { font-size: 11px; padding: 1px 6px; border-radius: 4px; background: ${FILL}; color: ${T.muted}; margin-right: 6px; white-space: nowrap; }
.fh-mark.miss { background: hsl(38 80% 48% / 0.16); color: ${WARN}; }
.fh-foot { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-top: 10px; align-items: center; }
.fh-btn { font: inherit; font-size: 13px; border: 1px solid ${T.border}; background: ${FILL}; color: inherit; border-radius: 8px; padding: 5px 12px; cursor: pointer; }
.fh-drawer { position: fixed; top: 0; right: 0; height: 100%; width: min(430px, 100%); background: ${T.card}; color: ${T.cardForeground};
  border-left: 1px solid ${T.border}; padding: 20px; overflow-y: auto; z-index: 60; box-shadow: -12px 0 30px rgb(0 0 0 / 0.22); font-size: 14px; }
.fh-kv { display: grid; grid-template-columns: 1fr auto; gap: 8px 16px; padding: 12px 0; border-top: 1px dashed ${T.border}; margin: 12px 0 0; }
.fh-kv dt { color: ${T.muted}; } .fh-kv dd { margin: 0; text-align: right; overflow-wrap: anywhere; }
.fh-box { border: 1px solid ${T.border}; border-radius: 8px; padding: 10px 12px; margin-top: 8px; overflow-wrap: anywhere; }
.fh-notice { border-left: 3px solid ${WARN}; }
@media (max-width: 980px) { .fh-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); } .fh-summary > :first-child { grid-column: 1 / -1; } .fh-two { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 460px) { .fh-summary { grid-template-columns: minmax(0, 1fr); } .fh-big { font-size: 26px; } }
`;
function FloatHome(props) {
  const base = `/api/plugins/${props.pluginId || "float-financial-analytics"}`;
  const [home, setHome] = useState(null);
  const [homeError, setHomeError] = useState(null);
  const [currency, setCurrency] = useState(null);
  const [page, setPage] = useState(null);
  const [txError, setTxError] = useState(null);
  const [txLoading, setTxLoading] = useState(true);
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("all");
  const [days, setDays] = useState(90);
  const [flags, setFlags] = useState([]);
  const [by, setBy] = useState("merchant");
  const [selected, setSelected] = useState(null);
  const [history, setHistory] = useState(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [exporting, setExporting] = useState(null);
  const [exportNote, setExportNote] = useState(null);
  const listRef = useRef(null);
  const seq = useRef(0);
  useEffect(() => {
    let cancelled = false;
    const query = currency ? `?currency=${encodeURIComponent(currency)}` : "";
    window.NousViz.widgets.apiFetch(`${base}/home${query}`).then(async (r) => {
      if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
      return r.json();
    }).then((data) => {
      if (cancelled) return;
      setHome(data);
      if (currency === null && data.currency) setCurrency(data.currency);
    }).catch((e) => {
      if (!cancelled) setHomeError(e instanceof Error ? e.message : "Could not load");
    });
    return () => {
      cancelled = true;
    };
  }, [base, currency]);
  useEffect(() => {
    const id = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(id);
  }, [text]);
  const load = useCallback((offset) => {
    if (!currency) return;
    const mine = ++seq.current;
    const p = new URLSearchParams({ currency, days: String(days), limit: String(PAGE), offset: String(offset) });
    if (q) p.set("q", q);
    if (kind !== "all") p.set("kind", kind);
    if (flags.length) p.set("flags", flags.join(","));
    setTxLoading(true);
    window.NousViz.widgets.apiFetch(`${base}/transactions?${p.toString()}`).then(async (r) => {
      if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
      return r.json();
    }).then((data) => {
      if (mine !== seq.current) return;
      setPage((prev) => offset && prev ? { ...data, rows: [...prev.rows, ...data.rows] } : data);
      setTxError(null);
      setTxLoading(false);
    }).catch((e) => {
      if (mine !== seq.current) return;
      setTxError(e instanceof Error ? e.message : "Could not load transactions");
      setTxLoading(false);
    });
  }, [base, currency, q, kind, days, flags]);
  useEffect(() => {
    load(0);
  }, [load]);
  const download = useCallback(async (what, scope) => {
    const p = new URLSearchParams({ what, days: String(days) });
    if (scope === "view" && currency) p.set("currency", currency);
    if (what === "transactions") {
      if (q) p.set("q", q);
      if (kind !== "all") p.set("kind", kind);
      if (flags.length) p.set("flags", flags.join(","));
    }
    setExporting(`${what}:${scope}`);
    setExportNote(null);
    try {
      const r = await window.NousViz.widgets.apiFetch(`${base}/export?${p.toString()}`);
      if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
      const blob = await r.blob();
      const name = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? `float-${what}.csv`;
      const rows = Number(r.headers.get("X-Export-Rows"));
      const cut = r.headers.get("X-Export-Cut-Short") === "1";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1e4);
      const count = Number.isFinite(rows) ? `${rows.toLocaleString()} ${rows === 1 ? "row" : "rows"}` : "file";
      setExportNote(cut ? { ok: false, text: `Saved ${name}: the first ${count} only. Narrow the period to get the rest.` } : { ok: true, text: `Saved ${name} (${count}).` });
    } catch (e) {
      setExportNote({ ok: false, text: `Could not export: ${e instanceof Error ? e.message : "unknown error"}` });
    } finally {
      setExporting(null);
    }
  }, [base, currency, q, kind, days, flags]);
  useEffect(() => {
    setHistory(null);
    if (!selected?.who || !currency || selected.kind !== "card") return;
    let cancelled = false;
    const p = new URLSearchParams({ currency, who: selected.who, days: "365", limit: "20" });
    window.NousViz.widgets.apiFetch(`${base}/transactions?${p.toString()}`).then((r) => r.ok ? r.json() : null).then((data) => {
      if (!cancelled) setHistory(data?.rows ?? []);
    }).catch(() => {
      if (!cancelled) setHistory([]);
    });
    return () => {
      cancelled = true;
    };
  }, [base, currency, selected]);
  useEffect(() => {
    if (!selected) return;
    const onKey = (e) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);
  if (homeError) {
    return /* @__PURE__ */ jsxs("div", { style: { ...panelStyle, borderColor: NEGATIVE }, children: [
      /* @__PURE__ */ jsx("strong", { children: "Could not load the Float home page." }),
      /* @__PURE__ */ jsx("div", { style: { color: T.muted, fontSize: "0.85rem", marginTop: "0.25rem" }, children: homeError })
    ] });
  }
  if (!home) return /* @__PURE__ */ jsx("div", { style: panelStyle, children: "Loading\u2026" });
  const cur = home.currency;
  const s = home.summary;
  const showing = page?.rows ?? [];
  const cash = home.accounts.filter((a) => a.currency === cur && a.type !== "CREDIT");
  const cashTotal = cash.reduce((sum, a) => sum + Number(a.balance ?? 0), 0);
  const cashChange = cash.length && cash.every((a) => a.change_30d !== null) ? cash.reduce((sum, a) => sum + Number(a.change_30d), 0) : null;
  const bars = home.breakdowns[by] ?? [];
  const spendChange = s && s.spend_prev_30 > 0 ? (s.spend_30 - s.spend_prev_30) / s.spend_prev_30 * 100 : null;
  const pick = (c) => {
    if (c === cur) return;
    setSelected(null);
    setPage(null);
    setText("");
    setQ("");
    setKind("all");
    setFlags([]);
    setCurrency(c);
  };
  const focusList = (next) => {
    setText("");
    setQ("");
    setKind(next.kind ?? "all");
    setDays(next.days ?? 365);
    setFlags(next.flags ?? []);
    listRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const toggleFlag = (f) => setFlags((now) => now.includes(f) ? now.filter((x) => x !== f) : [...now, f]);
  const plural = (n, one, many) => `${n ?? 0} ${Number(n) === 1 ? one : many}`;
  const tile = (label, value, sub, color) => /* @__PURE__ */ jsxs("div", { style: panelStyle, children: [
    /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", children: label }),
    /* @__PURE__ */ jsx("div", { className: "fh-tile-v fh-num", style: color ? { color } : void 0, children: money(value, cur, 0) }),
    /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", children: sub })
  ] });
  return /* @__PURE__ */ jsxs("div", { className: "fh", children: [
    /* @__PURE__ */ jsx("style", { children: CSS }),
    /* @__PURE__ */ jsxs("div", { className: "fh-head", children: [
      /* @__PURE__ */ jsxs("span", { className: "fh-muted fh-small", children: [
        cur ? `Totals in ${cur}. Float gives no exchange rates, so currencies are never added together.` : "No data yet.",
        " ",
        "Last sync ",
        ago(home.last_sync_at),
        "."
      ] }),
      home.currencies.length > 1 && /* @__PURE__ */ jsx("div", { className: "fh-seg", role: "group", "aria-label": "Currency", children: home.currencies.map((c) => /* @__PURE__ */ jsx("button", { type: "button", "aria-pressed": c === cur, onClick: () => pick(c), children: c }, c)) })
    ] }),
    cur && s && /* @__PURE__ */ jsxs("section", { className: "fh-summary", "aria-label": "Summary", children: [
      /* @__PURE__ */ jsxs("div", { style: panelStyle, children: [
        /* @__PURE__ */ jsxs("div", { className: "fh-muted fh-small", children: [
          "Cash in ",
          cur
        ] }),
        /* @__PURE__ */ jsx("div", { className: "fh-big fh-num", children: money(cashTotal, cur) }),
        cashChange === null ? /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", children: "No 30-day comparison yet: the balance history is shorter than that." }) : /* @__PURE__ */ jsxs("div", { className: "fh-small", children: [
          /* @__PURE__ */ jsxs("span", { className: "fh-num", style: { color: cashChange >= 0 ? POSITIVE : NEGATIVE }, children: [
            cashChange >= 0 ? "+" : "\u2212",
            money(Math.abs(cashChange), cur, 0)
          ] }),
          " ",
          /* @__PURE__ */ jsx("span", { className: "fh-muted", children: "against 30 days ago" })
        ] })
      ] }),
      tile(
        "Card spend, 30 days",
        s.spend_30,
        `${plural(s.spend_count, "payment", "payments")} at ${plural(s.spend_merchants, "merchant", "merchants")}${spendChange === null ? "" : `, ${spendChange >= 0 ? "up" : "down"} ${Math.abs(spendChange).toFixed(0)}% on the 30 days before`}`,
        NEGATIVE
      ),
      tile("Money in, 30 days", s.in_30, plural(s.in_count, "entry", "entries"), POSITIVE),
      tile("Other money out, 30 days", s.out_30, s.out_count ? plural(s.out_count, "entry", "entries") : "withdrawals, bills, fees"),
      tile("Converted, 30 days", s.fx_30, plural(s.fx_count, "conversion", "conversions"))
    ] }),
    /* @__PURE__ */ jsxs("section", { "aria-label": "Accounts", children: [
      /* @__PURE__ */ jsxs("div", { className: "fh-head", style: { marginBottom: 10 }, children: [
        /* @__PURE__ */ jsx("h3", { className: "fh-h", children: "Accounts" }),
        /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: "Every account, each in its own currency. Line: the last 90 days." })
      ] }),
      home.accounts.length === 0 ? /* @__PURE__ */ jsxs("div", { style: panelStyle, className: "fh-notice", children: [
        /* @__PURE__ */ jsx("strong", { children: "No accounts synced yet." }),
        /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", style: { marginTop: 4 }, children: "Run a sync from the Settings tab." })
      ] }) : /* @__PURE__ */ jsx("div", { className: "fh-accounts", children: home.accounts.map((a) => /* @__PURE__ */ jsxs("div", { style: panelStyle, children: [
        /* @__PURE__ */ jsxs("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "baseline" }, children: [
          /* @__PURE__ */ jsx("span", { style: { fontWeight: 600, letterSpacing: "0.04em" }, children: a.currency ?? "\u2014" }),
          /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: accountName(a) })
        ] }),
        /* @__PURE__ */ jsx("div", { className: "fh-num", style: { fontSize: 19, marginTop: 6 }, children: money(a.balance, a.currency) }),
        /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small fh-num", children: a.change_30d === null ? " " : `${a.change_30d >= 0 ? "+" : "\u2212"}${money(Math.abs(a.change_30d), a.currency, 0)} in 30 days` }),
        /* @__PURE__ */ jsx(Trend, { points: a.trend, now: a.balance, color: T.primary }),
        /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", style: { marginTop: 8 }, children: a.last_at ? `Last entry ${shortDate(a.last_at)}` : "No entries in the synced history" })
      ] }, a.id)) })
    ] }),
    cur && s && s.movements === 0 && /* @__PURE__ */ jsxs("div", { style: panelStyle, className: "fh-notice", children: [
      /* @__PURE__ */ jsxs("strong", { children: [
        "No transactions synced yet in ",
        cur,
        "."
      ] }),
      /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", style: { marginTop: 4 }, children: "Run a sync from the Settings tab. Card spend, money in and out and the receipt checks appear here afterwards." })
    ] }),
    cur && s && s.movements > 0 && /* @__PURE__ */ jsxs(Fragment, { children: [
      /* @__PURE__ */ jsxs("section", { className: "fh-two", children: [
        /* @__PURE__ */ jsxs("div", { style: panelStyle, children: [
          /* @__PURE__ */ jsxs("div", { className: "fh-head", children: [
            /* @__PURE__ */ jsx("h3", { className: "fh-h", children: "Money in and out, last 12 months" }),
            /* @__PURE__ */ jsxs("span", { className: "fh-muted fh-small", children: [
              "in ",
              cur,
              "; conversions left out"
            ] })
          ] }),
          /* @__PURE__ */ jsx(Flow, { flow: home.flow, currency: cur }),
          /* @__PURE__ */ jsxs("div", { className: "fh-legend fh-small fh-muted", children: [
            /* @__PURE__ */ jsxs("span", { children: [
              /* @__PURE__ */ jsx("i", { style: { background: POSITIVE } }),
              "In"
            ] }),
            /* @__PURE__ */ jsxs("span", { children: [
              /* @__PURE__ */ jsx("i", { style: { background: NEGATIVE } }),
              "Out"
            ] }),
            /* @__PURE__ */ jsxs("span", { children: [
              /* @__PURE__ */ jsx("i", { style: { background: T.primary } }),
              "Net"
            ] })
          ] })
        ] }),
        /* @__PURE__ */ jsxs("div", { style: panelStyle, children: [
          /* @__PURE__ */ jsx("h3", { className: "fh-h", children: "Needs attention" }),
          /* @__PURE__ */ jsxs("div", { className: "fh-attn", children: [
            s.no_receipt > 0 && /* @__PURE__ */ jsxs("button", { type: "button", onClick: () => focusList({ kind: "card", flags: ["nofile"] }), children: [
              /* @__PURE__ */ jsxs("span", { children: [
                /* @__PURE__ */ jsxs("b", { children: [
                  s.no_receipt,
                  " of ",
                  s.payments_12m,
                  " card payments"
                ] }),
                " have no receipt (",
                money(s.no_receipt_amount, cur, 0),
                ")"
              ] }),
              /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: "Show" })
            ] }),
            s.in_review > 0 && /* @__PURE__ */ jsxs("button", { type: "button", onClick: () => focusList({ kind: "card", flags: ["review"] }), children: [
              /* @__PURE__ */ jsxs("span", { children: [
                /* @__PURE__ */ jsxs("b", { children: [
                  s.in_review,
                  " of ",
                  s.payments_12m,
                  " card payments"
                ] }),
                " are still in review"
              ] }),
              /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: "Show" })
            ] }),
            s.foreign_count > 0 && /* @__PURE__ */ jsxs("button", { type: "button", onClick: () => focusList({ kind: "card", flags: ["foreign"] }), children: [
              /* @__PURE__ */ jsxs("span", { children: [
                /* @__PURE__ */ jsx("b", { children: plural(s.foreign_count, "payment was", "payments were") }),
                " charged in another currency (",
                money(s.foreign_amount, cur, 0),
                ")"
              ] }),
              /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: "Show" })
            ] }),
            s.no_receipt === 0 && s.in_review === 0 && s.foreign_count === 0 && /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", children: "Nothing needs attention." })
          ] }),
          /* @__PURE__ */ jsx("div", { className: "fh-head", style: { marginTop: 18 }, children: /* @__PURE__ */ jsx("h3", { className: "fh-h", children: "Where the money goes, 12 months" }) }),
          /* @__PURE__ */ jsx("div", { className: "fh-chips", role: "group", "aria-label": "Group card spend by", style: { marginTop: 8 }, children: Object.keys(BY_LABEL).map((b) => /* @__PURE__ */ jsx("button", { type: "button", className: "fh-chip", "aria-pressed": by === b, onClick: () => setBy(b), children: BY_LABEL[b] }, b)) }),
          bars.length === 0 ? /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", style: { marginTop: 12 }, children: "No card spend in the last 12 months." }) : /* @__PURE__ */ jsx("div", { className: "fh-bars", children: bars.map((b) => /* @__PURE__ */ jsxs("div", { className: "row", title: `${b.label}: ${plural(b.payments, "payment", "payments")}`, children: [
            /* @__PURE__ */ jsx("span", { children: b.label }),
            /* @__PURE__ */ jsx("span", { className: "fh-num", children: money(b.total, cur, 0) }),
            /* @__PURE__ */ jsx("div", { className: "t", children: /* @__PURE__ */ jsx("i", { style: { width: `${(Number(b.total) / (Number(bars[0].total) || 1) * 100).toFixed(0)}%` } }) })
          ] }, b.label)) })
        ] })
      ] }),
      /* @__PURE__ */ jsxs("section", { style: panelStyle, ref: listRef, children: [
        /* @__PURE__ */ jsxs("div", { className: "fh-head", children: [
          /* @__PURE__ */ jsx("h3", { className: "fh-h", children: "Transactions" }),
          /* @__PURE__ */ jsxs("div", { className: "fh-headtools", children: [
            /* @__PURE__ */ jsx("div", { className: "fh-seg", role: "group", "aria-label": "Period", children: [[30, "30 days"], [90, "90 days"], [365, "12 months"], [0, "All"]].map(([v, label]) => /* @__PURE__ */ jsx("button", { type: "button", "aria-pressed": days === v, onClick: () => setDays(v), children: label }, v)) }),
            /* @__PURE__ */ jsx("button", { type: "button", className: "fh-chip", "aria-expanded": exportOpen, "aria-controls": "fh-export-menu", onClick: () => setExportOpen((o) => !o), children: "Export CSV" })
          ] })
        ] }),
        exportOpen && /* @__PURE__ */ jsxs("div", { className: "fh-menu", id: "fh-export-menu", role: "group", "aria-label": "Export CSV", children: [
          [
            ["transactions", "view", "These transactions", `${page ? page.total.toLocaleString() : "\u2026"} in ${cur}, exactly what the filters below show`],
            ["transactions", "all", "Same filters, every currency", "one file, the currency on every row"],
            ["bills", "all", "Bills", `${PERIOD_LABEL[days] ?? "this period"}, with what has been paid on each`],
            ["payments", "all", "Payments on bills and reimbursements", PERIOD_LABEL[days] ?? "this period"],
            ["reimbursements", "all", "Reimbursements", PERIOD_LABEL[days] ?? "this period"]
          ].map(([what, scope, label, hint]) => /* @__PURE__ */ jsxs("button", { type: "button", disabled: exporting !== null, onClick: () => download(what, scope), children: [
            /* @__PURE__ */ jsx("span", { children: exporting === `${what}:${scope}` ? "Preparing\u2026" : label }),
            /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: hint })
          ] }, `${what}:${scope}`)),
          exportNote && /* @__PURE__ */ jsx("div", { className: "fh-menu-note fh-small", role: "status", style: { color: exportNote.ok ? T.muted : WARN }, children: exportNote.text })
        ] }),
        /* @__PURE__ */ jsxs("div", { className: "fh-tools", children: [
          /* @__PURE__ */ jsx(
            "input",
            {
              className: "fh-search",
              type: "search",
              value: text,
              onChange: (e) => setText(e.target.value),
              placeholder: "Search merchant, category, card, person or amount",
              "aria-label": "Search transactions"
            }
          ),
          /* @__PURE__ */ jsx("div", { className: "fh-seg", role: "group", "aria-label": "Type", children: [["all", "All"], ["card", "Card"], ["in", "In"], ["out", "Out"], ["fx", "Conversions"]].map(([v, label]) => /* @__PURE__ */ jsx("button", { type: "button", "aria-pressed": kind === v, onClick: () => setKind(v), children: label }, v)) })
        ] }),
        /* @__PURE__ */ jsx("div", { className: "fh-chips", role: "group", "aria-label": "Filters", children: Object.keys(FLAG_LABEL).map((f) => /* @__PURE__ */ jsx("button", { type: "button", className: "fh-chip", "aria-pressed": flags.includes(f), onClick: () => toggleFlag(f), children: FLAG_LABEL[f] }, f)) }),
        /* @__PURE__ */ jsx("div", { className: "fh-scroll", children: /* @__PURE__ */ jsxs("table", { children: [
          /* @__PURE__ */ jsx("thead", { children: /* @__PURE__ */ jsxs("tr", { children: [
            /* @__PURE__ */ jsx("th", { children: "Date" }),
            /* @__PURE__ */ jsx("th", { children: "Who and what" }),
            /* @__PURE__ */ jsx("th", { children: "Type" }),
            /* @__PURE__ */ jsx("th", { className: "r", children: "Amount" }),
            /* @__PURE__ */ jsx("th", { children: "Card and person" }),
            /* @__PURE__ */ jsx("th", { children: "Paperwork" })
          ] }) }),
          /* @__PURE__ */ jsxs("tbody", { children: [
            showing.map((t) => /* @__PURE__ */ jsxs(
              "tr",
              {
                tabIndex: 0,
                className: `pick${selected?.id === t.id ? " sel" : ""}`,
                onClick: () => setSelected(t),
                onKeyDown: (e) => {
                  if (e.key === "Enter") setSelected(t);
                },
                children: [
                  /* @__PURE__ */ jsx("td", { className: "fh-num fh-muted", style: { whiteSpace: "nowrap" }, children: shortDate(t.at) }),
                  /* @__PURE__ */ jsxs("td", { children: [
                    /* @__PURE__ */ jsx("div", { children: t.who ?? "\u2014" }),
                    /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", children: [t.kind === "card" ? t.category : t.what !== t.who ? t.what : null, t.team].filter(Boolean).join(" \xB7 ") })
                  ] }),
                  /* @__PURE__ */ jsx("td", { children: /* @__PURE__ */ jsx("span", { className: "fh-pill", style: { color: KIND_COLOR[t.kind] }, children: KIND_LABEL[t.kind] }) }),
                  /* @__PURE__ */ jsxs("td", { className: "r fh-num", style: t.kind === "in" ? { color: POSITIVE } : void 0, children: [
                    sign(t),
                    money(t.amount, t.currency),
                    t.foreign_currency && /* @__PURE__ */ jsxs("div", { className: "fh-muted fh-small", children: [
                      "charged ",
                      money(t.foreign_amount, t.foreign_currency)
                    ] })
                  ] }),
                  /* @__PURE__ */ jsxs("td", { children: [
                    /* @__PURE__ */ jsx("div", { children: t.card_name ?? /* @__PURE__ */ jsx("span", { className: "fh-muted", children: "\u2013" }) }),
                    /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", children: t.person ?? "" })
                  ] }),
                  /* @__PURE__ */ jsx("td", { children: t.kind !== "card" ? /* @__PURE__ */ jsx("span", { className: "fh-muted fh-small", children: "n/a" }) : /* @__PURE__ */ jsxs(Fragment, { children: [
                    t.receipt_count > 0 ? /* @__PURE__ */ jsx("span", { className: "fh-mark", children: "Receipt" }) : /* @__PURE__ */ jsx("span", { className: "fh-mark miss", children: "No receipt" }),
                    t.accounting_stage && /* @__PURE__ */ jsx("span", { className: `fh-mark${t.accounting_stage === "IN_REVIEW" ? " miss" : ""}`, children: STAGE_LABEL[t.accounting_stage] ?? t.accounting_stage })
                  ] }) })
                ]
              },
              t.id
            )),
            !txLoading && !txError && showing.length === 0 && /* @__PURE__ */ jsx("tr", { children: /* @__PURE__ */ jsx("td", { colSpan: 6, className: "fh-muted", children: "Nothing matches. Clear the search, switch off a filter or widen the period." }) }),
            txError && /* @__PURE__ */ jsx("tr", { children: /* @__PURE__ */ jsxs("td", { colSpan: 6, style: { color: NEGATIVE }, children: [
              "Could not load transactions: ",
              txError
            ] }) })
          ] })
        ] }) }),
        /* @__PURE__ */ jsxs("div", { className: "fh-foot fh-small fh-muted", children: [
          /* @__PURE__ */ jsxs("span", { children: [
            txLoading ? "Loading\u2026" : `${showing.length} of ${page?.total ?? 0} transactions`,
            page && showing.length < page.total && !txLoading && /* @__PURE__ */ jsxs(Fragment, { children: [
              " \xB7 ",
              /* @__PURE__ */ jsxs("button", { type: "button", className: "fh-btn", onClick: () => load(showing.length), children: [
                "Show ",
                Math.min(PAGE, page.total - showing.length),
                " more"
              ] })
            ] })
          ] }),
          page && /* @__PURE__ */ jsxs("span", { children: [
            "Net of all ",
            page.total,
            ": ",
            /* @__PURE__ */ jsxs("span", { className: "fh-num", children: [
              page.net < 0 ? "\u2212" : "+",
              money(Math.abs(page.net), cur)
            ] }),
            " \xB7 ",
            "card spend ",
            /* @__PURE__ */ jsx("span", { className: "fh-num", children: money(page.card_spend, cur) })
          ] })
        ] })
      ] })
    ] }),
    selected && /* @__PURE__ */ jsxs("aside", { className: "fh-drawer", "aria-label": "Transaction details", children: [
      /* @__PURE__ */ jsx("button", { type: "button", className: "fh-btn", style: { float: "right" }, onClick: () => setSelected(null), children: "Close" }),
      /* @__PURE__ */ jsxs("div", { className: "fh-muted fh-small", children: [
        selected.what ?? KIND_LABEL[selected.kind],
        " \xB7 ",
        shortDate(selected.at)
      ] }),
      /* @__PURE__ */ jsx("div", { style: { fontSize: 18, fontWeight: 600, marginTop: 2 }, children: selected.who ?? "\u2014" }),
      /* @__PURE__ */ jsxs("div", { className: "fh-num", style: { fontSize: 22, marginTop: 6 }, children: [
        sign(selected),
        money(selected.amount, selected.currency)
      ] }),
      /* @__PURE__ */ jsxs("dl", { className: "fh-kv", children: [
        selected.foreign_currency && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Charged by the merchant" }),
          /* @__PURE__ */ jsx("dd", { className: "fh-num", children: money(selected.foreign_amount, selected.foreign_currency) })
        ] }),
        selected.category && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Category" }),
          /* @__PURE__ */ jsx("dd", { children: selected.category })
        ] }),
        selected.card_name && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Card" }),
          /* @__PURE__ */ jsx("dd", { children: selected.card_name })
        ] }),
        selected.person && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Person" }),
          /* @__PURE__ */ jsx("dd", { children: selected.person })
        ] }),
        selected.team && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Team" }),
          /* @__PURE__ */ jsx("dd", { children: selected.team })
        ] }),
        selected.kind === "fx" && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Conversion" }),
          /* @__PURE__ */ jsx("dd", { children: selected.fx_in ? "Arrived in this currency" : "Left this currency" })
        ] }),
        selected.account_type && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Account" }),
          /* @__PURE__ */ jsx("dd", { children: selected.account_type === "CREDIT" ? "Credit account" : "Cash account" })
        ] }),
        selected.kind === "card" && /* @__PURE__ */ jsxs(Fragment, { children: [
          /* @__PURE__ */ jsx("dt", { children: "Accounting stage" }),
          /* @__PURE__ */ jsx("dd", { children: selected.accounting_stage ? STAGE_LABEL[selected.accounting_stage] ?? selected.accounting_stage : "\u2014" })
        ] })
      ] }),
      selected.kind === "card" && /* @__PURE__ */ jsxs(Fragment, { children: [
        /* @__PURE__ */ jsx("h3", { className: "fh-h", style: { marginTop: 14 }, children: "Receipt" }),
        /* @__PURE__ */ jsxs("div", { className: "fh-box", children: [
          selected.receipt_count > 0 ? /* @__PURE__ */ jsxs("div", { children: [
            selected.receipt_count === 1 ? "1 receipt" : `${selected.receipt_count} receipts`,
            " attached in Float"
          ] }) : /* @__PURE__ */ jsx("span", { className: "fh-muted", children: "No receipt. Add one on the transaction in Float and it shows here after the next sync." }),
          selected.link && /* @__PURE__ */ jsx("div", { style: { marginTop: 8 }, children: /* @__PURE__ */ jsx("a", { href: selected.link, target: "_blank", rel: "noopener noreferrer", style: { color: T.primary }, children: "Open this transaction in Float" }) }),
          /* @__PURE__ */ jsx("div", { className: "fh-muted fh-small", style: { marginTop: 6 }, children: "Float does not send the file itself, only that it exists." })
        ] }),
        /* @__PURE__ */ jsx("h3", { className: "fh-h", style: { marginTop: 14 }, children: "Same merchant, last 12 months" }),
        /* @__PURE__ */ jsx("div", { className: "fh-box fh-small", children: history === null ? /* @__PURE__ */ jsx("span", { className: "fh-muted", children: "Loading\u2026" }) : history.length === 0 ? /* @__PURE__ */ jsx("span", { className: "fh-muted", children: "Nothing else." }) : history.map((h) => /* @__PURE__ */ jsxs("div", { style: { display: "flex", justifyContent: "space-between", gap: 12 }, children: [
          /* @__PURE__ */ jsxs("span", { className: "fh-muted", children: [
            shortDate(h.at),
            " \xB7 ",
            h.card_name ?? h.what ?? ""
          ] }),
          /* @__PURE__ */ jsxs("span", { className: "fh-num", children: [
            sign(h),
            money(h.amount, h.currency)
          ] })
        ] }, h.id)) })
      ] })
    ] })
  ] });
}
export {
  FloatHome as default
};
