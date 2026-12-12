import type { region } from "@/lib/api";

export type RegionOption = region & { state_name: string };

// Sample suggestions until the region endpoint is connected.
export const mockRegions: RegionOption[] = [
  {
    id: "nyc",
    state_name: "New York",
    state_code: "NY",
    city: "New York",
    postal_code: null,
    label: "New York, New York",
  },
  {
    id: "nyc-10001",
    state_name: "New York",
    state_code: "NY",
    city: "New York",
    postal_code: 10001,
    label: "New York, New York, 10001",
  },
  {
    id: "nyc-10002",
    state_name: "New York",
    state_code: "NY",
    city: "New York",
    postal_code: 10002,
    label: "New York, New York, 10002",
  },
  {
    id: "albany",
    state_name: "New York",
    state_code: "NY",
    city: "Albany",
    postal_code: 12207,
    label: "New York, Albany, 12207",
  },
  {
    id: "sf",
    state_name: "California",
    state_code: "CA",
    city: "San Francisco",
    postal_code: 94103,
    label: "California, San Francisco, 94103",
  },
  {
    id: "la",
    state_name: "California",
    state_code: "CA",
    city: "Los Angeles",
    postal_code: 90012,
    label: "California, Los Angeles, 90012",
  },
  {
    id: "san-diego",
    state_name: "California",
    state_code: "CA",
    city: "San Diego",
    postal_code: 92101,
    label: "California, San Diego, 92101",
  },
  {
    id: "boston",
    state_name: "Massachusetts",
    state_code: "MA",
    city: "Boston",
    postal_code: 2108,
    label: "Massachusetts, Boston, 02108",
  },
  {
    id: "cambridge",
    state_name: "Massachusetts",
    state_code: "MA",
    city: "Cambridge",
    postal_code: 2139,
    label: "Massachusetts, Cambridge, 02139",
  },
  {
    id: "seattle",
    state_name: "Washington",
    state_code: "WA",
    city: "Seattle",
    postal_code: 98101,
    label: "Washington, Seattle, 98101",
  },
  {
    id: "chicago",
    state_name: "Illinois",
    state_code: "IL",
    city: "Chicago",
    postal_code: 60601,
    label: "Illinois, Chicago, 60601",
  },
  {
    id: "austin",
    state_name: "Texas",
    state_code: "TX",
    city: "Austin",
    postal_code: 78701,
    label: "Texas, Austin, 78701",
  },
];

const normalize = (value: string) => value.normalize("NFC").toLowerCase();

export function rankRegions(
  regions: RegionOption[],
  query: string,
): RegionOption[] {
  const needle = normalize(query.trim());
  return regions
    .map((region) => {
      const fields = [
        region.postal_code === null
          ? ""
          : String(region.postal_code).padStart(5, "0"),
        region.city,
        region.state_name,
        region.state_code,
      ];
      const positions = fields.map((field) => normalize(field).indexOf(needle));
      const statePositions = positions
        .slice(2)
        .filter((position) => position >= 0);
      const scores = [
        positions[0],
        positions[1],
        statePositions.length ? Math.min(...statePositions) : -1,
      ];
      const priority = needle
        ? scores.findIndex((position) => position >= 0)
        : 0;
      return { region, priority, position: needle ? scores[priority] : 0 };
    })
    .filter(({ priority }) => priority >= 0)
    .sort(
      (a, b) =>
        a.priority - b.priority ||
        a.position - b.position ||
        a.region.label.localeCompare(b.region.label, "en") ||
        a.region.id.localeCompare(b.region.id, "en"),
    )
    .map(({ region }) => region);
}
