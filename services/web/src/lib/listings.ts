import "server-only";

import { io } from "next/cache";
import { cookies } from "next/headers";
import { fetchListingForViewer } from "@/lib/listing-management-client";
import {
  createListingsClient,
  type ListingsQuery,
} from "@/lib/listings-client";

async function client() {
  // Read runtime configuration in both modes, including when mocks need no IO.
  await io();
  return createListingsClient({
    source: process.env.LISTINGS_SOURCE ?? "api",
    baseUrl: process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api",
  });
}

export async function getListings(query: ListingsQuery = {}) {
  return (await client()).getListings(query);
}

export async function searchListings(
  query: string,
  pagination: ListingsQuery = {},
) {
  return (await client()).searchListings(query, pagination);
}

export async function getListingSuggestions(query: string) {
  return (await client()).getSuggestions(query);
}

export async function getListing(id: string) {
  await io();
  if ((process.env.LISTINGS_SOURCE ?? "api") === "api") {
    const session = (await cookies()).get("mp_session");
    if (session) {
      return fetchListingForViewer(
        process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api",
        id,
        `${session.name}=${session.value}`,
      );
    }
  }
  return (await client()).getListing(id);
}
