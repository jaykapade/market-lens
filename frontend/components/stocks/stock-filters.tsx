"use client";

import { Bookmark, Plus, Search, SlidersHorizontal, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { describeFilter, stocksHref, type StocksMeta, type StocksQuery } from "@/lib/stocks";
import { cn } from "@/lib/utils";

import { useMyScreens } from "./my-screens";

const SEARCH_DEBOUNCE_MS = 350;
const ALL_SECTORS = "__all__";
type Op = ">=" | "<=";

function FieldLabel({ children, htmlFor }: { children: React.ReactNode; htmlFor?: string }) {
  return (
    <Label htmlFor={htmlFor} className="text-xs font-medium text-muted-foreground">
      {children}
    </Label>
  );
}

/** Saved screens: any preset + conditions + sector + sort, under the user's own name. */
function MyScreens({ query, navigate }: { query: StocksQuery; navigate: (href: string) => void }) {
  const { screens, save, remove } = useMyScreens();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const current = stocksHref(query, { q: undefined });
  const canSave = current !== "/stocks";
  const active = screens.find((s) => s.href === current);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const trimmed = name.trim().slice(0, 40);
    if (!trimmed) return;
    save(trimmed, current);
    setName("");
    setNaming(false);
  };

  return (
    <div className="flex flex-col gap-2">
      <FieldLabel>My screens</FieldLabel>
      <div className="flex flex-wrap items-center gap-2">
        {screens.map((s) => (
          <div
            key={s.name}
            className={cn(
              "inline-flex items-center rounded-lg border",
              s === active ? "border-primary bg-primary text-primary-foreground" : "bg-background",
            )}
          >
            <button
              type="button"
              onClick={() => navigate(s.href)}
              className="flex h-7 items-center gap-1.5 pl-2.5 pr-1 text-sm font-medium"
            >
              <Bookmark className="size-3.5" aria-hidden="true" />
              {s.name}
            </button>
            <button
              type="button"
              onClick={() => remove(s.name)}
              aria-label={`Delete screen ${s.name}`}
              className="grid size-7 place-items-center rounded-r-lg opacity-60 hover:opacity-100"
            >
              <X className="size-3.5" />
            </button>
          </div>
        ))}
        {naming ? (
          <form onSubmit={submit} className="flex items-center gap-1.5">
            <Input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={40}
              placeholder="Screen name…"
              aria-label="Screen name"
              className="h-7 w-44"
            />
            <Button type="submit" size="sm">
              Save
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setNaming(false)}>
              Cancel
            </Button>
          </form>
        ) : canSave && !active ? (
          <Button type="button" size="sm" variant="outline" className="border-dashed" onClick={() => setNaming(true)}>
            <Plus /> Save current screen
          </Button>
        ) : null}
        {!screens.length && !naming ? (
          <span className="text-xs text-muted-foreground">
            {canSave
              ? "Save this combination of preset, conditions, sector and sort to reuse it."
              : "Pick a preset or add conditions, then save it here. Saved in this browser."}
          </span>
        ) : null}
      </div>
    </div>
  );
}

