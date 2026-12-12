import "server-only";

import { io } from "next/cache";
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

export async function getListing(id: string) {
  return (await client()).getListing(id);
}
