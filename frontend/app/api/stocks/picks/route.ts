/**
 * Server-side proxy for the top picks, so the `/stocks` page can poll while
 * AI research runs. Adds the owner's personal headers like the other stock
 * routes.
 */

import { API_BASE_URL } from "@/lib/api";
import { PICKS_LIMIT } from "@/lib/stocks";
import { personalHeaders } from "@/lib/stocks-server";

export async function GET(): Promise<Response> {
  try {
    const response = await fetch(`${API_BASE_URL}/api/stocks/picks?limit=${PICKS_LIMIT}`, {
      headers: await personalHeaders(),
      cache: "no-store",
    });
    return new Response(await response.text(), {
      status: response.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ detail: `Backend not reachable at ${API_BASE_URL}.` }, { status: 502 });
  }
}
