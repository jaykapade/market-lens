import type { Metadata } from "next";

import { PageHeader } from "@/components/shell/page-header";
import { Card, CardContent } from "@/components/ui/card";

export const metadata: Metadata = {
  title: "Demo",
};

export default function DemoPage() {
  return (
    <div className="space-y-7">
      <PageHeader
        eyebrow="Walkthrough"
        title="Demo"
        description="A tour of the IPO dashboard, the stock screener with top picks, and AI research."
      />

      <Card>
        <CardContent>
          {/* preload="metadata": only the first few KB load until you press play. */}
          <video
            src="/demo.mp4"
            controls
            preload="metadata"
            playsInline
            className="aspect-video w-full rounded-lg border bg-black"
          >
            Your browser cannot play this video. <a href="/demo.mp4">Download it</a> instead.
          </video>
        </CardContent>
      </Card>
    </div>
  );
}
