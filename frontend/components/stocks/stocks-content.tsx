import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

import { currentEmail } from "@/auth";

import { ApiUnavailable } from "@/components/dashboard/api-unavailable";
import { Button } from "@/components/ui/button";
import { Card, CardFooter } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Stat } from "@/components/ui/stat";
import { api, ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { PAGE_SIZE, parseStocksQuery, stocksApi, stocksHref } from "@/lib/stocks";
import { personalHeaders } from "@/lib/stocks-server";

import { StockFilters } from "./stock-filters";
import { StockTable } from "./stock-table";
import { TopPicks } from "./top-picks";

export async function StocksContent({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = parseStocksQuery(await searchParams);
  const headers = await personalHeaders();

  let meta;
  let page;
  let picks;
  let health;
  let email;
  try {
    [meta, picks, health, email] = await Promise.all([
      stocksApi.meta(headers),
      stocksApi.picks(headers).catch(() => []),
      api.health().catch(() => null),
      currentEmail(),
    ]);
    page = await stocksApi.list(query, headers).catch((error: unknown) => {
      // A bad filter typed into the URL is a 400: show it, keep the page.
      if (error instanceof ApiError && error.status === 400) return null;
      throw error;
    });
  } catch (error) {
    if (error instanceof ApiError) return <ApiUnavailable error={error} />;
    throw error;
  }

  const { coverage } = meta;
  const preset = meta.presets.find((p) => p.key === query.preset);
  const pages = page ? Math.ceil(page.total / PAGE_SIZE) : 0;

  return (
    <div className="space-y-5">
      {picks.length ? (
        <TopPicks initial={picks} aiEnabled={Boolean(health?.ai.enabled)} signedIn={Boolean(email)} />
      ) : null}

      <StockFilters query={query} meta={meta} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Matches" value={page?.total ?? "—"} hint={preset?.label ?? "Custom screen"} />
        <Stat label="With data" value={coverage.with_data} hint={`of ${coverage.listed} listed`} />
        <Stat label="Sectors" value={meta.sectors.length} hint="Yahoo classification" />
        <Stat
          label="Last refresh"
          value={coverage.last_fetched_at ? formatDateTime(coverage.last_fetched_at).split(",")[0] : "Never"}
          hint={
            meta.personal
              ? `${coverage.screener} with Screener.in data`
              : coverage.failed
                ? `${coverage.failed} symbols failed`
                : "stocks refresh"
          }
        />
      </div>

      <Card className="gap-0 py-0">
        {coverage.with_data === 0 ? (
          <EmptyState
            title="No stock data yet"
            description="From backend/, run `uv run python -m src.main stocks universe` and then `stocks refresh` (the full list takes a couple of hours; `--limit 100` to try it)."
          />
        ) : !page ? (
          <EmptyState
            title="That screen has an invalid condition"
            description="A filter in the URL could not be read. Clear the filters and add them again."
            action={{ href: "/stocks", label: "Clear filters" }}
          />
        ) : page.items.length === 0 ? (
          <EmptyState
            title="Nothing matches this screen"
            description="Loosen a condition or remove one. Stocks with a missing value fail any condition on it."
            action={{ href: "/stocks", label: "Clear filters" }}
          />
        ) : (
          <>
            <StockTable page={page} query={query} fields={meta.fields} />
            <CardFooter className="justify-between py-3 text-xs text-muted-foreground">
              <span>
                {page.offset + 1}–{page.offset + page.items.length} of {page.total}
              </span>
              <div className="flex gap-2">
                <Button asChild={query.page > 1} variant="outline" size="sm" disabled={query.page <= 1}>
                  {query.page > 1 ? (
                    <Link href={stocksHref(query, { page: query.page - 1 })}>
                      <ChevronLeft /> Previous
                    </Link>
                  ) : (
                    <span>
                      <ChevronLeft /> Previous
                    </span>
                  )}
                </Button>
                <Button asChild={query.page < pages} variant="outline" size="sm" disabled={query.page >= pages}>
                  {query.page < pages ? (
                    <Link href={stocksHref(query, { page: query.page + 1 })}>
                      Next <ChevronRight />
                    </Link>
                  ) : (
                    <span>
                      Next <ChevronRight />
                    </span>
                  )}
                </Button>
              </div>
            </CardFooter>
          </>
        )}
      </Card>

      <p className="text-xs leading-5 text-muted-foreground">
        Source: {meta.source} Yahoo&apos;s data for Indian companies has gaps and
        occasional errors — check the annual report or Screener.in before
        acting. Not investment advice.
      </p>
    </div>
  );
}
