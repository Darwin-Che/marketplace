import { createApiListingsClient } from "./listings/api-client.ts";
import { createMockListingsClient } from "./listings/mock-client.ts";
import type { ListingsClient } from "./listings/shared.ts";

export type { ListingsClient, ListingsQuery } from "./listings/shared.ts";

type ListingsClientOptions = {
  source: string;
  baseUrl: string;
  fetcher?: typeof fetch;
};

export function createListingsClient({
  source,
  baseUrl,
  fetcher,
}: ListingsClientOptions): ListingsClient {
  switch (source) {
    case "api":
      return createApiListingsClient(baseUrl, fetcher);
    case "mock":
      return createMockListingsClient();
    default:
      throw new Error('LISTINGS_SOURCE must be "api" or "mock".');
  }
}
