"use client";

import { ArrowRight, ChevronDown, Loader2, Sparkles } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { formatDate } from "@/lib/format";
import { formatMetric, type StockPick } from "@/lib/stocks";
import { verdictTone } from "@/lib/tones";
import { cn } from "@/lib/utils";

const POLL_MS = 5000;
const STALE_DAYS = 7;
const BATCH = 5;

const METRICS: { key: string; label: string; unit: "₹ Cr" | "%" | "x" }[] = [
  { key: "market_cap_cr", label: "Mcap", unit: "₹ Cr" },
  { key: "pe", label: "P/E", unit: "x" },
  { key: "roce", label: "ROCE", unit: "%" },
  { key: "profit_cagr_3y", label: "Profit 3y", unit: "%" },
  { key: "return_1y", label: "1y return", unit: "%" },
];

const VERDICT_HINT: Record<string, string> = {
  Strong: "Fundamentals and evidence hold up: worth a closer look",
  Watch: "Mixed: some strengths, some open questions",
  Avoid: "Serious risks or weak evidence",
};

const isActive = (p: StockPick) => p.research_status === "queued" || p.research_status === "running";

function needsResearch(pick: StockPick, now: number): boolean {
  if (isActive(pick)) return false;
  if (!pick.researched_at) return true;
  return (now - new Date(pick.researched_at).getTime()) / 86_400_000 >= STALE_DAYS;
}

function metricText(pick: StockPick, key: string, unit: "₹ Cr" | "%" | "x"): string {
  // Banks and NBFCs have no ROCE: show ROE instead.
  const value = pick.stock.metrics[key] ?? (key === "roce" ? pick.stock.metrics.roe : null);
  if (value == null) return "—";
  if (unit === "₹ Cr") {
    // Compact, so it fits the card: ₹1.67L Cr, ₹14.1K Cr, ₹950 Cr.
    if (value >= 100_000) return `₹${(value / 100_000).toFixed(2)}L Cr`;
    if (value >= 1_000) return `₹${(value / 1_000).toFixed(1)}K Cr`;
    return `₹${Math.round(value)} Cr`;
  }
  return unit === "x" ? value.toFixed(1) : formatMetric(value, unit);
}

function PickCard({
  pick,
  now,
  canRun,
  onResearch,
}: {
  pick: StockPick;
  now: number;
  canRun: boolean;
  onResearch: (symbol: string) => void;
}) {
  const { stock } = pick;
  const active = isActive(pick);
  const href = `/stocks/${encodeURIComponent(stock.symbol)}`;
  const ret = stock.metrics.return_1y;

  return (
    <Card size="sm" className={cn("transition-shadow hover:shadow-md", pick.verdict === "Strong" && "ring-success/50")}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <span className="grid size-6 shrink-0 place-items-center rounded-md bg-muted text-xs font-semibold tabular-nums">
            {pick.rank}
          </span>
          <Link href={href} className="hover:underline">
            {stock.symbol}
          </Link>
        </CardTitle>
        <CardDescription className="truncate" title={stock.name}>
          {stock.name}
        </CardDescription>
        <CardAction>
          {pick.verdict ? (
            <Badge variant={verdictTone(pick.verdict)}>{pick.verdict}</Badge>
          ) : active ? (
            <Badge variant="info">
              <Loader2 className="animate-spin" /> Researching
            </Badge>
          ) : (
            <Badge variant="outline">No AI yet</Badge>
          )}
        </CardAction>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-3">
        <div className="flex flex-wrap gap-1">
          {pick.screens.map((s) => (
            <Badge key={s} variant="secondary" className="font-normal">
              {s}
            </Badge>
          ))}
        </div>

        <dl className="grid grid-cols-5 gap-2 rounded-lg border bg-muted/40 px-2 py-2 text-center">
          {METRICS.map((m) => (
            <div key={m.key} className="min-w-0">
              <dt className="truncate text-[10px] text-muted-foreground">
                {m.key === "roce" && stock.is_financial ? "ROE" : m.label}
              </dt>
              <dd
                className={cn(
                  "truncate text-xs font-semibold tabular-nums",
                  m.key === "return_1y" && ret != null && (ret >= 0 ? "text-success" : "text-destructive"),
                )}
              >
                {metricText(pick, m.key, m.unit)}
              </dd>
            </div>
          ))}
        </dl>

        {pick.verdict ? (
          <div className="space-y-2">
            <p className="text-xs text-muted-foreground">
              {VERDICT_HINT[pick.verdict]}
              {pick.confidence ? ` · ${pick.confidence} confidence` : ""}
              {pick.researched_at ? ` · ${formatDate(pick.researched_at)}` : ""}
            </p>
            {pick.conclusion ? <p className="line-clamp-3 leading-6">{pick.conclusion}</p> : null}
            {pick.strengths.length || pick.risks.length ? (
              <Collapsible>
                <CollapsibleTrigger asChild>
                  <Button variant="link" size="xs" className="group h-auto px-0">
                    Strengths and risks
                    <ChevronDown className="transition-transform group-data-[state=open]:rotate-180" />
                  </Button>
                </CollapsibleTrigger>
                <CollapsibleContent className="mt-2 grid gap-3 text-xs sm:grid-cols-2">
                  <ul className="space-y-1">
                    {pick.strengths.map((s) => (
                      <li key={s} className="flex gap-1.5">
                        <span className="text-success">+</span>
                        {s}
                      </li>
                    ))}
                  </ul>
                  <ul className="space-y-1">
                    {pick.risks.map((r) => (
                      <li key={r} className="flex gap-1.5">
                        <span className="text-destructive">−</span>
                        {r}
                      </li>
                    ))}
                  </ul>
                </CollapsibleContent>
              </Collapsible>
            ) : null}
          </div>
        ) : null}
      </CardContent>

      <CardFooter className="justify-between gap-2">
        <Button asChild variant="ghost" size="sm" className="-ml-2">
          <Link href={href}>
            Full analysis <ArrowRight />
          </Link>
        </Button>
        {needsResearch(pick, now) ? (
          <Button size="sm" variant="outline" disabled={!canRun} onClick={() => onResearch(stock.symbol)}>
            <Sparkles /> {pick.verdict ? "Refresh AI" : "Run AI research"}
          </Button>
        ) : null}
      </CardFooter>
    </Card>
  );
}