/** Screener controls; all state lives in the URL so a screen can be bookmarked. */
export function StockFilters({ query, meta }: { query: StocksQuery; meta: StocksMeta }) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [search, setSearch] = useState(query.q ?? "");
  const lastSearch = useRef(query.q ?? "");
  const [field, setField] = useState(meta.fields[0]?.key ?? "pe");
  const [op, setOp] = useState<Op>(">=");
  const [value, setValue] = useState("");

  const navigate = (href: string) =>
    startTransition(() => router.replace(href, { scroll: false }));

  useEffect(() => {
    const next = search.trim();
    if (next === lastSearch.current) return;
    const timer = window.setTimeout(() => {
      lastSearch.current = next;
      navigate(stocksHref(query, { q: next || undefined }));
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- query is URL state
  }, [search]);

  const preset = meta.presets.find((p) => p.key === query.preset);
  const selected = meta.fields.find((f) => f.key === field);
  const hasAny = Boolean(query.preset || query.filters.length || query.q || query.sector);
  const coreFields = meta.fields.filter((f) => f.group === "core");
  const screenerFields = meta.fields.filter((f) => f.group === "screener");

  const addCondition = (event: React.FormEvent) => {
    event.preventDefault();
    const number = Number(value);
    if (value.trim() === "" || !Number.isFinite(number)) return;
    const filter = `${field}${op}${number}`;
    setValue("");
    if (!query.filters.includes(filter)) {
      navigate(stocksHref(query, { filters: [...query.filters, filter] }));
    }
  };

  const customize = () => {
    if (!preset) return;
    navigate(
      stocksHref(query, {
        preset: undefined,
        filters: [...new Set([...preset.filters, ...query.filters])],
        sort: query.sort ?? preset.sort,
        order: query.order ?? preset.order,
      }),
    );
  };

  return (
    <Card
      role="region"
      aria-label="Screen"
      aria-busy={isPending}
      className={cn("transition-opacity", isPending && "opacity-70")}
    >
      <CardContent className="space-y-5">
        <div className="flex flex-col gap-2">
          <FieldLabel>Preset screens</FieldLabel>
          <ToggleGroup
            type="single"
            value={query.preset ?? ""}
            onValueChange={(key) =>
              navigate(stocksHref(query, { preset: key || undefined, sort: undefined, order: undefined }))
            }
            className="grid w-full grid-cols-2 items-stretch gap-2 sm:grid-cols-3 lg:grid-cols-4"
            spacing={2}
          >
            {meta.presets.map((p) => (
              <ToggleGroupItem
                key={p.key}
                value={p.key}
                variant="outline"
                className="flex h-full flex-col items-start justify-start gap-1 whitespace-normal rounded-lg p-3 text-left data-[state=on]:border-primary data-[state=on]:bg-primary/5 data-[state=on]:ring-1 data-[state=on]:ring-primary"
              >
                <span className="text-sm font-semibold">{p.label}</span>
                <span className="line-clamp-2 text-xs font-normal leading-4 text-muted-foreground">
                  {p.description}
                </span>
                <span className="mt-auto pt-1 text-[11px] font-normal text-muted-foreground">
                  {p.filters.length} conditions
                </span>
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
          {preset ? (
            <div className="flex flex-wrap items-center gap-1.5 rounded-lg bg-muted px-3 py-2 text-xs">
              <span className="font-medium">{preset.label}:</span>
              {preset.filters.map((f) => (
                <Badge key={f} variant="outline" className="bg-background">
                  {describeFilter(f, meta.fields)}
                </Badge>
              ))}
              <Button
                type="button"
                size="xs"
                variant="ghost"
                onClick={customize}
                className="ml-auto"
                title="Turn this preset into your own conditions you can remove or change, then save it"
              >
                <SlidersHorizontal /> Customize this preset
              </Button>
            </div>
          ) : null}
        </div>

        <MyScreens query={query} navigate={navigate} />

        <Separator />

        <div className="flex flex-col gap-4 lg:flex-row lg:flex-wrap lg:items-end">
          <div className="flex flex-col gap-2 lg:min-w-56 lg:flex-1">
            <FieldLabel htmlFor="stock-search">Search</FieldLabel>
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="stock-search"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                maxLength={100}
                placeholder="Symbol or company…"
                className="pl-8"
              />
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <FieldLabel htmlFor="stock-sector">Sector</FieldLabel>
            <Select
              value={query.sector ?? ALL_SECTORS}
              onValueChange={(v) => navigate(stocksHref(query, { sector: v === ALL_SECTORS ? undefined : v }))}
            >
              <SelectTrigger id="stock-sector" className="w-full lg:w-56">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_SECTORS}>All sectors</SelectItem>
                {meta.sectors.map((s) => (
                  <SelectItem key={s.name} value={s.name}>
                    {s.name} <span className="text-muted-foreground">({s.count})</span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <form onSubmit={addCondition} className="flex flex-col gap-2">
            <FieldLabel htmlFor="stock-field">Add condition</FieldLabel>
            <div className="flex gap-1.5">
              <Select value={field} onValueChange={setField}>
                <SelectTrigger id="stock-field" className="w-44" title={selected?.description}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {coreFields.map((f) => (
                      <SelectItem key={f.key} value={f.key}>
                        {f.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                  {meta.personal && screenerFields.length ? (
                    <>
                      <SelectSeparator />
                      <SelectGroup>
                        <SelectLabel>Screener.in (shortlist only)</SelectLabel>
                        {screenerFields.map((f) => (
                          <SelectItem key={f.key} value={f.key}>
                            {f.label}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </>
                  ) : null}
                </SelectContent>
              </Select>
              <Select value={op} onValueChange={(v) => setOp(v as Op)}>
                <SelectTrigger aria-label="Comparison" className="w-16">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value=">=">≥</SelectItem>
                  <SelectItem value="<=">≤</SelectItem>
                </SelectContent>
              </Select>
              <Input
                aria-label="Value"
                type="number"
                step="any"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder={selected?.unit === "%" ? "%" : selected?.unit === "₹ Cr" ? "₹ Cr" : "value"}
                className="w-24"
              />
              <Button type="submit">
                <Plus /> Add
              </Button>
            </div>
          </form>
        </div>

        {query.filters.length || hasAny ? (
          <div className="flex flex-wrap items-center gap-2">
            {query.filters.map((filter) => (
              <Badge key={filter} variant="secondary" className="h-6 gap-1 pr-1">
                {describeFilter(filter, meta.fields)}
                <button
                  type="button"
                  onClick={() => navigate(stocksHref(query, { filters: query.filters.filter((f) => f !== filter) }))}
                  aria-label={`Remove condition ${describeFilter(filter, meta.fields)}`}
                  className="grid size-4 place-items-center rounded-full hover:bg-foreground/10"
                >
                  <X className="size-3" />
                </button>
              </Badge>
            ))}
            {hasAny ? (
              <Button
                type="button"
                size="xs"
                variant="ghost"
                onClick={() => {
                  setSearch("");
                  lastSearch.current = "";
                  navigate("/stocks");
                }}
              >
                Clear all
              </Button>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
