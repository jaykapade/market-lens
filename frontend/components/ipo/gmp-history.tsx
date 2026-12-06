import { Badge } from "@/components/ui/badge";
import { formatCurrency, formatDateTime, formatPercent } from "@/lib/format";
import type { GMPPoint } from "@/lib/types";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export function GmpHistory({ history }: { history: GMPPoint[] }) {
  if (history.length === 0) {
    return (
      <p className="px-5 py-8 text-center text-sm text-muted-foreground">
        No GMP observations have been stored for this IPO yet.
      </p>
    );
  }

  return (
    <div className="px-4">
      <Table className="min-w-[560px]">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead scope="col">
              Recorded
            </TableHead>
            <TableHead scope="col">
              Source
            </TableHead>
            <TableHead scope="col">
              GMP
            </TableHead>
            <TableHead scope="col">
              GMP %
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {history.map((point) => (
            <TableRow key={`${point.source}-${point.recorded_at}`}>
              <TableCell className="text-muted-foreground">
                {formatDateTime(point.recorded_at)}
              </TableCell>
              <TableCell>{point.source}</TableCell>
              <TableCell>{formatCurrency(point.gmp)}</TableCell>
              <TableCell>
                <Badge variant="secondary">{formatPercent(point.gmp_percent)}</Badge>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
