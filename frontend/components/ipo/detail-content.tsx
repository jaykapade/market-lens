import { ArrowLeft, ExternalLink, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ApiUnavailable } from "@/components/dashboard/api-unavailable";
import { ResearchBadge } from "@/components/dashboard/ipo-table";
import { ResearchPanel } from "@/components/research/research-panel";
import { PageHeader } from "@/components/shell/page-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { statusTone, verdictTone } from "@/lib/tones";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Stat } from "@/components/ui/stat";
import { ApiError, api } from "@/lib/api";
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  formatIssueSize,
  formatMultiple,
  formatNumber,
  formatPercent,
  formatPriceBand,
  formatText,
} from "@/lib/format";
import type { IPODetail, ResearchDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { AnalysisPanel } from "./analysis-panel";
import { GmpChart } from "./gmp-chart";
import { GmpHistory } from "./gmp-history";

function DetailRow({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{children}</dd>
    </div>
  );
}

function SourceLink({ href }: { href: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-info underline-offset-4 hover:underline"
    >
      Open source <ExternalLink className="size-3" />
    </a>
  );
}

function IssueDetails({ ipo }: { ipo: IPODetail }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Issue details</CardTitle>
      </CardHeader>
      <CardContent>
        <dl className="space-y-3 text-sm">
          <DetailRow label="Status">
            <Badge variant={statusTone(ipo.status)}>
              {formatText(ipo.status)}
            </Badge>
          </DetailRow>
          <DetailRow label="Category">
            {formatText(ipo.category)}
          </DetailRow>
          <DetailRow label="Sector">{formatText(ipo.sector)}</DetailRow>
          <DetailRow label="Exchange">
            {formatText(ipo.exchange)}
          </DetailRow>
          <DetailRow label="Price band">
            {formatPriceBand(
              ipo.issue_price_lower,
              ipo.issue_price_upper,
              ipo.issue_price,
            )}
          </DetailRow>
          <DetailRow label="Lot size">
            {formatText(ipo.lot_size)}
          </DetailRow>
          <DetailRow label="P/E">{formatNumber(ipo.pe)}</DetailRow>
          <DetailRow label="Est. listing">
            {formatCurrency(ipo.estimated_listing_price)}
          </DetailRow>
          <DetailRow label="Opens">{formatDate(ipo.open_date)}</DetailRow>
          <DetailRow label="Closes">{formatDate(ipo.close_date)}</DetailRow>
          <DetailRow label="Lists">
            {formatDate(ipo.listing_date)}
          </DetailRow>
          <DetailRow label="RHP">
            {ipo.rhp_url ? (
              <SourceLink href={ipo.rhp_url} />
            ) : (
              <span className="text-muted-foreground">Not stored</span>
            )}
          </DetailRow>
        </dl>
      </CardContent>
    </Card>
  );
}

