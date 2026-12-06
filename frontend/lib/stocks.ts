/**
 * Stock screener: API types, fetchers and `/stocks` URL state.
 *
 * Filters travel as `f=roce>=15` strings, the same syntax the backend and
 * CLI use, so a URL is a saved screen.
 */

import { apiFetch } from "@/lib/api";
import { formatCurrency, formatNumber } from "@/lib/format";
import type { ResearchOutput, ResearchStatus } from "@/lib/types";

export interface StockField {
  key: string;
  label: string;
  unit: "₹" | "₹ Cr" | "%" | "x";
  better: "high" | "low" | null;
  description: string;
  /** "screener" fields exist only for the owner's Screener.in shortlist. */
  group: "core" | "screener";
}

export interface StockPreset {
  key: string;
  label: string;
  description: string;
  filters: string[];
  sort: string;
  order: "asc" | "desc";
}

export interface StocksMeta {
  fields: StockField[];
  presets: StockPreset[];
  /** True when this request may see Screener.in data (the owner). */
  personal: boolean;
  sectors: { name: string; count: number }[];
  coverage: {
    listed: number;
    with_data: number;
    failed: number;
    last_fetched_at: string | null;
    /** Stocks with Screener.in data (0 unless personal). */
    screener: number;
  };
  source: string;
}

export interface StockRow {
  symbol: string;
  name: string;
  series: string;
  sector: string | null;
  industry: string | null;
  is_financial: boolean;
  sector_pe: number | null;
  fetched_at: string | null;
  error: string | null;
  metrics: Record<string, number | null>;
}

export interface StockPage {
  items: StockRow[];
  total: number;
  limit: number;
  offset: number;
  filters: string[];
  sort: string;
  order: "asc" | "desc";
}

export interface PeriodPoint {
  period: string;
  revenue_cr: number | null;
  operating_income_cr: number | null;
  net_income_cr: number | null;
}

export interface ScreenerView {
  url: string | null;
  consolidated: boolean;
  fetched_at: string | null;
  error: string | null;
  ratios: Record<string, number[]>;
  growth: Record<string, Record<string, number | null>>;
  shareholding: { periods: string[]; rows: Record<string, (number | null)[]> } | null;
  pros: string[];
  cons: string[];
}

export interface StockDetail extends StockRow {
  isin: string | null;
  listing_date: string | null;
  fiscal_year_end: string | null;
  statements_source: "yahoo" | "screener";
  /** Labels of the presets this stock passes today. */
  screens_passed: string[];
  screener: ScreenerView | null;
  annual: PeriodPoint[];
  quarterly: PeriodPoint[];
  prices: { date: string; close: number }[];
  peers: StockRow[];
}

export const PAGE_SIZE = 50;

export interface StocksQuery {
  preset?: string;
  filters: string[];
  q?: string;
  sector?: string;
  sort?: string;
  order?: "asc" | "desc";
  page: number;
}

type RawParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string | undefined {
  const raw = Array.isArray(value) ? value[0] : value;
  return raw?.trim() ? raw.trim() : undefined;
}

export function parseStocksQuery(params: RawParams): StocksQuery {
  const f = params.f;
  const page = Number(first(params.page));
  const order = first(params.order);
  return {
    preset: first(params.preset),
    filters: (Array.isArray(f) ? f : f ? [f] : []).map((x) => x.trim()).filter(Boolean),
    q: first(params.q)?.slice(0, 100),
    sector: first(params.sector),
    sort: first(params.sort),
    order: order === "asc" || order === "desc" ? order : undefined,
    page: Number.isInteger(page) && page > 1 ? page : 1,
  };
}

function toParams(query: StocksQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.preset) params.set("preset", query.preset);
  for (const filter of query.filters) params.append("f", filter);
  if (query.q) params.set("q", query.q);
  if (query.sector) params.set("sector", query.sector);
  if (query.sort) params.set("sort", query.sort);
  if (query.order) params.set("order", query.order);
  return params;
}

