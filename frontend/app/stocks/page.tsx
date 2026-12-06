import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/shell/page-header";
import { StocksContent } from "@/components/stocks/stocks-content";
import { Card } from "@/components/ui/card";
import { TableSkeleton } from "@/components/ui/table-skeleton";

export const metadata: Metadata = {
  title: "Stock screener",
};

export default function StocksPage(props: PageProps<"/stocks">) {
  return (
    <div className="space-y-7">
      <PageHeader
        eyebrow="NSE screener"
        title="Stock screener"
        description={
          <>
            Every NSE-listed stock (EQ and BE series) with ratios computed
            from annual statements. Start from a preset or add your own
            conditions. Banks and NBFCs skip ROCE, debt/equity and interest
            cover — read ROE for them.
          </>
        }
      />
      <Suspense
        fallback={
          <Card>
            <TableSkeleton rows={10} />
          </Card>
        }
      >
        <StocksContent searchParams={props.searchParams} />
      </Suspense>
    </div>
  );
}
