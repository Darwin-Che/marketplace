import type { Listing, ListingsResponse } from "@/lib/api";
import {
  normalizePagination,
  type ListingsClient,
  type ListingsQuery,
} from "./shared.ts";
import { parseListingsResponse } from "./response.ts";

export function createApiListingsClient(
  baseUrl: string,
  fetcher: typeof fetch = fetch,
): ListingsClient {
  async function getListings(
    query: ListingsQuery = {},
  ): Promise<ListingsResponse> {
    const { limit, offset } = normalizePagination(query);
    const url = new URL(`${baseUrl.replace(/\/+$/, "")}/listings`);
    url.searchParams.set("limit", String(limit));
    url.searchParams.set("offset", String(offset));
    const response = await fetcher(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) {
      throw new Error(`Listings API returned HTTP ${response.status}.`);
    }
    return parseListingsResponse(await response.json(), { limit, offset });
  }

  return {
    getListings,
    getListing: (id) => findListing(getListings, id),
  };
}

// Temporary lookup until the backend exposes GET /listings/{id}.
async function findListing(
  getListings: ListingsClient["getListings"],
  id: string,
): Promise<Listing | undefined> {
  let offset = 0;
  while (true) {
    const page = await getListings({ limit: 100, offset });
    const listing = page.items.find((item) => item.id === id);
    if (listing) return listing;
    offset += page.items.length;
    if (!page.items.length || offset >= page.total) return undefined;
  }
}
