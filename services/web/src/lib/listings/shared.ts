import type { Listing, ListingsResponse } from "@/lib/api";

export const SEARCH_QUERY_LIMIT = 200;

export type ListingsQuery = { limit?: number; offset?: number };
export type ListingsClient = {
  getListings: (query?: ListingsQuery) => Promise<ListingsResponse>;
  searchListings: (
    query: string,
    pagination?: ListingsQuery,
  ) => Promise<ListingsResponse>;
  getSuggestions: (query: string) => Promise<string[]>;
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

export const SUGGESTION_LIMIT = 6;

export async function readSuggestions(response: Response): Promise<string[]> {
  if (!response.ok) throw new Error("Could not load search suggestions.");
  const titles: unknown = await response.json();
  if (
    !Array.isArray(titles) ||
    titles.length > SUGGESTION_LIMIT ||
    !titles.every(
      (title) =>
        typeof title === "string" &&
        title.trim() &&
        Array.from(title).length <= 30,
    ) ||
    new Set(titles).size !== titles.length
  ) {
    throw new Error("Invalid search suggestions.");
  }
  return titles;
}
