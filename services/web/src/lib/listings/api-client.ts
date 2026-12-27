import type { Listing, ListingsResponse } from "@/lib/api";
import {
  normalizePagination,
  normalizeSearchQuery,
  readSuggestions,
  type ListingsClient,
  type ListingsQuery,
} from "./shared.ts";
import { parseListingResponse, parseListingsResponse } from "./response.ts";

export function createApiListingsClient(
  baseUrl: string,
  fetcher: typeof fetch = fetch,
): ListingsClient {
  const listingsUrl = `${baseUrl.replace(/\/+$/, "")}/listings`;

  function request(url: URL) {
    return fetcher(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
  }

  async function fetchListings(
    pagination: ListingsQuery = {},
    query = "",
  ): Promise<ListingsResponse> {
    const { limit, offset } = normalizePagination(pagination);
    const keyword = normalizeSearchQuery(query);
    const url = new URL(keyword ? `${listingsUrl}/search` : listingsUrl);
    if (keyword) url.searchParams.set("query", keyword);
    url.searchParams.set("limit", String(limit));
    url.searchParams.set("offset", String(offset));
    const response = await request(url);
    if (!response.ok) {
      throw new Error(`Listings API returned HTTP ${response.status}.`);
    }
    return parseListingsResponse(await response.json(), { limit, offset });
  }

  async function getListing(id: string): Promise<Listing | undefined> {
    const url = new URL(`${listingsUrl}/${encodeURIComponent(id)}`);
    const response = await request(url);
    if (response.status === 404) return undefined;
    if (!response.ok) {
      throw new Error(`Listings API returned HTTP ${response.status}.`);
    }
    return parseListingResponse(await response.json(), id);
  }

  return {
    getListings: (pagination) => fetchListings(pagination),
    searchListings: (query, pagination) => fetchListings(pagination, query),
    async getSuggestions(query) {
      const keyword = normalizeSearchQuery(query);
      if (!keyword) return [];
      const url = new URL(listingsUrl + "/suggestions");
      url.searchParams.set("query", keyword);
      return readSuggestions(await request(url));
    },
    getListing,
  };
}
