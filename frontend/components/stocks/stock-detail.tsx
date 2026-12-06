import { ArrowLeft, ExternalLink } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { currentEmail } from "@/auth";
import { ApiUnavailable } from "@/components/dashboard/api-unavailable";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { api, ApiError } from "@/lib/api";
import { formatDate, formatDateTime, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  externalLinks,
  formatMetric,
  stocksApi,
  type PeriodPoint,
  type StockField,
  type StockRow,
} from "@/lib/stocks";
import { personalHeaders } from "@/lib/stocks-server";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { PriceChart } from "./price-chart";
import { ScreenerPanel } from "./screener-panel";
import { StockResearch } from "./stock-research";

const PEER_COLUMNS = ["market_cap_cr", "pe", "roe", "roce", "profit_cagr_3y", "return_1y"];

function periodLabel(period: string, quarterly: boolean): string {
  const date = new Date(`${period}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return period;
  if (quarterly) {
    return date.toLocaleDateString("en-IN", { month: "short", year: "2-digit", timeZone: "UTC" });
  }
  // Indian fiscal year ending March 2026 → FY26.
  return `FY${String(date.getUTCMonth() < 3 ? date.getUTCFullYear() : date.getUTCFullYear() + 1).slice(-2)}`;
}

function Results({
  title,
  points,
  quarterly,
  source,
}: {
  title: string;
  points: PeriodPoint[];
  quarterly: boolean;
  source: string;
}) {
  if (points.length === 0) return null;
  const rows: { label: string; value: (p: PeriodPoint) => number | null }[] = [
    { label: "Revenue", value: (p) => p.revenue_cr },
    { label: "Operating profit", value: (p) => p.operating_income_cr },
    {
      label: "OPM %",
      value: (p) => (p.revenue_cr && p.operating_income_cr != null ? (p.operating_income_cr / p.revenue_cr) * 100 : null),
    },
    { label: "Net profit", value: (p) => p.net_income_cr },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{`₹ crore, ${source}.`}</CardDescription>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead />
              {points.map((p) => (
                <TableHead key={p.period} className="whitespace-nowrap text-right font-medium">
                  {periodLabel(p.period, quarterly)}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.label}>
                <TableHead scope="row" className="font-medium text-foreground">
                  {row.label}
                </TableHead>
                {points.map((p) => {
                  const v = row.value(p);
                  return (
                    <TableCell
                      key={p.period}
                      className={cn("text-right tabular-nums", v != null && v < 0 && "text-destructive")}
                    >
                      {v == null ? "—" : row.label.endsWith("%") ? `${v.toFixed(0)}%` : formatNumber(v)}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function Peers({ peers, fields }: { peers: StockRow[]; fields: Map<string, StockField> }) {
  const columns = PEER_COLUMNS.map((k) => fields.get(k)).filter((f): f is StockField => Boolean(f));
  return (
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Company</TableHead>
            {columns.map((f) => (
              <TableHead key={f.key} className="whitespace-nowrap text-right font-medium">
                {f.label}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {peers.map((peer) => (
            <TableRow key={peer.symbol}>
              <TableCell>
                <Link href={`/stocks/${encodeURIComponent(peer.symbol)}`} className="font-medium hover:underline">
                  {peer.symbol}
                </Link>
                <p className="max-w-56 truncate text-xs text-muted-foreground">{peer.name}</p>
              </TableCell>
              {columns.map((f) => (
                <TableCell key={f.key} className="whitespace-nowrap text-right tabular-nums">
                  {formatMetric(peer.metrics[f.key], f.unit)}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CardContent>
  );
}

export async function StockDetailContent({ params }: { params: Promise<{ symbol: string }> }) {
  const { symbol } = await params;
  let stock;
  let meta;
  let research;
  let health;
  let email;
  try {
    const headers = await personalHeaders();
    const decoded = decodeURIComponent(symbol);
    [stock, meta, research, health, email] = await Promise.all([
      stocksApi.get(decoded, headers),
      stocksApi.meta(headers),
      stocksApi.research(decoded, headers).catch(() => null),
      api.health().catch(() => null),
      currentEmail(),
    ]);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    if (error instanceof ApiError) return <ApiUnavailable error={error} />;
    throw error;
  }

  const fields = new Map(meta.fields.map((f) => [f.key, f]));
  const coreFields = meta.fields.filter((f) => f.group === "core");
  const screenerFields = meta.fields.filter((f) => f.group === "screener");
  const statementSource =
    stock.statements_source === "screener"
      ? `Screener.in, ${stock.screener?.consolidated === false ? "standalone" : "consolidated"}`
      : "consolidated where Yahoo has it";
  const m = stock.metrics;
  const change = m.return_1y;
  const hasData = m.price != null;

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2 text-muted-foreground">
        <Link href="/stocks">
          <ArrowLeft /> Stock screener
        </Link>
      </Button>

      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-muted-foreground">
            NSE: {stock.symbol}
            {stock.series === "BE" ? " · trade-for-trade" : ""}
          </p>
          <h1 className="text-3xl font-semibold tracking-tight">{stock.name}</h1>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {[stock.sector, stock.industry].filter(Boolean).join(" · ") || "Sector unknown"}
            {stock.is_financial ? <Badge variant="info">Financial — read ROE, not ROCE</Badge> : null}
          </div>
        </div>
        {hasData ? (
          <div className="text-right">
            <p className="text-3xl font-semibold tabular-nums">{formatMetric(m.price, "₹")}</p>
            {change != null ? (
              <p className={cn("text-sm font-medium", change >= 0 ? "text-success" : "text-destructive")}>
                {change >= 0 ? "+" : ""}
                {change.toFixed(1)}% in 1 year
              </p>
            ) : null}
          </div>
        ) : null}
      </div>

      {!hasData ? (
        <Card>
          <EmptyState
            title="No data fetched for this stock yet"
            description={
              stock.error
                ? `The last fetch failed: ${stock.error}`
                : `Run \`uv run python -m src.main stocks refresh --symbols ${stock.symbol}\` from backend/.`
            }
          />
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Key ratios</CardTitle>
              <CardDescription>Hover a ratio for how it is calculated.</CardDescription>
            </CardHeader>
            <CardContent>
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-3 lg:grid-cols-6">
              {coreFields.map((f) => (
                <div key={f.key} className="bg-card px-4 py-3" title={f.description}>
                  <dt className="text-xs text-muted-foreground">{f.label}</dt>
                  <dd className={cn("mt-1 font-semibold tabular-nums", m[f.key] == null && "text-muted-foreground/60")}>
                    {formatMetric(m[f.key], f.unit)}
                    {f.key === "pe_vs_sector" && stock.sector_pe ? (
                      <span className="ml-1 text-[11px] font-normal text-muted-foreground">
                        (peers {stock.sector_pe.toFixed(1)})
                      </span>
                    ) : null}
                  </dd>
                </div>
              ))}
            </dl>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Price</CardTitle>
              <CardDescription>Weekly close, last two years.</CardDescription>
            </CardHeader>
            <CardContent>
              <PriceChart prices={stock.prices} />
            </CardContent>
          </Card>

          {stock.screener ? (
            <ScreenerPanel view={stock.screener} metrics={m} fields={screenerFields} />
          ) : null}

          <Results title="Quarterly results" points={stock.quarterly} quarterly source={statementSource} />
          <Results title="Profit & loss" points={stock.annual} quarterly={false} source={statementSource} />

          {stock.peers.length ? (
            <Card>
              <CardHeader>
                <CardTitle>Peers</CardTitle>
                <CardDescription>{`Largest companies in ${stock.industry}.`}</CardDescription>
              </CardHeader>
              <Peers peers={stock.peers} fields={fields} />
            </Card>
          ) : null}

          <StockResearch
            symbol={stock.symbol}
            initial={research ?? null}
            aiEnabled={Boolean(health?.ai.enabled)}
            signedIn={Boolean(email)}
            screensPassed={stock.screens_passed}
          />
        </>
      )}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
        <span>
          {stock.fetched_at ? `Data fetched ${formatDateTime(stock.fetched_at)}` : "Never fetched"}
          {stock.listing_date ? ` · Listed ${formatDate(stock.listing_date)}` : ""}
          {stock.isin ? ` · ISIN ${stock.isin}` : ""}
        </span>
        <span className="flex gap-3">
          Cross-check:
          {externalLinks(stock.symbol).map((link) => (
            <a key={link.label} href={link.href} target="_blank" rel="noreferrer" className="font-medium hover:text-foreground hover:underline">
              {link.label} <ExternalLink className="inline size-3" />
            </a>
          ))}
        </span>
      </div>
    </div>
  );
}
