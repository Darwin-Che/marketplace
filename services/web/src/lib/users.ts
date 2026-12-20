import "server-only";

import { io } from "next/cache";
import type { ListingsResponse } from "@/lib/api";
import { parseListingsResponse } from "@/lib/listings/response";
import { normalizePagination, type ListingsQuery } from "@/lib/listings/shared";

/** What anyone may see about a user. The backend never includes the email. */
export type PublicProfile = {
  id: string;
  username: string;
  name: string;
  avatar_url: string | null;
  edu_verified: boolean;
  created_at: string;
  rating_average: number | null;
  rating_count: number;
};

async function userUrl(id: string, suffix = "") {
  // Read runtime configuration at request time, like src/lib/listings.ts.
  await io();
  const base = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8080/api";
  return new URL(
    `${base.replace(/\/+$/, "")}/users/${encodeURIComponent(id)}${suffix}`,
  );
}

function request(url: URL) {
  return fetch(url, { cache: "no-store", signal: AbortSignal.timeout(5000) });
}

function isPublicProfile(value: unknown): value is PublicProfile {
  if (typeof value !== "object" || value === null) return false;
  const profile = value as Record<string, unknown>;
  return (
    typeof profile.id === "string" &&
    typeof profile.username === "string" &&
    typeof profile.name === "string" &&
    (profile.avatar_url === null || typeof profile.avatar_url === "string") &&
    typeof profile.edu_verified === "boolean" &&
    typeof profile.created_at === "string" &&
    Number.isFinite(Date.parse(profile.created_at)) &&
    (profile.rating_average === null ||
      typeof profile.rating_average === "number") &&
    Number.isSafeInteger(profile.rating_count)
  );
}

/** Returns undefined when the user does not exist (or is banned). */
export async function getPublicProfile(
  id: string,
): Promise<PublicProfile | undefined> {
  const response = await request(await userUrl(id));
  if (response.status === 404) return undefined;
  if (!response.ok) {
    throw new Error(`Users API returned HTTP ${response.status}.`);
  }
  const profile: unknown = await response.json();
  if (!isPublicProfile(profile) || profile.id !== id) {
    throw new Error("Users API returned an invalid profile.");
  }
  return profile;
}

/** A user's available listings, newest first. Undefined for unknown users. */
export async function getUserListings(
  id: string,
  query: ListingsQuery = {},
): Promise<ListingsResponse | undefined> {
  const { limit, offset } = normalizePagination(query);
  const url = await userUrl(id, "/listings");
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));
  const response = await request(url);
  if (response.status === 404) return undefined;
  if (!response.ok) {
    throw new Error(`Users API returned HTTP ${response.status}.`);
  }
  return parseListingsResponse(await response.json(), { limit, offset });
}