/** The shortlist (stocks passing the most presets) with AI verdicts and research buttons. */
export function TopPicks({
  initial,
  aiEnabled,
  signedIn,
}: {
  initial: StockPick[];
  aiEnabled: boolean;
  signedIn: boolean;
}) {
  const [picks, setPicks] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [now] = useState(() => Date.now());

  const refresh = useCallback(async () => {
    const response = await fetch("/api/stocks/picks", { cache: "no-store" });
    if (response.ok) setPicks((await response.json()) as StockPick[]);
  }, []);

  const anyActive = picks.some(isActive);
  useEffect(() => {
    if (!anyActive) return;
    const timer = window.setInterval(() => refresh().catch(() => undefined), POLL_MS);
    return () => window.clearInterval(timer);
  }, [anyActive, refresh]);

  const start = async (symbols: string[]) => {
    setError(null);
    for (const symbol of symbols) {
      const response = await fetch(`/api/stocks/${encodeURIComponent(symbol)}/research`, { method: "POST" });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { detail?: string } | null;
        setError(body?.detail ?? `Could not start research for ${symbol} (HTTP ${response.status}).`);
        break;
      }
    }
    await refresh().catch(() => undefined);
  };

  const canRun = aiEnabled && signedIn;
  const batch = picks.slice(0, BATCH).filter((p) => needsResearch(p, now)).map((p) => p.stock.symbol);
  const researched = picks.filter((p) => p.verdict).length;

  return (
    <section aria-labelledby="top-picks" className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h2 id="top-picks" className="text-xl font-semibold tracking-tight">
            Top {picks.length} picks
          </h2>
          <p className="max-w-2xl text-sm text-muted-foreground">
            Stocks passing the most of our rule-based screens, no AI needed to pick them. {researched} of{" "}
            {picks.length} have AI research; runs go one at a time, 2–5 minutes each.
          </p>
        </div>
        {batch.length ? (
          <Button disabled={!canRun || anyActive} onClick={() => start(batch)}>
            {anyActive ? <Loader2 className="animate-spin" /> : <Sparkles />}
            {anyActive ? "Research running…" : `Research top ${BATCH} (${batch.length} to do)`}
          </Button>
        ) : null}
      </div>

      {!aiEnabled || !signedIn || error ? (
        <Alert variant={error ? "destructive" : "default"}>
          <AlertDescription>
            {error ??
              (!aiEnabled ? (
                <>
                  AI is off: set <code className="font-mono">LLM_ENABLED=true</code> in backend/.env.local to research
                  picks.
                </>
              ) : (
                "Sign in to run AI research."
              ))}
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {picks.map((pick) => (
          <PickCard
            key={pick.stock.symbol}
            pick={pick}
            now={now}
            canRun={canRun && !isActive(pick)}
            onResearch={(symbol) => start([symbol])}
          />
        ))}
      </div>
      <p className="text-xs text-muted-foreground">
        AI verdicts are Strong / Watch / Avoid on the evidence, not buy or sell calls. Not investment advice.
      </p>
    </section>
  );
}
