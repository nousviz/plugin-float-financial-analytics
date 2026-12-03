/// <reference path="./nousviz_widget_types.d.ts" />
/**
 * FloatHome — the Home tab (v0.2.0): where the money is and what moved.
 *
 * Built on the design of the Wise plugin's Home, top to bottom: a summary
 * strip, a card per account, twelve months of money in and out, what needs
 * attention (each item filters the list below), where the money goes, and
 * the transaction list with a detail panel.
 *
 * Two things differ from Wise, both because of what Float provides:
 *   - One currency at a time. Float gives no exchange rates, and this plugin
 *     never adds amounts across currencies, so a switch at the top picks the
 *     currency every total is in. The account cards show every account.
 *   - The list joins card payments and the account ledger, with each card
 *     payment counted once (see src/float_financial_analytics_home.py).
 *
 * Data: GET /home on load and on a change of currency; GET /transactions on
 * every filter change.
 *
 * Dashboard YAML usage: see dashboards/home.yaml.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { T, POSITIVE, NEGATIVE, WARN, SOFT, FILL, panelStyle } from "./_float_shared";

interface TrendPoint { day: string; value: number }
interface Account {
  id: string; type: string | null; currency: string | null; balance: number | null;
  balance_30d_ago: number | null; change_30d: number | null; last_at: string | null; trend: TrendPoint[];
}
interface Summary {
  spend_30: number; spend_prev_30: number; spend_count: number; spend_merchants: number;
  in_30: number; in_count: number; out_30: number; out_count: number; fx_30: number; fx_count: number;
  payments_12m: number; no_receipt: number; no_receipt_amount: number; in_review: number;
  foreign_count: number; foreign_amount: number; movements: number;
}
interface Bar { label: string; total: number; payments: number }
type By = "merchant" | "category" | "person" | "card";
interface HomeData {
  currencies: string[]; currency: string | null; accounts: Account[]; summary: Summary | null;
  flow: { month: string; money_in: number; money_out: number }[];
  breakdowns: Partial<Record<By, Bar[]>>; last_sync_at: string | null;
}
type TxKind = "card" | "in" | "out" | "fx";
interface Tx {
  id: string; at: string | null; currency: string; kind: TxKind; fx_in: boolean; amount: number | null;
  who: string | null; what: string | null; category: string | null; card_name: string | null;
  person: string | null; team: string | null; receipt_count: number; accounting_stage: string | null;
  review_status: string | null; foreign_currency: string | null; foreign_amount: number | null;
  link: string | null; account_type: string | null;
}
interface TxPage { rows: Tx[]; total: number; net: number; card_spend: number }
type Kind = "all" | TxKind;
type Flag = "nofile" | "file" | "review" | "foreign";

const PAGE = 50;
type ExportWhat = "transactions" | "bills" | "payments" | "reimbursements";
const PERIOD_LABEL: Record<number, string> = { 30: "last 30 days", 90: "last 90 days", 365: "last 12 months", 0: "all time" };
const KIND_LABEL: Record<TxKind, string> = { card: "Card", in: "Money in", out: "Money out", fx: "Converted" };
const KIND_COLOR: Record<TxKind, string> = { card: NEGATIVE, in: POSITIVE, out: NEGATIVE, fx: T.primary };
const FLAG_LABEL: Record<Flag, string> = {
  nofile: "No receipt", file: "Has receipt", review: "Still in review", foreign: "Charged in another currency",
};
const BY_LABEL: Record<By, string> = { merchant: "Merchant", category: "Category", person: "Person", card: "Card" };
const STAGE_LABEL: Record<string, string> = { IN_REVIEW: "In review", READY_TO_EXPORT: "Ready to export", EXPORTED: "Exported" };

function money(value: number | null | undefined, currency: string | null, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  const n = Number(value);
  try {
    return new Intl.NumberFormat(undefined, {
      // "symbol", not "narrowSymbol": a Canadian and a US dollar must not look alike.
      style: "currency", currency: currency ?? "XXX", currencyDisplay: "symbol",
      minimumFractionDigits: digits, maximumFractionDigits: digits,
    }).format(n);
  } catch {
    return `${n.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })} ${currency ?? ""}`.trim();
  }
}

function shortDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString(undefined, sameYear ? { month: "short", day: "numeric" } : { month: "short", day: "numeric", year: "numeric" });
}

function ago(iso: string | null): string {
  if (!iso) return "never";
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins} min ago`;
  if (mins < 48 * 60) return `${Math.round(mins / 60)} h ago`;
  return `${Math.round(mins / 1440)} days ago`;
}

const accountName = (a: Account): string => (a.type === "CREDIT" ? "Credit account" : a.type === "DEBIT" ? "Cash account" : "Account");
const sign = (t: Tx): string => (t.kind === "in" || (t.kind === "fx" && t.fx_in) ? "+" : "−");

/** Step line of an account's balance over the last 90 days, ending at today's. */
function Trend({ points, now, color }: { points: TrendPoint[]; now: number | null; color: string }) {
  const w = 200, h = 36, end = Date.now(), start = end - 90 * 86400000;
  const series = points.map((p) => ({ t: Math.max(start, new Date(p.day).getTime()), v: Number(p.value) }));
  if (now !== null) series.push({ t: end, v: now });
  if (series.length < 2) {
    return (
      <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="fh-spark" aria-hidden="true">
        <line x1="0" x2={w} y1={h / 2} y2={h / 2} stroke={T.border} strokeWidth="1.5" strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />
      </svg>
    );
  }
  const lo = Math.min(...series.map((s) => s.v)), hi = Math.max(...series.map((s) => s.v)), span = hi - lo || 1;
  const x = (t: number) => ((t - start) / (end - start)) * w;
  const y = (v: number) => h - 4 - ((v - lo) / span) * (h - 10);
  let d = `M${x(series[0].t).toFixed(1)} ${y(series[0].v).toFixed(1)}`;
  for (let i = 1; i < series.length; i++) d += ` H${x(series[i].t).toFixed(1)} V${y(series[i].v).toFixed(1)}`;
  const last = series[series.length - 1];
  return (
    <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="fh-spark" aria-hidden="true">
      <path d={`${d} V${h} H${x(series[0].t).toFixed(1)} Z`} fill={color} opacity="0.12" />
      <path d={d} fill="none" stroke={color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
      <circle cx={x(last.t) - 2} cy={y(last.v)} r="2.6" fill={color} />
    </svg>
  );
}

/** Money in (up) and out (down) per month, with the net as a line. */
function Flow({ flow, currency }: { flow: HomeData["flow"]; currency: string }) {
  const months: { key: string; label: string; i: number; o: number }[] = [];
  const by = new Map(flow.map((f) => [f.month, f]));
  const now = new Date();
  for (let k = 11; k >= 0; k--) {
    const d = new Date(now.getFullYear(), now.getMonth() - k, 1);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    const f = by.get(key);
    months.push({ key, label: d.toLocaleDateString(undefined, { month: "short" }), i: Number(f?.money_in ?? 0), o: Number(f?.money_out ?? 0) });
  }
  const max = Math.max(1, ...months.map((m) => Math.max(m.i, m.o)));
  const w = 720, h = 300, mid = 150, step = w / 12, bw = 24, sc = 120 / max;
  const net = months.map((m, i) => `${i ? "L" : "M"}${(i * step + step / 2).toFixed(1)} ${(mid - (m.i - m.o) * sc).toFixed(1)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="fh-flow" role="img" aria-label={`Money in and out by month, in ${currency}`}>
      <line x1="0" x2={w} y1={mid} y2={mid} stroke={T.border} />
      <text x="0" y={mid - 124} fontSize="10" fill={T.muted}>{money(max, currency, 0)} in</text>
      <text x="0" y={mid + 132} fontSize="10" fill={T.muted}>{money(max, currency, 0)} out</text>
      {months.map((m, i) => {
        const cx = i * step + step / 2;
        return (
          <g key={m.key}>
            <title>{`${m.label}: in ${money(m.i, currency, 0)}, out ${money(m.o, currency, 0)}, net ${money(m.i - m.o, currency, 0)}`}</title>
            <rect x={cx - step / 2} y="0" width={step} height={h} fill="transparent" />
            <rect x={cx - bw / 2} y={mid - m.i * sc} width={bw} height={m.i * sc} rx="2" fill={POSITIVE} opacity="0.85" />
            <rect x={cx - bw / 2} y={mid} width={bw} height={m.o * sc} rx="2" fill={NEGATIVE} opacity="0.85" />
            <text x={cx} y={h - 6} textAnchor="middle" fontSize="11" fill={T.muted}>{m.label}</text>
          </g>
        );
      })}
      <path d={net} fill="none" stroke={T.primary} strokeWidth="2" />
      {months.map((m, i) => (
        <circle key={m.key} cx={i * step + step / 2} cy={mid - (m.i - m.o) * sc} r={i === 11 ? 4 : 2.5} fill={T.primary} />
      ))}
    </svg>
  );
}

const CSS = `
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

export default function FloatHome(props: CustomWidgetProps) {
  const base = `/api/plugins/${props.pluginId || "float-financial-analytics"}`;

  // Every hook is declared before any early return (React #310 otherwise).
  const [home, setHome] = useState<HomeData | null>(null);
  const [homeError, setHomeError] = useState<string | null>(null);
  const [currency, setCurrency] = useState<string | null>(null);
  const [page, setPage] = useState<TxPage | null>(null);
  const [txError, setTxError] = useState<string | null>(null);
  const [txLoading, setTxLoading] = useState(true);
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<Kind>("all");
  const [days, setDays] = useState(90);
  const [flags, setFlags] = useState<Flag[]>([]);
  const [by, setBy] = useState<By>("merchant");
  const [selected, setSelected] = useState<Tx | null>(null);
  const [history, setHistory] = useState<Tx[] | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportNote, setExportNote] = useState<{ ok: boolean; text: string } | null>(null);
  const listRef = useRef<HTMLElement | null>(null);
  const seq = useRef(0);

  useEffect(() => {
    let cancelled = false;
    const query = currency ? `?currency=${encodeURIComponent(currency)}` : "";
    window.NousViz.widgets.apiFetch(`${base}/home${query}`)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
        return r.json();
      })
      .then((data: HomeData) => {
        if (cancelled) return;
        setHome(data);
        // The first answer says which currency was chosen; keep to it from then on.
        if (currency === null && data.currency) setCurrency(data.currency);
      })
      .catch((e: unknown) => { if (!cancelled) setHomeError(e instanceof Error ? e.message : "Could not load"); });
    return () => { cancelled = true; };
  }, [base, currency]);

  useEffect(() => {
    const id = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(id);
  }, [text]);

  const load = useCallback((offset: number) => {
    if (!currency) return;
    const mine = ++seq.current;
    const p = new URLSearchParams({ currency, days: String(days), limit: String(PAGE), offset: String(offset) });
    if (q) p.set("q", q);
    if (kind !== "all") p.set("kind", kind);
    if (flags.length) p.set("flags", flags.join(","));
    setTxLoading(true);
    window.NousViz.widgets.apiFetch(`${base}/transactions?${p.toString()}`)
      .then(async (r) => {
        if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `HTTP ${r.status}`);
        return r.json();
      })
      .then((data: TxPage) => {
        if (mine !== seq.current) return;      // a newer request has been sent
        setPage((prev) => (offset && prev ? { ...data, rows: [...prev.rows, ...data.rows] } : data));
        setTxError(null);
        setTxLoading(false);
      })
      .catch((e: unknown) => {
        if (mine !== seq.current) return;
        setTxError(e instanceof Error ? e.message : "Could not load transactions");
        setTxLoading(false);
      });
  }, [base, currency, q, kind, days, flags]);

  useEffect(() => { load(0); }, [load]);

  // One CSV file. "view" is this currency; "all" is every currency. The
  // search, type and filter buttons apply to transactions only. The server
  // builds the file through the same filter as the list above, so it holds
  // exactly the rows the list counts.
  const download = useCallback(async (what: ExportWhat, scope: "view" | "all") => {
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
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      const count = Number.isFinite(rows) ? `${rows.toLocaleString()} ${rows === 1 ? "row" : "rows"}` : "file";
      setExportNote(cut
        ? { ok: false, text: `Saved ${name}: the first ${count} only. Narrow the period to get the rest.` }
        : { ok: true, text: `Saved ${name} (${count}).` });
    } catch (e: unknown) {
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
    window.NousViz.widgets.apiFetch(`${base}/transactions?${p.toString()}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data: TxPage | null) => { if (!cancelled) setHistory(data?.rows ?? []); })
      .catch(() => { if (!cancelled) setHistory([]); });
    return () => { cancelled = true; };
  }, [base, currency, selected]);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setSelected(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  if (homeError) {
    return (
      <div style={{ ...panelStyle, borderColor: NEGATIVE }}>
        <strong>Could not load the Float home page.</strong>
        <div style={{ color: T.muted, fontSize: "0.85rem", marginTop: "0.25rem" }}>{homeError}</div>
      </div>
    );
  }
  if (!home) return <div style={panelStyle}>Loading…</div>;

  const cur = home.currency;
  const s = home.summary;
  const showing = page?.rows ?? [];
  const cash = home.accounts.filter((a) => a.currency === cur && a.type !== "CREDIT");
  const cashTotal = cash.reduce((sum, a) => sum + Number(a.balance ?? 0), 0);
  const cashChange = cash.length && cash.every((a) => a.change_30d !== null) ? cash.reduce((sum, a) => sum + Number(a.change_30d), 0) : null;
  const bars = home.breakdowns[by] ?? [];
  const spendChange = s && s.spend_prev_30 > 0 ? ((s.spend_30 - s.spend_prev_30) / s.spend_prev_30) * 100 : null;

  const pick = (c: string) => {
    if (c === cur) return;
    setSelected(null); setPage(null); setText(""); setQ(""); setKind("all"); setFlags([]);
    setCurrency(c);
  };
  const focusList = (next: { kind?: Kind; days?: number; flags?: Flag[] }) => {
    setText(""); setQ("");
    setKind(next.kind ?? "all"); setDays(next.days ?? 365); setFlags(next.flags ?? []);
    listRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const toggleFlag = (f: Flag) => setFlags((now) => (now.includes(f) ? now.filter((x) => x !== f) : [...now, f]));
  const plural = (n: number | null | undefined, one: string, many: string) => `${n ?? 0} ${Number(n) === 1 ? one : many}`;
  const tile = (label: string, value: number | null, sub: string, color?: string) => (
    <div style={panelStyle}>
      <div className="fh-muted fh-small">{label}</div>
      <div className="fh-tile-v fh-num" style={color ? { color } : undefined}>{money(value, cur, 0)}</div>
      <div className="fh-muted fh-small">{sub}</div>
    </div>
  );

  return (
    <div className="fh">
      <style>{CSS}</style>

      <div className="fh-head">
        <span className="fh-muted fh-small">
          {cur ? `Totals in ${cur}. Float gives no exchange rates, so currencies are never added together.` : "No data yet."}{" "}
          Last sync {ago(home.last_sync_at)}.
        </span>
        {home.currencies.length > 1 && (
          <div className="fh-seg" role="group" aria-label="Currency">
            {home.currencies.map((c) => (
              <button type="button" key={c} aria-pressed={c === cur} onClick={() => pick(c)}>{c}</button>
            ))}
          </div>
        )}
      </div>

      {cur && s && (
        <section className="fh-summary" aria-label="Summary">
          <div style={panelStyle}>
            <div className="fh-muted fh-small">Cash in {cur}</div>
            <div className="fh-big fh-num">{money(cashTotal, cur)}</div>
            {cashChange === null ? (
              <div className="fh-muted fh-small">No 30-day comparison yet: the balance history is shorter than that.</div>
            ) : (
              <div className="fh-small">
                <span className="fh-num" style={{ color: cashChange >= 0 ? POSITIVE : NEGATIVE }}>
                  {cashChange >= 0 ? "+" : "−"}{money(Math.abs(cashChange), cur, 0)}
                </span>{" "}
                <span className="fh-muted">against 30 days ago</span>
              </div>
            )}
          </div>
          {tile("Card spend, 30 days", s.spend_30,
            `${plural(s.spend_count, "payment", "payments")} at ${plural(s.spend_merchants, "merchant", "merchants")}${spendChange === null ? "" : `, ${spendChange >= 0 ? "up" : "down"} ${Math.abs(spendChange).toFixed(0)}% on the 30 days before`}`,
            NEGATIVE)}
          {tile("Money in, 30 days", s.in_30, plural(s.in_count, "entry", "entries"), POSITIVE)}
          {tile("Other money out, 30 days", s.out_30, s.out_count ? plural(s.out_count, "entry", "entries") : "withdrawals, bills, fees")}
          {tile("Converted, 30 days", s.fx_30, plural(s.fx_count, "conversion", "conversions"))}
        </section>
      )}

      <section aria-label="Accounts">
        <div className="fh-head" style={{ marginBottom: 10 }}>
          <h3 className="fh-h">Accounts</h3>
          <span className="fh-muted fh-small">Every account, each in its own currency. Line: the last 90 days.</span>
        </div>
        {home.accounts.length === 0 ? (
          <div style={panelStyle} className="fh-notice">
            <strong>No accounts synced yet.</strong>
            <div className="fh-muted fh-small" style={{ marginTop: 4 }}>Run a sync from the Settings tab.</div>
          </div>
        ) : (
          <div className="fh-accounts">
            {home.accounts.map((a) => (
              <div key={a.id} style={panelStyle}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                  <span style={{ fontWeight: 600, letterSpacing: "0.04em" }}>{a.currency ?? "—"}</span>
                  <span className="fh-muted fh-small">{accountName(a)}</span>
                </div>
                <div className="fh-num" style={{ fontSize: 19, marginTop: 6 }}>{money(a.balance, a.currency)}</div>
                <div className="fh-muted fh-small fh-num">
                  {a.change_30d === null ? " " : `${a.change_30d >= 0 ? "+" : "−"}${money(Math.abs(a.change_30d), a.currency, 0)} in 30 days`}
                </div>
                <Trend points={a.trend} now={a.balance} color={T.primary} />
                <div className="fh-muted fh-small" style={{ marginTop: 8 }}>
                  {a.last_at ? `Last entry ${shortDate(a.last_at)}` : "No entries in the synced history"}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {cur && s && s.movements === 0 && (
        <div style={panelStyle} className="fh-notice">
          <strong>No transactions synced yet in {cur}.</strong>
          <div className="fh-muted fh-small" style={{ marginTop: 4 }}>
            Run a sync from the Settings tab. Card spend, money in and out and the receipt checks appear here afterwards.
          </div>
        </div>
      )}

      {cur && s && s.movements > 0 && (
        <>
          <section className="fh-two">
            <div style={panelStyle}>
              <div className="fh-head">
                <h3 className="fh-h">Money in and out, last 12 months</h3>
                <span className="fh-muted fh-small">in {cur}; conversions left out</span>
              </div>
              <Flow flow={home.flow} currency={cur} />
              <div className="fh-legend fh-small fh-muted">
                <span><i style={{ background: POSITIVE }} />In</span>
                <span><i style={{ background: NEGATIVE }} />Out</span>
                <span><i style={{ background: T.primary }} />Net</span>
              </div>
            </div>
            <div style={panelStyle}>
              <h3 className="fh-h">Needs attention</h3>
              <div className="fh-attn">
                {s.no_receipt > 0 && (
                  <button type="button" onClick={() => focusList({ kind: "card", flags: ["nofile"] })}>
                    <span><b>{s.no_receipt} of {s.payments_12m} card payments</b> have no receipt ({money(s.no_receipt_amount, cur, 0)})</span>
                    <span className="fh-muted fh-small">Show</span>
                  </button>
                )}
                {s.in_review > 0 && (
                  <button type="button" onClick={() => focusList({ kind: "card", flags: ["review"] })}>
                    <span><b>{s.in_review} of {s.payments_12m} card payments</b> are still in review</span>
                    <span className="fh-muted fh-small">Show</span>
                  </button>
                )}
                {s.foreign_count > 0 && (
                  <button type="button" onClick={() => focusList({ kind: "card", flags: ["foreign"] })}>
                    <span><b>{plural(s.foreign_count, "payment was", "payments were")}</b> charged in another currency ({money(s.foreign_amount, cur, 0)})</span>
                    <span className="fh-muted fh-small">Show</span>
                  </button>
                )}
                {s.no_receipt === 0 && s.in_review === 0 && s.foreign_count === 0 && (
                  <div className="fh-muted fh-small">Nothing needs attention.</div>
                )}
              </div>
              <div className="fh-head" style={{ marginTop: 18 }}>
                <h3 className="fh-h">Where the money goes, 12 months</h3>
              </div>
              <div className="fh-chips" role="group" aria-label="Group card spend by" style={{ marginTop: 8 }}>
                {(Object.keys(BY_LABEL) as By[]).map((b) => (
                  <button type="button" className="fh-chip" key={b} aria-pressed={by === b} onClick={() => setBy(b)}>{BY_LABEL[b]}</button>
                ))}
              </div>
              {bars.length === 0 ? (
                <div className="fh-muted fh-small" style={{ marginTop: 12 }}>No card spend in the last 12 months.</div>
              ) : (
                <div className="fh-bars">
                  {bars.map((b) => (
                    <div className="row" key={b.label} title={`${b.label}: ${plural(b.payments, "payment", "payments")}`}>
                      <span>{b.label}</span>
                      <span className="fh-num">{money(b.total, cur, 0)}</span>
                      <div className="t"><i style={{ width: `${((Number(b.total) / (Number(bars[0].total) || 1)) * 100).toFixed(0)}%` }} /></div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          <section style={panelStyle} ref={listRef}>
            <div className="fh-head">
              <h3 className="fh-h">Transactions</h3>
              <div className="fh-headtools">
                <div className="fh-seg" role="group" aria-label="Period">
                  {([[30, "30 days"], [90, "90 days"], [365, "12 months"], [0, "All"]] as [number, string][]).map(([v, label]) => (
                    <button type="button" key={v} aria-pressed={days === v} onClick={() => setDays(v)}>{label}</button>
                  ))}
                </div>
                <button type="button" className="fh-chip" aria-expanded={exportOpen} aria-controls="fh-export-menu" onClick={() => setExportOpen((o) => !o)}>
                  Export CSV
                </button>
              </div>
            </div>
            {exportOpen && (
              <div className="fh-menu" id="fh-export-menu" role="group" aria-label="Export CSV">
                {([
                  ["transactions", "view", "These transactions", `${page ? page.total.toLocaleString() : "…"} in ${cur}, exactly what the filters below show`],
                  ["transactions", "all", "Same filters, every currency", "one file, the currency on every row"],
                  ["bills", "all", "Bills", `${PERIOD_LABEL[days] ?? "this period"}, with what has been paid on each`],
                  ["payments", "all", "Payments on bills and reimbursements", PERIOD_LABEL[days] ?? "this period"],
                  ["reimbursements", "all", "Reimbursements", PERIOD_LABEL[days] ?? "this period"],
                ] as [ExportWhat, "view" | "all", string, string][]).map(([what, scope, label, hint]) => (
                  <button type="button" key={`${what}:${scope}`} disabled={exporting !== null} onClick={() => download(what, scope)}>
                    <span>{exporting === `${what}:${scope}` ? "Preparing…" : label}</span>
                    <span className="fh-muted fh-small">{hint}</span>
                  </button>
                ))}
                {exportNote && (
                  <div className="fh-menu-note fh-small" role="status" style={{ color: exportNote.ok ? T.muted : WARN }}>{exportNote.text}</div>
                )}
              </div>
            )}
            <div className="fh-tools">
              <input
                className="fh-search" type="search" value={text} onChange={(e) => setText(e.target.value)}
                placeholder="Search merchant, category, card, person or amount" aria-label="Search transactions"
              />
              <div className="fh-seg" role="group" aria-label="Type">
                {([["all", "All"], ["card", "Card"], ["in", "In"], ["out", "Out"], ["fx", "Conversions"]] as [Kind, string][]).map(([v, label]) => (
                  <button type="button" key={v} aria-pressed={kind === v} onClick={() => setKind(v)}>{label}</button>
                ))}
              </div>
            </div>
            <div className="fh-chips" role="group" aria-label="Filters">
              {(Object.keys(FLAG_LABEL) as Flag[]).map((f) => (
                <button type="button" className="fh-chip" key={f} aria-pressed={flags.includes(f)} onClick={() => toggleFlag(f)}>{FLAG_LABEL[f]}</button>
              ))}
            </div>
            <div className="fh-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Date</th><th>Who and what</th><th>Type</th><th className="r">Amount</th><th>Card and person</th><th>Paperwork</th>
                  </tr>
                </thead>
                <tbody>
                  {showing.map((t) => (
                    <tr
                      key={t.id} tabIndex={0} className={`pick${selected?.id === t.id ? " sel" : ""}`}
                      onClick={() => setSelected(t)} onKeyDown={(e) => { if (e.key === "Enter") setSelected(t); }}
                    >
                      <td className="fh-num fh-muted" style={{ whiteSpace: "nowrap" }}>{shortDate(t.at)}</td>
                      <td>
                        <div>{t.who ?? "—"}</div>
                        <div className="fh-muted fh-small">
                          {[t.kind === "card" ? t.category : t.what !== t.who ? t.what : null, t.team].filter(Boolean).join(" · ")}
                        </div>
                      </td>
                      <td><span className="fh-pill" style={{ color: KIND_COLOR[t.kind] }}>{KIND_LABEL[t.kind]}</span></td>
                      <td className="r fh-num" style={t.kind === "in" ? { color: POSITIVE } : undefined}>
                        {sign(t)}{money(t.amount, t.currency)}
                        {t.foreign_currency && <div className="fh-muted fh-small">charged {money(t.foreign_amount, t.foreign_currency)}</div>}
                      </td>
                      <td>
                        <div>{t.card_name ?? <span className="fh-muted">–</span>}</div>
                        <div className="fh-muted fh-small">{t.person ?? ""}</div>
                      </td>
                      <td>
                        {t.kind !== "card" ? <span className="fh-muted fh-small">n/a</span> : (
                          <>
                            {t.receipt_count > 0 ? <span className="fh-mark">Receipt</span> : <span className="fh-mark miss">No receipt</span>}
                            {t.accounting_stage && <span className={`fh-mark${t.accounting_stage === "IN_REVIEW" ? " miss" : ""}`}>{STAGE_LABEL[t.accounting_stage] ?? t.accounting_stage}</span>}
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                  {!txLoading && !txError && showing.length === 0 && (
                    <tr><td colSpan={6} className="fh-muted">Nothing matches. Clear the search, switch off a filter or widen the period.</td></tr>
                  )}
                  {txError && <tr><td colSpan={6} style={{ color: NEGATIVE }}>Could not load transactions: {txError}</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="fh-foot fh-small fh-muted">
              <span>
                {txLoading ? "Loading…" : `${showing.length} of ${page?.total ?? 0} transactions`}
                {page && showing.length < page.total && !txLoading && (
                  <> · <button type="button" className="fh-btn" onClick={() => load(showing.length)}>Show {Math.min(PAGE, page.total - showing.length)} more</button></>
                )}
              </span>
              {page && (
                <span>
                  Net of all {page.total}: <span className="fh-num">{page.net < 0 ? "−" : "+"}{money(Math.abs(page.net), cur)}</span>
                  {" · "}card spend <span className="fh-num">{money(page.card_spend, cur)}</span>
                </span>
              )}
            </div>
          </section>
        </>
      )}

      {selected && (
        <aside className="fh-drawer" aria-label="Transaction details">
          <button type="button" className="fh-btn" style={{ float: "right" }} onClick={() => setSelected(null)}>Close</button>
          <div className="fh-muted fh-small">{selected.what ?? KIND_LABEL[selected.kind]} · {shortDate(selected.at)}</div>
          <div style={{ fontSize: 18, fontWeight: 600, marginTop: 2 }}>{selected.who ?? "—"}</div>
          <div className="fh-num" style={{ fontSize: 22, marginTop: 6 }}>{sign(selected)}{money(selected.amount, selected.currency)}</div>
          <dl className="fh-kv">
            {selected.foreign_currency && (
              <><dt>Charged by the merchant</dt><dd className="fh-num">{money(selected.foreign_amount, selected.foreign_currency)}</dd></>
            )}
            {selected.category && <><dt>Category</dt><dd>{selected.category}</dd></>}
            {selected.card_name && <><dt>Card</dt><dd>{selected.card_name}</dd></>}
            {selected.person && <><dt>Person</dt><dd>{selected.person}</dd></>}
            {selected.team && <><dt>Team</dt><dd>{selected.team}</dd></>}
            {selected.kind === "fx" && <><dt>Conversion</dt><dd>{selected.fx_in ? "Arrived in this currency" : "Left this currency"}</dd></>}
            {selected.account_type && <><dt>Account</dt><dd>{selected.account_type === "CREDIT" ? "Credit account" : "Cash account"}</dd></>}
            {selected.kind === "card" && (
              <><dt>Accounting stage</dt><dd>{selected.accounting_stage ? STAGE_LABEL[selected.accounting_stage] ?? selected.accounting_stage : "—"}</dd></>
            )}
          </dl>
          {selected.kind === "card" && (
            <>
              <h3 className="fh-h" style={{ marginTop: 14 }}>Receipt</h3>
              <div className="fh-box">
                {selected.receipt_count > 0
                  ? <div>{selected.receipt_count === 1 ? "1 receipt" : `${selected.receipt_count} receipts`} attached in Float</div>
                  : <span className="fh-muted">No receipt. Add one on the transaction in Float and it shows here after the next sync.</span>}
                {selected.link && (
                  <div style={{ marginTop: 8 }}>
                    <a href={selected.link} target="_blank" rel="noopener noreferrer" style={{ color: T.primary }}>Open this transaction in Float</a>
                  </div>
                )}
                <div className="fh-muted fh-small" style={{ marginTop: 6 }}>Float does not send the file itself, only that it exists.</div>
              </div>
              <h3 className="fh-h" style={{ marginTop: 14 }}>Same merchant, last 12 months</h3>
              <div className="fh-box fh-small">
                {history === null ? <span className="fh-muted">Loading…</span> : history.length === 0 ? <span className="fh-muted">Nothing else.</span> : history.map((h) => (
                  <div key={h.id} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                    <span className="fh-muted">{shortDate(h.at)} · {h.card_name ?? h.what ?? ""}</span>
                    <span className="fh-num">{sign(h)}{money(h.amount, h.currency)}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </aside>
      )}
    </div>
  );
}
