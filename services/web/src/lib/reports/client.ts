/** Browser-side call to the report API. Needs the sign-in cookie. */

import type { ReportReason } from "@/lib/listing/format";

export type ReportOutcome =
  | "created"
  | "already-reported"
  | "not-signed-in"
  | "listing-unavailable"
  | "own-listing";

const OUTCOME_BY_STATUS: Record<number, ReportOutcome> = {
  201: "created",
  400: "own-listing",
  401: "not-signed-in",
  404: "listing-unavailable",
  409: "already-reported",
};

export async function reportListing(
  listingId: string,
  reason: ReportReason,
  note: string,
): Promise<ReportOutcome> {
  const response = await fetch("/api/reports", {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      listing_id: listingId,
      reason,
      note: note.trim() || null,
    }),
  });
  const outcome = OUTCOME_BY_STATUS[response.status];
  if (!outcome) {
    throw new Error(`Report API returned HTTP ${response.status}.`);
  }
  return outcome;
}
