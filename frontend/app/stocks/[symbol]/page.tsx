import type { Metadata } from "next";
import { Suspense } from "react";

import { StockDetailContent } from "@/components/stocks/stock-detail";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = {
  title: "Stock",
};

function DetailSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-4 w-32" />
      <Skeleton className="h-9 w-2/3 max-w-md" />
      <Skeleton className="h-40 w-full rounded-xl" />
      <Skeleton className="h-64 w-full rounded-xl" />
    </div>
  );
}

export default function StockPage(props: PageProps<"/stocks/[symbol]">) {
  return (
    <Suspense fallback={<DetailSkeleton />}>
      <StockDetailContent params={props.params} />
    </Suspense>
  );
}
