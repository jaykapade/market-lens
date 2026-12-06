"use client";

import { X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { CategoryFilter } from "@/lib/api";
import {
  CATEGORY_LABEL,
  dashboardHref,
  GMP_PRESETS,
  hasActiveFilters,
  type DashboardQuery,
} from "@/lib/dashboard-query";
import type { IPOFacets } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEARCH_DEBOUNCE_MS = 350;

function Segment({
  active,
  href,
  onNavigate,
  children,
}: {
  active: boolean;
  href: string;
  onNavigate: (href: string) => void;
  children: React.ReactNode;
}) {
  return (
    <Button
      asChild
      size="sm"
      variant="ghost"
      className={cn(
        "h-7 hover:bg-background/60",
        active ? "bg-background text-foreground shadow-sm hover:bg-background" : "text-muted-foreground",
      )}
    >
      <Link
        href={href}
        scroll={false}
        aria-pressed={active}
        onClick={(event) => {
          event.preventDefault();
          onNavigate(href);
        }}
      >
        {children}
      </Link>
    </Button>
  );
}

function Count({ value }: { value: number | undefined }) {
  if (value == null) return null;
  return (
    <span className="text-[11px] tabular-nums text-muted-foreground">{value}</span>
  );
}

function FilterGroup({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <div className="flex flex-wrap items-center gap-0.5 rounded-lg bg-muted p-[3px]">
        {children}
      </div>
    </div>
  );
}

/**
 * Dashboard filter bar.
 *
 * Every control is a link or a GET form field, so the bar works without
 * JavaScript; with JS, changes apply instantly via `router.replace`. Options
 * come from `/api/ipos/facets`, so values that cannot match anything are
 * never offered.
 */
export function IpoFilters({
  query,
  facets,
}: {
  query: DashboardQuery;
  facets: IPOFacets | null;
}) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [search, setSearch] = useState(query.q ?? "");
  const lastSubmitted = useRef(query.q ?? "");

  const navigate = (href: string) => {
    startTransition(() => router.replace(href, { scroll: false }));
  };

  // Debounced live search.
  useEffect(() => {
    const value = search.trim();
    if (value === lastSubmitted.current) return;
    const timer = window.setTimeout(() => {
      lastSubmitted.current = value;
      navigate(dashboardHref(query, { q: value || undefined }));
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- query is URL state
  }, [search]);

  const categoryCount = (value: CategoryFilter) =>
    facets?.categories.find((item) => item.value === value)?.count;
  const floor = facets?.screen_floor ?? 20;
  const presets = Array.from(new Set([...GMP_PRESETS, floor])).sort(
    (a, b) => a - b,
  );
  const statuses = (facets?.statuses ?? []).filter((item) => item.value);
  const unknownStatus = facets?.statuses.find((item) => !item.value)?.count;
  const showStatus = statuses.length > 1 || Boolean(query.status);

  const chips: { label: string; href: string }[] = [];
  if (query.q) chips.push({ label: `“${query.q}”`, href: dashboardHref(query, { q: undefined }) });
  if (query.category) {
    chips.push({
      label: CATEGORY_LABEL[query.category],
      href: dashboardHref(query, { category: undefined }),
    });
  }
  if (query.minGmp != null) {
    chips.push({
      label: `GMP ≥ ${query.minGmp}%`,
      href: dashboardHref(query, { minGmp: null }),
    });
  }
  if (query.status) {
    chips.push({
      label: `Status: ${query.status}`,
      href: dashboardHref(query, { status: undefined }),
    });
  }
  if (query.researched) {
    chips.push({
      label: "Has AI research",
      href: dashboardHref(query, { researched: false }),
    });
  }

  return (
    <Card
      role="region"
      aria-label="Filters"
      aria-busy={isPending}
      className={cn("transition-opacity", isPending && "opacity-70")}
    >
      <CardContent className="space-y-4">
      <div className="flex flex-col gap-4 lg:flex-row lg:flex-wrap lg:items-end">
        <form
          method="get"
          action="/"
          role="search"
          className="flex flex-col gap-1.5 lg:min-w-64 lg:flex-1"
          onSubmit={(event) => {
            event.preventDefault();
            lastSubmitted.current = search.trim();
            navigate(dashboardHref(query, { q: search.trim() || undefined }));
          }}
        >
          <Label htmlFor="ipo-search" className="text-xs text-muted-foreground">
            Search
          </Label>
          <Input
            id="ipo-search"
            type="search"
            name="q"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            maxLength={100}
            placeholder="Company name…"
          />
          {/* Preserve the other filters when the form submits without JS. */}
          {query.minGmp != null ? (
            <input type="hidden" name="min_gmp" value={query.minGmp} />
          ) : null}
          {query.category ? (
            <input type="hidden" name="category" value={query.category} />
          ) : null}
          {query.status ? (
            <input type="hidden" name="status" value={query.status} />
          ) : null}
          {query.researched ? (
            <input type="hidden" name="researched" value="1" />
          ) : null}
        </form>

        <FilterGroup label="Board">
          <Segment
            active={!query.category}
            href={dashboardHref(query, { category: undefined })}
            onNavigate={navigate}
          >
            All <Count value={facets?.total} />
          </Segment>
          {(["mainboard", "sme"] as const).map((value) => (
            <Segment
              key={value}
              active={query.category === value}
              href={dashboardHref(query, { category: value })}
              onNavigate={navigate}
            >
              {CATEGORY_LABEL[value]} <Count value={categoryCount(value) ?? 0} />
            </Segment>
          ))}
        </FilterGroup>

        <FilterGroup label="Latest GMP">
          <Segment
            active={query.minGmp == null}
            href={dashboardHref(query, { minGmp: null })}
            onNavigate={navigate}
          >
            Any
          </Segment>
          {presets.map((value) => (
            <Segment
              key={value}
              active={query.minGmp === value}
              href={dashboardHref(query, { minGmp: value })}
              onNavigate={navigate}
            >
              ≥ {value}%
              {value === floor ? (
                <Badge variant="outline" className="h-4 px-1 text-[10px]">screen</Badge>
              ) : null}
            </Segment>
          ))}
        </FilterGroup>

        {showStatus ? (
          <FilterGroup label="Status">
            <Segment
              active={!query.status}
              href={dashboardHref(query, { status: undefined })}
              onNavigate={navigate}
            >
              All
            </Segment>
            {statuses.map((item) => (
              <Segment
                key={item.value}
                active={query.status === item.value}
                href={dashboardHref(query, { status: item.value ?? undefined })}
                onNavigate={navigate}
              >
                <span className="capitalize">{item.value}</span>
                <Count value={item.count} />
              </Segment>
            ))}
          </FilterGroup>
        ) : null}

        <FilterGroup label="AI research">
          <Segment
            active={!query.researched}
            href={dashboardHref(query, { researched: false })}
            onNavigate={navigate}
          >
            All
          </Segment>
          <Segment
            active={query.researched}
            href={dashboardHref(query, { researched: true })}
            onNavigate={navigate}
          >
            Researched <Count value={facets?.researched} />
          </Segment>
        </FilterGroup>
      </div>

      {chips.length > 0 || unknownStatus ? (
        <div className="flex flex-wrap items-center gap-2 border-t pt-3 text-xs">
          {chips.map((chip) => (
            <Badge key={chip.label} asChild variant="secondary" className="h-6 gap-1 pr-1.5">
            <Link
              href={chip.href}
              scroll={false}
              onClick={(event) => {
                event.preventDefault();
                if (chip.label.startsWith("“")) {
                  setSearch("");
                  lastSubmitted.current = "";
                }
                navigate(chip.href);
              }}
              aria-label={`Remove filter ${chip.label}`}
            >
              {chip.label}
              <X aria-hidden="true" />
            </Link>
            </Badge>
          ))}
          {hasActiveFilters(query) ? (
            <Link
              href="/"
              scroll={false}
              onClick={(event) => {
                event.preventDefault();
                setSearch("");
                lastSubmitted.current = "";
                navigate("/");
              }}
              className="font-medium text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
            >
              Clear all
            </Link>
          ) : null}
          {unknownStatus ? (
            <span className="ml-auto text-muted-foreground">
              {unknownStatus} IPO{unknownStatus === 1 ? "" : "s"} without a
              reported status
            </span>
          ) : null}
        </div>
      ) : null}
      </CardContent>
    </Card>
  );
}
