import { ChevronDown, PlayCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";

/** A short app walkthrough. Collapsed by default; the video is only fetched once opened. */
export function DemoVideo() {
  return (
    <Collapsible asChild>
      <Card size="sm">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <PlayCircle className="size-4 text-muted-foreground" aria-hidden="true" />
            Demo
          </CardTitle>
          <CardDescription>A walkthrough of the dashboard, stock screener and AI research.</CardDescription>
          <CardAction>
            <CollapsibleTrigger asChild>
              <Button variant="outline" size="sm" className="group">
                Watch the demo
                <ChevronDown className="transition-transform group-data-[state=open]:rotate-180" />
              </Button>
            </CollapsibleTrigger>
          </CardAction>
        </CardHeader>
        <CollapsibleContent asChild>
          <CardContent>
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
        </CollapsibleContent>
      </Card>
    </Collapsible>
  );
}
