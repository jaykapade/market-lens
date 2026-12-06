"use client";

import { useEffect } from "react";

import { Button } from "@/components/ui/button";

export default function AppError({
  error,
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="flex flex-col items-center justify-center gap-3 py-20 text-center">
      <p className="text-sm font-medium text-destructive">
        Something went wrong
      </p>
      <h1 className="text-2xl font-semibold tracking-tight">
        This page could not be rendered
      </h1>
      <p className="max-w-md text-sm leading-6 text-muted-foreground">
        An unexpected error occurred. Retry the request; if it keeps failing,
        check that the Market Lens API is running and reachable.
      </p>
      {error.digest ? (
        <p className="font-mono text-xs text-muted-foreground">
          Digest: {error.digest}
        </p>
      ) : null}
      <Button type="button" onClick={() => retry()} className="mt-2">
        Try again
      </Button>
    </div>
  );
}
