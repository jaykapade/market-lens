"use client";

import { Loader2, Sparkles } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { ResearchView } from "@/components/research/research-view";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle, CardDescription, CardAction } from "@/components/ui/card";
import { formatDateTime } from "@/lib/format";
import type { StockResearchDetail } from "@/lib/stocks";
import { cn } from "@/lib/utils";

const POLL_MS = 3000;
const STALE_DAYS = 7;

const STAGES: { key: string; label: string }[] = [
  { key: "gather", label: "Using our numbers; searching the web only for what they can&apos;t answer" },
  { key: "perspectives", label: "Four isolated perspectives: business, financials, valuation, risks" },
  { key: "verify", label: "Independent verifier checking every finding" },
  { key: "challenge", label: "Challenger ruling on disputes" },
  { key: "synthesis", label: "Overall assessment" },
];

function isActive(run: StockResearchDetail | null): boolean {
  return run?.status === "queued" || run?.status === "running";
}

function Progress({ run }: { run: StockResearchDetail }) {
  const current = run.status === "queued" ? -1 : STAGES.findIndex((s) => s.key === run.stage);
  return (
    <ol className="space-y-2.5" aria-live="polite">
      {STAGES.map((stage, index) => {
        const state =
          run.status === "failed" && index === current
            ? "failed"
            : index < current
              ? "done"
              : index === current
                ? "active"
                : "pending";
        return (
          <li key={stage.key} className="flex items-center gap-3 text-sm">
            <span
              aria-hidden="true"
              className={cn(
                "grid size-5 shrink-0 place-items-center rounded-full border text-[10px] font-bold",
                state === "done" && "border-success bg-success/15 text-success",
                state === "active" && "animate-pulse border-info bg-info/15 text-info",
                state === "failed" && "border-destructive bg-destructive/15 text-destructive",
                state === "pending" && "border-border text-muted-foreground",
              )}
            >
              {state === "done" ? "✓" : state === "failed" ? "!" : index + 1}
            </span>
            <span className={state === "pending" ? "text-muted-foreground" : "text-foreground"}>{stage.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** AI research on the stock page: start, follow and show the latest run. */
export function StockResearch({
  symbol,
  initial,
  aiEnabled,
  signedIn,
  screensPassed,
}: {
  symbol: string;
  initial: StockResearchDetail | null;
  aiEnabled: boolean;
  signedIn: boolean;
  screensPassed: string[];
}) {
  const [run, setRun] = useState<StockResearchDetail | null>(initial);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Read the clock once per mount (render must stay pure).
  const [now] = useState(() => Date.now());
  const path = `/api/stocks/${encodeURIComponent(symbol)}/research`;

  const refresh = useCallback(async () => {
    const response = await fetch(path, { cache: "no-store" });
    if (response.ok) setRun((await response.json()) as StockResearchDetail | null);
  }, [path]);

  useEffect(() => {
    if (!isActive(run)) return;
    const timer = window.setInterval(() => {
      refresh().catch(() => undefined);
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [run, refresh]);

  const start = async () => {
    setStarting(true);
    setError(null);
    try {
      const response = await fetch(path, { method: "POST" });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { detail?: string } | null;
        setError(body?.detail ?? `Could not start research (HTTP ${response.status}).`);
        return;
      }
      await refresh();
    } catch {
      setError("Could not reach the frontend server.");
    } finally {
      setStarting(false);
    }
  };

  const completed = run?.status === "done" ? run : (run?.latest_completed ?? null);
  const active = isActive(run);
  const ageDays = completed?.finished_at
    ? (now - new Date(completed.finished_at).getTime()) / 86_400_000
    : Infinity;
  // Research spends AI quota: offer it when there is none, or it is a week old.
  const canStart = !completed || ageDays >= STALE_DAYS;

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle>AI research</CardTitle>
          <CardDescription>Claude starts from the numbers this app already has (Yahoo, plus Screener.in for your shortlist) and searches the web only for what they can&apos;t answer: the business, management commentary, news and governance. A verifier checks every finding.</CardDescription>
          <CardAction>{
            canStart || active ? (
              <Button
                onClick={start}
                disabled={!aiEnabled || !signedIn || active || starting}
              >
                {active || starting ? <Loader2 className="animate-spin" /> : <Sparkles />}
                {active ? "Research running…" : starting ? "Starting…" : completed ? "Refresh research" : "Run AI research"}
              </Button>
            ) : undefined
          }</CardAction>
        </CardHeader>
        <CardContent className="space-y-4">
          {!aiEnabled ? (
            <p className="text-sm text-muted-foreground">
              AI is off. Set <code className="font-mono text-xs">LLM_ENABLED=true</code> in{" "}
              <code className="font-mono text-xs">backend/.env.local</code> and restart the API.
            </p>
          ) : !signedIn ? (
            <p className="text-sm text-muted-foreground">Sign in to run AI research.</p>
          ) : null}
          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}
          {run && (active || run.status === "failed") ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Badge variant={run.status === "failed" ? "destructive" : "info"}>{run.status}</Badge>
                <span>
                  Run #{run.id} · started {formatDateTime(run.started_at ?? run.created_at)}
                </span>
              </div>
              <Progress run={run} />
              {run.status === "failed" && run.error ? (
                <p className="rounded-md bg-muted px-3 py-2 text-xs text-muted-foreground">{run.error}</p>
              ) : null}
              {active ? (
                <p className="text-xs text-muted-foreground">
                  Usually 2–5 minutes. You can leave this page; the run continues on the server.
                </p>
              ) : null}
            </div>
          ) : null}
          {!run && aiEnabled && signedIn ? (
            <p className="text-sm text-muted-foreground">No research for this stock yet.</p>
          ) : null}
        </CardContent>
      </Card>

      {completed ? (
        <ResearchView
          run={completed}
          deterministic={null}
          ruleBox={
            <div className="rounded-lg border p-4">
              <p className="text-xs font-medium text-muted-foreground">
                Our screens
              </p>
              <p className="mt-2 text-sm font-semibold">
                {screensPassed.length ? `Passes ${screensPassed.join(", ")}` : "Passes none of the presets"}
              </p>
              <p className="mt-2 text-xs leading-5 text-muted-foreground">
                Rule-based presets on today&apos;s numbers. The AI verdict never changes them.
              </p>
            </div>
          }
          factsDescription={`D facts are this app's own numbers${
            completed.personal ? " (including Screener.in, shown only to you)" : ""
          }; W facts come from the web search for gaps and are unverified, and secondary sources are flagged.`}
          disclaimer="AI output can be wrong; check the annual report and filings. Not investment advice."
        />
      ) : null}
    </div>
  );
}
