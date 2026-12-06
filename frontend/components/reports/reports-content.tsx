import { ApiUnavailable } from "@/components/dashboard/api-unavailable";
import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { ApiError, api } from "@/lib/api";
import { formatDateTime, formatFileSize } from "@/lib/format";

export async function ReportsContent() {
  let reports;
  try {
    reports = await api.listReports();
  } catch (error) {
    if (error instanceof ApiError) {
      return <ApiUnavailable error={error} />;
    }
    throw error;
  }

  if (reports.length === 0) {
    return (
      <Card>
        <EmptyState
          title="No reports generated yet"
          description="Reports are written by the backend pipeline. Run `python -m src.main report` from backend/, or call the token-protected POST /api/reports endpoint."
          action={{ href: "/", label: "Back to dashboard" }}
        />
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Generated reports</CardTitle>
        <CardDescription>{`${reports.length} PDF report${reports.length === 1 ? "" : "s"} · newest first`}</CardDescription>
      </CardHeader>
      <CardContent className="px-0">
      <ul className="divide-y border-t">
        {reports.map((report) => (
          <li
            key={report.filename}
            className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="min-w-0">
              <p className="truncate font-mono text-sm font-medium">
                {report.filename}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">
                {formatFileSize(report.size_bytes)} · generated{" "}
                {formatDateTime(report.modified_at)}
              </p>
            </div>
            <Button asChild variant="outline" size="sm" className="shrink-0">
              <a href={api.reportDownloadUrl(report.filename)}>
                <Download /> Download PDF
              </a>
            </Button>
          </li>
        ))}
      </ul>
      </CardContent>
    </Card>
  );
}
