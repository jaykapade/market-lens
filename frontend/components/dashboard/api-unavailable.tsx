import { ServerOff } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { API_BASE_URL, ApiError } from "@/lib/api";

export function ApiUnavailable({ error }: { error: ApiError }) {
  return (
    <Alert>
      <ServerOff />
      <AlertTitle>Backend not reachable</AlertTitle>
      <AlertDescription>
        <p>{error.message} Start it from the repository root:</p>
        <pre className="mt-2 w-full overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs text-foreground">
          cd backend{"\n"}
          python -m src.main serve
        </pre>
        <p className="mt-2 text-xs">
          Expected API: <code className="font-mono">{API_BASE_URL}</code>. Change{" "}
          <code className="font-mono">NEXT_PUBLIC_API_BASE_URL</code> in{" "}
          <code className="font-mono">frontend/.env.local</code> to point elsewhere.
        </p>
      </AlertDescription>
    </Alert>
  );
}
