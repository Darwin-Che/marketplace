import type { Listing, ListingsResponse } from "@/lib/api";

export const SEARCH_QUERY_LIMIT = 200;

export type ListingsQuery = { limit?: number; offset?: number };
export type ListingsClient = {
  getListings: (query?: ListingsQuery) => Promise<ListingsResponse>;
  searchListings: (
    query: string,
    pagination?: ListingsQuery,
  ) => Promise<ListingsResponse>;
  getListing: (id: string) => Promise<Listing | undefined>;
};

export function normalizeSearchQuery(query: string) {
  const keyword = query.trim();
  if (Array.from(keyword).length > SEARCH_QUERY_LIMIT) {
    throw new Error(
      `Search query must be at most ${SEARCH_QUERY_LIMIT} characters.`,
    );
  }
  return keyword;
}

export function normalizePagination({ limit = 20, offset = 0 }: ListingsQuery) {
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 100) {
    throw new Error("Listing limit must be an integer from 1 to 100.");
  }
  if (!Number.isSafeInteger(offset) || offset < 0) {
    throw new Error("Listing offset must be a nonnegative integer.");
  }
  return { limit, offset };
}
