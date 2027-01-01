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

export function searchQueryError(query: string) {
  if (query.includes("\0")) {
    return "Your search contains an invalid character. Please try again.";
  }
  if (Array.from(query).length > SEARCH_QUERY_LIMIT) {
    return `Search query must be at most ${SEARCH_QUERY_LIMIT} characters.`;
  }
}

export function normalizeSearchQuery(query: string) {
  const keyword = query.trim();
  const error = searchQueryError(keyword);
  if (error) throw new Error(error);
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

/** Return slice offsets in the original title, matching the API's word starts. */
export function suggestionMatch(title: string, query: string) {
  const prefix = query.trim().toLowerCase();
  if (!prefix) return null;

  let start = 0;
  let atWordStart = true;
  for (const character of title) {
    if (atWordStart && title.slice(start).toLowerCase().startsWith(prefix)) {
      // Lowercasing can expand a character (e.g. İ). Keep whole code points.
      let end = start;
      let remaining = prefix.length;
      for (const original of title.slice(start)) {
        end += original.length;
        remaining -= original.toLowerCase().length;
        if (remaining <= 0) break;
      }
      return { start, end };
    }
    atWordStart = /[^\p{L}\p{N}]/u.test(character);
    start += character.length;
  }
  return null;
}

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
