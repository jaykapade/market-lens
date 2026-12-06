import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import {
  formatMetric,
  stocksHref,
  type StockField,
  type StockPage,
  type StocksQuery,
} from "@/lib/stocks";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

const COLUMNS = [
  "price",
  "market_cap_cr",
  "pe",
  "pe_vs_sector",
  "roe",
  "roce",
  "debt_to_equity",
  "revenue_cagr_3y",
  "profit_cagr_3y",
  "dividend_yield",
  "return_1y",
];

const SIGNED = new Set(["return_1y", "from_52w_high"]);

function SortHeader({
  field,
  page,
  query,
}: {
  field: StockField;
  page: StockPage;
  query: StocksQuery;
}) {
  const active = page.sort === field.key;
  const firstOrder = field.better === "low" ? "asc" : "desc";
  const order = active ? (page.order === "asc" ? "desc" : "asc") : firstOrder;
  const Icon = active ? (page.order === "asc" ? ArrowUp : ArrowDown) : ChevronsUpDown;
  return (
    <TableHead
      scope="col"
      aria-sort={active ? (page.order === "asc" ? "ascending" : "descending") : "none"}
      className="text-right"
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <Link
            href={stocksHref(query, { sort: field.key, order })}
            scroll={false}
            className={cn(
              "inline-flex items-center gap-1 hover:text-foreground",
              active ? "text-foreground" : "text-muted-foreground",
            )}
          >
            {field.label}
            <Icon aria-hidden="true" className={cn("size-3.5", !active && "opacity-40")} />
          </Link>
        </TooltipTrigger>
        <TooltipContent className="max-w-64">{field.description}</TooltipContent>
      </Tooltip>
    </TableHead>
  );
}

export function StockTable({
  page,
  query,
  fields,
}: {
  page: StockPage;
  query: StocksQuery;
  fields: StockField[];
}) {
  const byKey = new Map(fields.map((f) => [f.key, f]));
  const keys = COLUMNS.includes(page.sort) || !byKey.has(page.sort) ? COLUMNS : [...COLUMNS, page.sort];
  const columns = keys.map((k) => byKey.get(k)).filter((f): f is StockField => Boolean(f));

  return (
    <Table>
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead scope="col" className="sticky left-0 z-10 bg-card pl-4">
            Company
          </TableHead>
          {columns.map((field) => (
            <SortHeader key={field.key} field={field} page={page} query={query} />
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {page.items.map((stock) => (
          <TableRow key={stock.symbol} className="group">
            <TableCell className="sticky left-0 z-10 max-w-64 bg-card pl-4 group-hover:bg-muted">
              <Link
                href={`/stocks/${encodeURIComponent(stock.symbol)}`}
                className="font-medium underline-offset-4 hover:underline"
              >
                {stock.symbol}
              </Link>
              <div className="flex items-center gap-1.5 truncate text-xs text-muted-foreground">
                <span className="truncate" title={stock.name}>
                  {stock.industry ?? stock.name}
                </span>
                {stock.is_financial ? (
                  <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
                    Financial
                  </Badge>
                ) : null}
              </div>
            </TableCell>
            {columns.map((field) => {
              const value = stock.metrics[field.key];
              return (
                <TableCell
                  key={field.key}
                  className={cn(
                    "text-right tabular-nums",
                    value == null && "text-muted-foreground/60",
                    SIGNED.has(field.key) && value != null && (value >= 0 ? "text-success" : "text-destructive"),
                  )}
                >
                  {formatMetric(value, field.unit)}
                </TableCell>
              );
            })}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