/** `/stocks` URL for a query plus overrides; any change but `page` resets to page 1. */
export function stocksHref(query: StocksQuery, overrides: Partial<StocksQuery> = {}): string {
  const next = { ...query, page: 1, ...overrides };
  const params = toParams(next);
  if (next.page > 1) params.set("page", String(next.page));
  const search = params.toString();
  return search ? `/stocks?${search}` : "/stocks";
}

/** A stock AI research run; same output shape as IPO research. */
export interface StockResearchDetail {
  id: number;
  symbol: string;
  /** True when the evidence included Screener.in data (owner-only). */
  personal: boolean;
  status: ResearchStatus;
  stage: string | null;
  error: string | null;
  prompt_version: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  stages: string[];
  outputs: ResearchOutput[];
  latest_completed: StockResearchDetail | null;
}

/** A shortlist stock (passes the most presets) with its newest AI verdict, if any. */
export interface StockPick {
  rank: number;
  stock: StockRow;
  screens: string[];
  research_status: ResearchStatus | null;
  researched_at: string | null;
  verdict: "Strong" | "Watch" | "Avoid" | null;
  confidence: string | null;
  conclusion: string | null;
  strengths: string[];
  risks: string[];
}

export const PICKS_LIMIT = 10;

/**
 * Server-side fetchers. `headers` comes from `personalHeaders()`
 * (lib/stocks-server.ts) and unlocks Screener.in data for the owner only.
 */
export const stocksApi = {
  meta(headers?: HeadersInit): Promise<StocksMeta> {
    return apiFetch<StocksMeta>("/api/stocks/meta", { headers });
  },
  list(query: StocksQuery, headers?: HeadersInit): Promise<StockPage> {
    const params = toParams(query);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String((query.page - 1) * PAGE_SIZE));
    return apiFetch<StockPage>(`/api/stocks?${params.toString()}`, { headers });
  },
  get(symbol: string, headers?: HeadersInit): Promise<StockDetail> {
    return apiFetch<StockDetail>(`/api/stocks/${encodeURIComponent(symbol)}`, { headers });
  },
  picks(headers?: HeadersInit): Promise<StockPick[]> {
    return apiFetch<StockPick[]>(`/api/stocks/picks?limit=${PICKS_LIMIT}`, { headers });
  },
  research(symbol: string, headers?: HeadersInit): Promise<StockResearchDetail | null> {
    return apiFetch<StockResearchDetail | null>(
      `/api/stocks/${encodeURIComponent(symbol)}/research`,
      { headers },
    );
  },
};

/** Format a metric by its field unit. */
export function formatMetric(value: number | null | undefined, unit: StockField["unit"]): string {
  if (value == null) return "—";
  switch (unit) {
    case "₹":
      return formatCurrency(value);
    case "₹ Cr":
      return `₹${formatNumber(Math.round(value))} Cr`;
    case "%":
      return `${value.toFixed(1)}%`;
    default:
      return `${value.toFixed(2)}×`;
  }
}

/** Readable filter text, e.g. `roce>=15` → `ROCE ≥ 15%`. */
export function describeFilter(filter: string, fields: StockField[]): string {
  const match = /^([a-z0-9_]+)(>=|<=|>|<)(-?[\d.]+)$/.exec(filter);
  if (!match) return filter;
  const [, key, op, value] = match;
  const field = fields.find((f) => f.key === key);
  const symbol = { ">=": "≥", "<=": "≤", ">": ">", "<": "<" }[op];
  const unit = field?.unit === "%" ? "%" : field?.unit === "x" ? "×" : field?.unit === "₹ Cr" ? " Cr" : "";
  return `${field?.label ?? key} ${symbol} ${value}${unit}`;
}

export function externalLinks(symbol: string): { label: string; href: string }[] {
  const s = encodeURIComponent(symbol);
  return [
    { label: "Screener.in", href: `https://www.screener.in/company/${s}/consolidated/` },
    { label: "TradingView", href: `https://www.tradingview.com/symbols/NSE-${s}/` },
    { label: "NSE", href: `https://www.nseindia.com/get-quotes/equity?symbol=${s}` },
  ];
}
