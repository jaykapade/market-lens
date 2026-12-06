/**
 * Owner-only access to Screener.in data on the stock pages.
 *
 * Screener.in allows personal viewing only, so the backend merges its data
 * in only when a request carries `X-Personal-Data: 1` plus the API token.
 * This server adds them only when the signed-in Google account is
 * `OWNER_EMAIL`; everyone else sees Yahoo data only.
 */

import "server-only";

import { currentEmail } from "@/auth";

export async function personalHeaders(): Promise<HeadersInit | undefined> {
  const owner = process.env.OWNER_EMAIL?.trim().toLowerCase();
  const token = process.env.API_TOKEN;
  if (!owner || !token) return undefined;
  const email = (await currentEmail())?.toLowerCase();
  if (email !== owner) return undefined;
  return { "X-API-Token": token, "X-Personal-Data": "1" };
}
