import type { ListingsResponse } from "@/lib/api";
import { normalizePagination, type ListingsQuery } from "./listings/shared.ts";
import { parseListingsResponse } from "./listings/response.ts";

export class MyListingsRequestError extends Error {
  status: number;

  constructor(status: number) {
    super(`Your listings could not be loaded (HTTP ${status}).`);
    this.name = "MyListingsRequestError";
    this.status = status;
  }
}

/** Forward the session only to our internal backend; never cache personal results. */
export async function fetchMyListings(
  baseUrl: string,
  sessionCookie: string,
  query: ListingsQuery = {},
  fetcher: typeof fetch = fetch,
): Promise<ListingsResponse> {
  const { limit, offset } = normalizePagination(query);
  const url = new URL(`${baseUrl.replace(/\/+$/, "")}/listings/mine`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));
  const response = await fetcher(url, {
    headers: { Cookie: sessionCookie },
    cache: "no-store",
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new MyListingsRequestError(response.status);
  return parseListingsResponse(await response.json(), { limit, offset });
}
