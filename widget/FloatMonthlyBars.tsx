/// <reference path="./nousviz_widget_types.d.ts" />
/**
 * FloatMonthlyBars — monthly bars as small multiples, one chart per currency.
 *
 * Declarative bar_chart panels take a single y series, and amounts in
 * different currencies must never share an axis or a total. This widget
 * groups rows by `series_key` (default "currency") and draws one inline-SVG
 * bar chart per group, each with its own scale.
 *
 * Dashboard YAML config consumed:
 *   query       : SQL returning rows of (period, series, value)
 *   title       : optional panel title
 *   period_key  : column for the x axis (default "month", 'YYYY-MM')
 *   series_key  : column to split charts by (default "currency")
 *   value_key   : column for bar height (default "total")
 *   engine      : "postgres"
 *   empty_text  : message when the query returns no rows
 *
 * Colours come from host theme tokens so it reads in light and dark mode.
 */

import { useEffect, useMemo, useState } from "react";

interface Config {
  query: string;
  title?: string;
  period_key?: string;
  series_key?: string;
  value_key?: string;
  engine?: string;
  empty_text?: string;
}

type Row = Record<string, unknown>;

interface Series {
  key: string;
  periods: string[];
  values: number[];
}

function asNumber(x: unknown): number {
  if (typeof x === "number" && Number.isFinite(x)) return x;
  if (typeof x === "string") {
    const n = Number(x);
    return Number.isFinite(n) ? n : 0;
  }
  return 0;
}

function fmtMoney(n: number): string {
  return n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function fmtAxis(n: number): string {
  const a = Math.abs(n);
  if (a >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (a >= 1_000) return `${(n / 1_000).toFixed(a >= 10_000 ? 0 : 1)}k`;
  return Math.round(n).toString();
}

function monthLabel(p: string): string {
  const [y, m] = p.split("-");
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const i = Number(m) - 1;
  return i >= 0 && i < 12 ? `${names[i]} ${y.slice(2)}` : p;
}

function Chart({ series }: { series: Series }) {
  const [hover, setHover] = useState<number | null>(null);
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
  const y = (v: number) => padT + ((max - v) / span) * innerH;
  const labelEvery = Math.max(1, Math.ceil(n / 8));
  const latest = series.values[n - 1] ?? 0;

  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 4 }}>
        <span style={{ fontWeight: 600, color: "hsl(var(--foreground))" }}>{series.key}</span>
        <span style={{ fontSize: 12, color: "hsl(var(--muted-foreground))" }}>
          {hover !== null
            ? `${monthLabel(series.periods[hover])}: ${fmtMoney(series.values[hover])}`
            : `Latest ${monthLabel(series.periods[n - 1] ?? "")}: ${fmtMoney(latest)}`}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Monthly totals in ${series.key}`}>
        {[max, (max + min) / 2, min].map((v, i) => (
          <g key={i}>
            <line x1={padL} x2={W - 8} y1={y(v)} y2={y(v)} stroke="hsl(var(--border))" strokeWidth={1} />
            <text x={padL - 6} y={y(v) + 4} textAnchor="end" fontSize={10} fill="hsl(var(--muted-foreground))">
              {fmtAxis(v)}
            </text>
          </g>
        ))}
        {series.values.map((v, i) => {
          const x = padL + i * slot + (slot - barW) / 2;
          const top = Math.min(y(v), y(0));
          const h = Math.max(1, Math.abs(y(v) - y(0)));
          return (
            <g key={series.periods[i]} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={padL + i * slot} y={padT} width={slot} height={innerH} fill="transparent" />
              <rect
                x={x}
                y={top}
                width={barW}
                height={h}
                rx={2}
                fill="hsl(var(--primary))"
                opacity={hover === null || hover === i ? 1 : 0.45}
              />
              {i % labelEvery === 0 && (
                <text x={x + barW / 2} y={H - 6} textAnchor="middle" fontSize={10} fill="hsl(var(--muted-foreground))">
                  {monthLabel(series.periods[i])}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default function FloatMonthlyBars(props: CustomWidgetProps) {
  const config = props.config as unknown as Config;
  const {
    query,
    title,
    period_key = "month",
    series_key = "currency",
    value_key = "total",
    engine = "postgres",
    empty_text = "No data yet. Run a sync from the Settings tab.",
  } = config;

  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    if (!query) {
      setError("No query configured");
      setLoaded(true);
      return;
    }
    window.NousViz.widgets
      .apiFetch("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql: query, engine }),
      })
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data: unknown) => {
        if (cancelled) return;
        const dataRows = (data as { rows?: Row[] })?.rows ?? (Array.isArray(data) ? (data as Row[]) : []);
        setRows(dataRows);
        setLoaded(true);
      })
      .catch((e: Error) => {
        if (cancelled) return;
        setError(e.message);
        setLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, [query, engine]);

  const series: Series[] = useMemo(() => {
    const groups = new Map<string, Map<string, number>>();
    for (const r of rows) {
      const k = String(r[series_key] ?? "");
      const p = String(r[period_key] ?? "");
      if (!k || !p) continue;
      if (!groups.has(k)) groups.set(k, new Map());
      const g = groups.get(k)!;
      g.set(p, (g.get(p) ?? 0) + asNumber(r[value_key]));
    }
    return Array.from(groups.entries())
      .map(([key, g]) => {
        const periods = Array.from(g.keys()).sort();
        return { key, periods, values: periods.map((p) => g.get(p) ?? 0) };
      })
      .sort((a, b) => a.key.localeCompare(b.key));
  }, [rows, period_key, series_key, value_key]);

  return (
    <div className="bg-card border border-border rounded-lg p-4" style={{ colorScheme: "light dark" }}>
      {title && <div className="text-sm font-medium mb-3 text-foreground">{title}</div>}
      {!loaded && <div className="text-xs text-muted-foreground">Loading…</div>}
      {loaded && error && (
        <div className="text-xs" style={{ color: "hsl(var(--destructive))" }}>Query failed: {error}</div>
      )}
      {loaded && !error && series.length === 0 && (
        <div className="text-xs text-muted-foreground">{empty_text}</div>
      )}
      {loaded && !error && series.length > 0 && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 16 }}>
          {series.map((s) => (
            <Chart key={s.key} series={s} />
          ))}
        </div>
      )}
    </div>
  );
}
