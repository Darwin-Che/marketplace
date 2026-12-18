import type { region } from "./api.ts";

export type RegionScope = { city: string; state_code: string };

/** Fetch suggestions in the relevance order supplied by the API. */
export async function searchRegions(
  input: string,
  signal: AbortSignal,
  fetcher: typeof fetch = fetch,
  scope?: RegionScope,
): Promise<region[]> {
  const query = input.trim();
  if (!query) return [];
  const params = new URLSearchParams({ input: query });
  if (scope) {
    params.set("city", scope.city);
    params.set("state_code", scope.state_code);
  }
  const response = await fetcher(`/api/regions?${params}`, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(`Region search failed (HTTP ${response.status}).`);
  }
  const data: unknown = await response.json();
  if (
    !Array.isArray(data) ||
    !data.every(
      (item) =>
        item !== null &&
        typeof item === "object" &&
        typeof item.id === "string" &&
        typeof item.label === "string" &&
        typeof item.city === "string" &&
        typeof item.state_code === "string" &&
        (item.postal_code === null || typeof item.postal_code === "string"),
    )
  ) {
    throw new Error("Region search returned an invalid response.");
  }
  return data;
}

/** Resolve the stored city-only region when a ZIP is selected first. */
export async function findCityRegion(
  option: region,
  signal: AbortSignal,
  fetcher: typeof fetch = fetch,
): Promise<region> {
  const matches = await searchRegions(option.city, signal, fetcher, option);
  const city = matches.find(
    (item) =>
      item.postal_code === null &&
      item.city === option.city &&
      item.state_code === option.state_code,
  );
  if (!city) throw new Error("City region not found.");
  return city;
}
