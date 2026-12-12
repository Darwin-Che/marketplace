export { cn } from "cn";

/** Accepts millisecond timestamps or ISO date strings; b defaults to now when null or omitted. */
export function formatTimeAgo(
  a: number | string,
  b?: number | string | null,
): string {
  const start = typeof a === "string" ? Date.parse(a) : a;
  const end = typeof b === "string" ? Date.parse(b) : (b ?? Date.now());

  if (!Number.isFinite(start) || !Number.isFinite(end)) {
    throw new RangeError(
      "Timestamps must be finite numbers or valid date strings",
    );
  }

  const seconds = Math.abs(end - start) / 1000;
  // Months and years use fixed approximations of 30 and 365 days.
  const units = [
    [365 * 24 * 60 * 60, "y"],
    [30 * 24 * 60 * 60, "mo"],
    [7 * 24 * 60 * 60, "w"],
    [24 * 60 * 60, "d"],
    [60 * 60, "h"],
    [60, "m"],
  ] as const;

  for (const [duration, suffix] of units) {
    if (seconds >= duration) {
      return `${Math.floor(seconds / duration)}${suffix}`;
    }
  }

  return `${Math.floor(seconds)}s`;
}
