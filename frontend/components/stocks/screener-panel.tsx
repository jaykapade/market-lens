import { ExternalLink } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDateTime } from "@/lib/format";
import { formatMetric, type ScreenerView, type StockField } from "@/lib/stocks";
import { cn } from "@/lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

const QUARTERS_SHOWN = 8;

function Holdings({ holding }: { holding: NonNullable<ScreenerView["shareholding"]> }) {
  const start = Math.max(0, holding.periods.length - QUARTERS_SHOWN);
  const periods = holding.periods.slice(start);
  return (
    <CardContent>
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead />
            {periods.map((p) => (
              <TableHead key={p} className="whitespace-nowrap text-right font-medium">
                {p}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {Object.entries(holding.rows).map(([holder, values]) => {
            const shown = values.slice(start);
            return (
              <TableRow key={holder}>
                <TableHead scope="row" className="font-medium text-foreground">
                  {holder}
                </TableHead>
                {shown.map((v, i) => {
                  const prev = i > 0 ? shown[i - 1] : null;
                  const moved = v != null && prev != null ? v - prev : 0;
                  return (
                    <TableCell
                      key={periods[i]}
                      className={cn(
                        "text-right tabular-nums",
                        moved >= 0.5 && "text-success",
                        moved <= -0.5 && "text-destructive",
                      )}
                    >
                      {v == null ? "—" : `${v.toFixed(2)}%`}
                    </TableCell>
                  );
                })}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </CardContent>
  );
}

function Growth({ growth }: { growth: ScreenerView["growth"] }) {
  const entries = Object.entries(growth);
  if (!entries.length) return null;
  return (
    <div className="grid gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-2 lg:grid-cols-4">
      {entries.map(([title, ranges]) => (
        <div key={title} className="bg-card px-4 py-3">
          <p className="text-xs font-medium text-muted-foreground">{title}</p>
          <dl className="mt-1.5 space-y-0.5 text-sm">
            {Object.entries(ranges).map(([period, value]) => (
              <div key={period} className="flex justify-between gap-3">
                <dt className="text-muted-foreground">{period}</dt>
                <dd className={cn("font-medium tabular-nums", value != null && value < 0 && "text-destructive")}>
                  {value == null ? "—" : `${value}%`}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      ))}
    </div>
  );
}

/** Screener.in extras for the owner's shortlist (never shown to other users). */
export function ScreenerPanel({
  view,
  metrics,
  fields,
}: {
  view: ScreenerView;
  metrics: Record<string, number | null>;
  fields: StockField[];
}) {
  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Long-term quality</CardTitle>
          <CardDescription>From Screener.in, for your shortlist only. Hover a ratio for how it is calculated.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-3 lg:grid-cols-5">
          {fields.map((f) => (
            <div key={f.key} className="bg-card px-4 py-3" title={f.description}>
              <dt className="text-xs text-muted-foreground">{f.label}</dt>
              <dd
                className={cn(
                  "mt-1 font-semibold tabular-nums",
                  metrics[f.key] == null && "text-muted-foreground/60",
                  f.key.endsWith("_change_1y") && metrics[f.key] != null && (metrics[f.key]! >= 0 ? "text-success" : "text-destructive"),
                )}
              >
                {f.key.endsWith("_change_1y") && metrics[f.key] != null
                  ? `${metrics[f.key]! >= 0 ? "+" : ""}${metrics[f.key]!.toFixed(2)} pts`
                  : formatMetric(metrics[f.key], f.unit)}
              </dd>
            </div>
          ))}
        </dl>
          <Growth growth={view.growth} />
        </CardContent>
      </Card>

      {view.shareholding ? (
        <Card>
          <CardHeader>
            <CardTitle>Shareholding pattern</CardTitle>
            <CardDescription>Percent of shares by quarter. Green/red marks a move of half a point or more.</CardDescription>
          </CardHeader>
          <Holdings holding={view.shareholding} />
        </Card>
      ) : null}

      {view.pros.length || view.cons.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Pros and cons</CardTitle>
            <CardDescription>Screener.in&apos;s machine-generated checklist. Do your own analysis.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-6 sm:grid-cols-2">
            {[
              { title: "Pros", items: view.pros, tone: "text-success" },
              { title: "Cons", items: view.cons, tone: "text-destructive" },
            ].map((list) => (
              <div key={list.title}>
                <p className={cn("text-sm font-semibold", list.tone)}>{list.title}</p>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
                  {list.items.length ? list.items.map((item) => <li key={item}>{item}</li>) : <li className="text-muted-foreground">None listed</li>}
                </ul>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      <p className="text-xs text-muted-foreground">
        Screener.in data ({view.consolidated ? "consolidated" : "standalone"})
        {view.fetched_at ? `, fetched ${formatDateTime(view.fetched_at)}` : ""} — for your personal use only; not
        shared with other users or in emails.{" "}
        {view.url ? (
          <a href={view.url} target="_blank" rel="noreferrer" className="font-medium hover:text-foreground hover:underline">
            Open on Screener.in <ExternalLink className="inline size-3" />
          </a>
        ) : null}
      </p>
    </>
  );
}
