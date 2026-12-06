/**
 * Server-side proxy for stock AI research.
 *
 * Starting a run needs a signed-in user and the backend token, which never
 * reaches the browser. For `OWNER_EMAIL` the personal headers are added too,
 * so the run (and reading it) includes Screener.in data; everyone else gets
 * runs built from Yahoo data and the web only.
 */

import { auth } from "@/auth";
import { API_BASE_URL } from "@/lib/api";
import { personalHeaders } from "@/lib/stocks-server";

function backendUrl(symbol: string): string | null {
  return /^[A-Za-z0-9&\-_.]{1,20}$/.test(symbol)
    ? `${API_BASE_URL}/api/stocks/${encodeURIComponent(symbol.toUpperCase())}/research`
    : null;
}

async function relay(response: Response): Promise<Response> {
  const body = await response.text();
  return new Response(body || "null", {
    status: response.status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

function unreachable(): Response {
  return Response.json({ detail: `Backend not reachable at ${API_BASE_URL}.` }, { status: 502 });
}

export async function GET(
  _request: Request,
  ctx: RouteContext<"/api/stocks/[symbol]/research">,
): Promise<Response> {
  const url = backendUrl((await ctx.params).symbol);
  if (!url) return Response.json({ detail: "Invalid symbol." }, { status: 400 });
  try {
    return await relay(await fetch(url, { headers: await personalHeaders(), cache: "no-store" }));
  } catch {
    return unreachable();
  }
}

export async function POST(
  request: Request,
  ctx: RouteContext<"/api/stocks/[symbol]/research">,
): Promise<Response> {
  // Block cross-site form posts (CSRF): browsers mark them non-same-origin.
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin") {
    return Response.json({ detail: "Cross-site request refused." }, { status: 403 });
  }
  // Research spends AI quota: signed-in users only.
  if (!(await auth())?.user) {
    return Response.json({ detail: "Sign in to run AI research." }, { status: 401 });
  }
  const url = backendUrl((await ctx.params).symbol);
  if (!url) return Response.json({ detail: "Invalid symbol." }, { status: 400 });

  const token = process.env.API_TOKEN;
  const headers = (await personalHeaders()) ?? (token ? { "X-API-Token": token } : undefined);
  try {
    return await relay(await fetch(url, { method: "POST", headers, cache: "no-store" }));
  } catch {
    return unreachable();
  }
}
