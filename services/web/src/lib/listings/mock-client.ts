import type { Listing } from "@/lib/api";
import {
  normalizePagination,
  normalizeSearchQuery,
  SUGGESTION_LIMIT,
  type ListingsClient,
  type ListingsQuery,
} from "./shared.ts";

const mockListings: Listing[] = [
  {
    id: "chair",
    publisher: { id: "chair-publisher", name: "Emma Wilson" },
    title: "Reading chair",
    created_at: "2026-12-06T12:00:00Z",
    price: 85,
    cover_image:
      "https://images.unsplash.com/photo-1567538096630-e0c55bd6374c?auto=format&fit=crop&w=640&q=85",
    description: "Upholstered accent chair with wooden legs",
  },
  {
    id: "camera",
    publisher: { id: "camera-publisher", name: "Daniel Kim" },
    title: "Film camera",
    created_at: "2026-12-06T12:00:00Z",
    price: 120,
    cover_image:
      "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=640&q=85",
    description: "Black camera with a lens on a neutral background",
  },
  {
    id: "bicycle",
    publisher: { id: "bicycle-publisher", name: "Alex Morgan" },
    title: "City bicycle",
    created_at: "2026-12-05T12:00:00Z",
    price: 160,
    cover_image:
      "https://images.unsplash.com/photo-1485965120184-e220f721d03e?auto=format&fit=crop&w=640&q=85",
    description: "City bicycle leaning against a wall",
  },
  {
    id: "plant",
    publisher: { id: "plant-publisher", name: "Sophie Chen" },
    title: "Monstera plant",
    created_at: "2026-12-05T12:00:00Z",
    price: 25,
    cover_image:
      "https://images.unsplash.com/photo-1501004318641-b39e6451bec6?auto=format&fit=crop&w=640&q=85",
    description: "Lush green houseplant leaves",
  },
  {
    id: "headphones",
    publisher: { id: "headphones-publisher", name: "James Park" },
    title: "Headphones",
    created_at: "2026-12-04T12:00:00Z",
    price: 45,
    cover_image:
      "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=640&q=85",
    description: "Over-ear headphones against a yellow background",
  },
  {
    id: "books",
    publisher: { id: "books-publisher", name: "Olivia Davis" },
    title: "Weekend reads",
    created_at: "2026-12-04T12:00:00Z",
    price: 0,
    cover_image:
      "https://images.unsplash.com/photo-1495446815901-a7297e633e8d?auto=format&fit=crop&w=640&q=85",
    description: "A collection of books on a shelf",
  },
].map(
  (listing): Listing => ({
    ...listing,
    status: "available",
    images: [listing.cover_image],
    quantity: 1,
    logistics: [{ method: "pickup", max_distance_km: null }],
    region: {
      id: "new-york-10001",
      label: "New York, NY, 10001",
      state_code: "NY",
      city: "New York",
      postal_code: "10001",
    },
    updated_at: listing.created_at,
  }),
);

export function createMockListingsClient(
  listings: readonly Listing[] = mockListings,
): ListingsClient {
  async function filterListings(pagination: ListingsQuery = {}, query = "") {
    const { limit, offset } = normalizePagination(pagination);
    const keyword = normalizeSearchQuery(query).toLowerCase();
    const matches = listings
      .filter(
        (listing) =>
          listing.status === "available" &&
          (!keyword ||
            listing.title.toLowerCase().includes(keyword) ||
            listing.description?.toLowerCase().includes(keyword)),
      )
      .sort(
        (a, b) =>
          Date.parse(b.created_at) - Date.parse(a.created_at) ||
          (a.id < b.id ? 1 : a.id > b.id ? -1 : 0),
      );
    return structuredClone({
      items: matches.slice(offset, offset + limit),
      total: matches.length,
      limit,
      offset,
    });
  }

  return {
    async getSuggestions(query) {
      const keyword = normalizeSearchQuery(query).toLowerCase();
      if (!keyword) return [];
      const matches = listings
        .filter((item) => item.status === "available")
        .map(({ title, created_at, id }) => ({
          title,
          created_at,
          id,
          key: title.toLowerCase(),
        }))
        .filter(
          ({ key }) =>
            key.startsWith(keyword) ||
            Array.from(key.matchAll(/[^\p{L}\p{N}]/gu)).some((match) =>
              key.startsWith(keyword, match.index + match[0].length),
            ),
        )
        .sort(
          (a, b) =>
            Number(b.key.startsWith(keyword)) -
              Number(a.key.startsWith(keyword)) ||
            Date.parse(b.created_at) - Date.parse(a.created_at) ||
            b.id.localeCompare(a.id),
        );
      const unique = new Map<string, string>();
      for (const { key, title } of matches) {
        if (!unique.has(key)) unique.set(key, title);
        if (unique.size === SUGGESTION_LIMIT) break;
      }
      return Array.from(unique.values());
    },
    async getListing(id) {
      const listing = listings.find(
        (item) => item.id === id && item.status === "available",
      );
      return listing ? structuredClone(listing) : undefined;
    },
    getListings: (pagination) => filterListings(pagination),
    searchListings: (query, pagination) => filterListings(pagination, query),
  };
}
