import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { gmpTone, statusTone, verdictTone } from "@/lib/tones";
import type { IpoSortField } from "@/lib/api";
import { dashboardHref, type DashboardQuery } from "@/lib/dashboard-query";
import {
  formatDate,
  formatIssueSize,
  formatMultiple,
  formatPercent,
  formatPriceBand,
  formatText,
} from "@/lib/format";
import type { IPOSummary } from "@/lib/types";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

function boardLabel(category: string | null): string {
  return category?.toUpperCase() === "SME" ? "SME" : "Mainboard";
}

function GmpBadge({ ipo, floor }: { ipo: IPOSummary; floor: number }) {
  const meets = ipo.gmp_percent != null && ipo.gmp_percent >= floor;
  return (
    <div className="flex flex-col items-start gap-1">
      <Badge variant={gmpTone(ipo.gmp_percent)}>
        {formatPercent(ipo.gmp_percent)}
        {ipo.gmp_percent_derived ? "*" : ""}
      </Badge>
      <span className="text-[11px] text-muted-foreground">
        {ipo.gmp != null ? `₹${ipo.gmp}` : "—"}
        {meets ? " · meets screen" : ""}
      </span>
    </div>
  );
}

export function ResearchBadge({ ipo }: { ipo: IPOSummary }) {
  switch (ipo.research_status) {
    case "done":
      return ipo.research_verdict ? (
        <Badge variant={verdictTone(ipo.research_verdict)}>
          AI · {ipo.research_verdict}
        </Badge>
      ) : (
        <Badge variant="info">AI done</Badge>
      );
    case "queued":
    case "running":
      return <Badge variant="info">AI running…</Badge>;
    case "failed":
      return ipo.research_verdict ? (
        <Badge variant={verdictTone(ipo.research_verdict)}>
          AI · {ipo.research_verdict}
        </Badge>
      ) : (
        <Badge variant="destructive">AI failed</Badge>
      );
    default:
      return <span className="text-xs text-muted-foreground">Not run</span>;
  }
}

function SortableHeader({
  field,
  label,
  query,
}: {
  field: IpoSortField;
  label: string;
  query: DashboardQuery;
}) {
  const isActive = query.sort === field;
  const firstOrder = field === "name" || field === "close_date" ? "asc" : "desc";
  const nextOrder = isActive
    ? query.order === "asc"
      ? "desc"
      : "asc"
    : firstOrder;
  const Icon = isActive ? (query.order === "asc" ? ArrowUp : ArrowDown) : ChevronsUpDown;

  return (
    <TableHead
      scope="col"
      aria-sort={
        isActive
          ? query.order === "asc"
            ? "ascending"
            : "descending"
          : "none"
      }
      className={field === "name" ? "pl-4" : undefined}
    >
      <Link
        href={dashboardHref(query, { sort: field, order: nextOrder })}
        scroll={false}
        className={cn(
          "inline-flex items-center gap-1 hover:text-foreground",
          isActive ? "text-foreground" : "text-muted-foreground",
        )}
      >
        {label}
        <Icon aria-hidden="true" className={cn("size-3.5", !isActive && "opacity-40")} />
      </Link>
    </TableHead>
  );
}

function MobileCard({ ipo, floor }: { ipo: IPOSummary; floor: number }) {
  return (
    <li>
      <Link
        href={`/ipos/${ipo.id}`}
        className="block space-y-3 px-4 py-4 transition-colors hover:bg-muted/50"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="truncate font-medium">{ipo.name}</p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {[boardLabel(ipo.category), ipo.sector, ipo.exchange]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          <GmpBadge ipo={ipo} floor={floor} />
        </div>
        <dl className="grid grid-cols-3 gap-2 text-xs">
          <div>
            <dt className="text-muted-foreground">Price</dt>
            <dd className="font-medium">
              {formatPriceBand(
                ipo.issue_price_lower,
                ipo.issue_price_upper,
                ipo.issue_price,
              )}
            </dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Subscribed</dt>
            <dd className="font-medium">{formatMultiple(ipo.subscription)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Closes</dt>
            <dd className="font-medium">{formatDate(ipo.close_date)}</dd>
          </div>
        </dl>
        <div className="flex flex-wrap items-center gap-2">
          {ipo.status ? (
            <Badge variant={statusTone(ipo.status)}>
              <span className="capitalize">{ipo.status}</span>
            </Badge>
          ) : null}
          <ResearchBadge ipo={ipo} />
        </div>
      </Link>
    </li>
  );
}

export function IpoTable({
  items,
  query,
  floor,
}: {
  items: IPOSummary[];
  query: DashboardQuery;
  floor: number;
}) {
  return (
    <>
      <ul className="divide-y md:hidden">
        {items.map((ipo) => (
          <MobileCard key={ipo.id} ipo={ipo} floor={floor} />
        ))}
      </ul>

      <div className="hidden md:block">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <SortableHeader field="name" label="Company" query={query} />
              <SortableHeader field="gmp_percent" label="Latest GMP" query={query} />
              <SortableHeader field="issue_price" label="Price band" query={query} />
              <SortableHeader field="subscription" label="Subscribed" query={query} />
              <SortableHeader field="close_date" label="Closes" query={query} />
              <TableHead scope="col" className="pr-4">
                AI research
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((ipo) => (
              <TableRow key={ipo.id} className="align-top">
                <TableCell className="pl-4">
                  <Link
                    href={`/ipos/${ipo.id}`}
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {ipo.name}
                  </Link>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                    <Badge variant={ipo.category?.toUpperCase() === "SME" ? "info" : "outline"}>
                      {boardLabel(ipo.category)}
                    </Badge>
                    {ipo.status ? (
                      <Badge variant={statusTone(ipo.status)}>
                        <span className="capitalize">{ipo.status}</span>
                      </Badge>
                    ) : null}
                    <span>
                      {[ipo.sector, ipo.exchange].filter(Boolean).join(" · ") ||
                        formatText(null)}
                    </span>
                  </div>
                </TableCell>
                <TableCell>
                  <GmpBadge ipo={ipo} floor={floor} />
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {formatPriceBand(
                    ipo.issue_price_lower,
                    ipo.issue_price_upper,
                    ipo.issue_price,
                  )}
                  <p className="text-[11px] text-muted-foreground">
                    {ipo.ipo_size_cr ? formatIssueSize(ipo.ipo_size_cr) : "Size —"}
                  </p>
                </TableCell>
                <TableCell>{formatMultiple(ipo.subscription)}</TableCell>
                <TableCell className="whitespace-nowrap">
                  {formatDate(ipo.close_date)}
                </TableCell>
                <TableCell>
                  <ResearchBadge ipo={ipo} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}