function Sources({ ipo }: { ipo: IPODetail }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Sources</CardTitle>
        <CardDescription>Where this IPO has been observed</CardDescription>
      </CardHeader>
      <CardContent>
        {ipo.sources.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No source provenance recorded.
          </p>
        ) : (
          <ul className="space-y-4 text-sm">
            {ipo.sources.map((source) => (
              <li key={`${source.source}-${source.source_ipo_id ?? ""}`}>
                <div className="flex items-center justify-between gap-3">
                  <span className="font-medium">{source.source}</span>
                  {source.source_url ? (
                    <SourceLink href={source.source_url} />
                  ) : null}
                </div>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  First seen {formatDateTime(source.first_seen_at)}
                  <br />
                  Last seen {formatDateTime(source.last_seen_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

type Tab = "overview" | "research";

function Tabs({ id, active }: { id: number; active: Tab }) {
  const tabs: { key: Tab; label: string; href: string }[] = [
    { key: "overview", label: "Overview", href: `/ipos/${id}` },
    { key: "research", label: "AI research", href: `/ipos/${id}?tab=research` },
  ];
  return (
    <nav aria-label="IPO sections" className="inline-flex h-9 w-fit items-center rounded-lg bg-muted p-[3px]">
      {tabs.map((tab) => (
        <Link
          key={tab.key}
          href={tab.href}
          scroll={false}
          aria-current={tab.key === active ? "page" : undefined}
          className={cn(
            "inline-flex h-full items-center rounded-md px-3 text-sm font-medium transition-colors",
            tab.key === active
              ? "bg-background text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}

async function ResearchTab({ ipo }: { ipo: IPODetail }) {
  const [research, health] = await Promise.all([
    api.getResearch(ipo.id).catch((): ResearchDetail | null => null),
    api.health().catch(() => null),
  ]);
  const analysis = ipo.latest_analysis;

  return (
    <ResearchPanel
      ipoId={ipo.id}
      initial={research}
      aiEnabled={Boolean(health?.ai.enabled)}
      deterministic={
        analysis ? { score: analysis.score, verdict: analysis.verdict } : null
      }
    />
  );
}

export async function IpoDetailContent({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  const tab: Tab = (await searchParams).tab === "research" ? "research" : "overview";

  let ipo: IPODetail;
  try {
    ipo = await api.getIpo(id);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      notFound();
    }
    if (error instanceof ApiError) {
      return <ApiUnavailable error={error} />;
    }
    throw error;
  }

  const analysis = ipo.latest_analysis;

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-2 text-muted-foreground">
        <Link href="/">
          <ArrowLeft /> Back to dashboard
        </Link>
      </Button>

      <PageHeader
        eyebrow={[ipo.category, ipo.sector].filter(Boolean).join(" · ")}
        title={ipo.name}
        description={
          <>
            {ipo.exchange ? `${ipo.exchange} · ` : ""}
            Closes {formatDate(ipo.close_date)} · latest GMP{" "}
            {formatPercent(ipo.gmp_percent)}
            {ipo.gmp_percent_derived ? " (derived)" : ""}
          </>
        }
        actions={
          <>
            <Badge variant={statusTone(ipo.status)}>
              {formatText(ipo.status)}
            </Badge>
            {analysis ? (
              <Badge variant={verdictTone(analysis.verdict)}>
                Score {analysis.verdict} · {analysis.score.toFixed(1)}
              </Badge>
            ) : null}
            <ResearchBadge ipo={ipo} />
          </>
        }
      />

      <Tabs id={ipo.id} active={tab} />

      {tab === "research" ? (
        <ResearchTab ipo={ipo} />
      ) : (
      <>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="Latest GMP"
          value={
            <span
              className={
                ipo.gmp_percent == null
                  ? undefined
                  : ipo.gmp_percent >= 20
                    ? "text-success"
                    : "text-warning"
              }
            >
              {formatPercent(ipo.gmp_percent)}
            </span>
          }
          hint={`${formatCurrency(ipo.gmp)} · ${ipo.latest_gmp_source ?? "source unknown"}`}
        />
        <Stat
          label="Issue price"
          value={formatPriceBand(
            ipo.issue_price_lower,
            ipo.issue_price_upper,
            ipo.issue_price,
          )}
          hint="Lower – upper band"
        />
        <Stat
          label="Issue size"
          value={formatIssueSize(ipo.ipo_size_cr)}
          hint={ipo.lot_size ?? "Lot size not stored"}
        />
        <Stat
          label="Subscription"
          value={formatMultiple(ipo.subscription)}
          hint={ipo.pe == null ? "P/E not stored" : `P/E ${ipo.pe}`}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>GMP history</CardTitle>
              <CardDescription>{`${ipo.gmp_history.length} observations · latest ${formatDateTime(ipo.latest_gmp_recorded_at)}`}</CardDescription>
            </CardHeader>
            <CardContent>
              <GmpChart history={ipo.gmp_history} />
            </CardContent>
            <div className="border-t pt-2">
              <GmpHistory history={ipo.gmp_history} />
            </div>
          </Card>

          <AnalysisPanel analysis={analysis} />
        </div>

        <div className="space-y-5">
          <IssueDetails ipo={ipo} />
          <Sources ipo={ipo} />
        </div>
      </div>
      </>
      )}

      <Alert>
        <TriangleAlert />
        <AlertTitle>Not investment advice</AlertTitle>
        <AlertDescription>
          GMP is an unofficial grey-market signal and can disappear before
          listing. Verify every fact against the official RHP and NSE/BSE filings
          before applying.
        </AlertDescription>
      </Alert>
    </div>
  );
}
