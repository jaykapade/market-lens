"use client";

import { Area, AreaChart, CartesianGrid, Tooltip, XAxis, YAxis } from "recharts";

import { ChartContainer, type ChartConfig } from "@/components/ui/chart";
import { formatChartDate, formatCurrency, formatDate } from "@/lib/format";

interface Point {
  date: string;
  close: number;
}

function ChartTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload?: Point }> }) {
  const point = active ? payload?.[0]?.payload : undefined;
  if (!point) return null;
  return (
    <div className="rounded-lg border bg-card px-3 py-2 text-xs shadow-md">
      <p className="text-muted-foreground">Week of {formatDate(point.date)}</p>
      <p className="mt-0.5 text-sm font-semibold">{formatCurrency(point.close)}</p>
    </div>
  );
}

/** Two years of weekly closes. */
export function PriceChart({ prices }: { prices: Point[] }) {
  if (prices.length < 2) {
    return <p className="py-8 text-center text-sm text-muted-foreground">No price history stored yet.</p>;
  }
  const up = prices[prices.length - 1].close >= prices[0].close;
  const config = {
    close: { label: "Close", color: up ? "var(--success)" : "var(--destructive)" },
  } satisfies ChartConfig;
  const color = "var(--color-close)";
  const closes = prices.map((p) => p.close);
  const pad = (Math.max(...closes) - Math.min(...closes)) * 0.08;

  return (
    <ChartContainer config={config} className="aspect-auto h-64 w-full">
        <AreaChart data={prices} margin={{ top: 4, right: 12, left: 4, bottom: 0 }}>
          <defs>
            <linearGradient id="price-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.25} />
              <stop offset="100%" stopColor={color} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
          <XAxis
            dataKey="date"
            tickFormatter={(d: string) => formatChartDate(d)}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
            minTickGap={40}
            tickMargin={8}
          />
          <YAxis
            domain={[Math.max(0, Math.min(...closes) - pad), Math.max(...closes) + pad]}
            tickFormatter={(v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
            width={64}
          />
          <Tooltip content={<ChartTooltip />} cursor={{ stroke: "var(--muted-foreground)", strokeDasharray: "3 3" }} />
          <Area isAnimationActive={false} type="monotone" dataKey="close" stroke={color} strokeWidth={2} fill="url(#price-fill)" dot={false} />
        </AreaChart>
    </ChartContainer>
  );
}
