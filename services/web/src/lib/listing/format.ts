import type { Listing, Logistics } from "@/lib/api";

const KM_PER_MILE = 1.609344;

/** "Pickup", "Dropoff within 5 mi", "Delivery within 12 mi". */
export function logisticsLabel({ method, max_distance_km }: Logistics): string {
  const name = { pickup: "Pickup", dropoff: "Dropoff", delivery: "Delivery" }[
    method
  ];
  if (max_distance_km === null) return name;
  const miles = Math.max(1, Math.round(max_distance_km / KM_PER_MILE));
  return `${name} within ${miles} mi`;
}

/** Shows only the rough area ("Brooklyn, NY"), never a street address. */
export function regionLabel({ city, state_code }: Listing["region"]): string {
  return `${city}, ${state_code}`;
}

/** Nothing for a single item; "3 available" when there are several. */
export function quantityLabel(quantity: number): string | null {
  return quantity > 1 ? `${quantity} available` : null;
}

export const REPORT_REASONS = [
  { value: "fake_item", label: "Fake or counterfeit item" },
  { value: "scam", label: "Scam or fraud" },
  { value: "prohibited_item", label: "Prohibited item" },
  { value: "misleading_info", label: "Wrong or misleading information" },
  { value: "other", label: "Something else" },
] as const;

export type ReportReason = (typeof REPORT_REASONS)[number]["value"];

export const REPORT_NOTE_MAX_LENGTH = 500;
