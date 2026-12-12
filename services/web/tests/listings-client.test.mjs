import assert from "node:assert/strict";
import test from "node:test";
import { createListingsClient } from "../src/lib/listings-client.ts";
import { createMockListingsClient } from "../src/lib/listings/mock-client.ts";

const { items: demoListings } = await createMockListingsClient().getListings({
  limit: 100,
});

function client(overrides = {}) {
  return createListingsClient({
    source: "mock",
    baseUrl: "http://backend:8000",
    ...overrides,
  });
}

test("mock source returns the API envelope without making HTTP requests", async () => {
  const result = await client({
    fetcher: () => {
      throw new Error("Unexpected fetch");
    },
  }).getListings();
  assert.deepEqual(
    { total: result.total, limit: result.limit, offset: result.offset },
    { total: 6, limit: 20, offset: 0 },
  );
  assert.deepEqual(
    result.items.map(({ id }) => id),
    ["chair", "camera", "plant", "bicycle", "headphones", "books"],
  );
});

test("mock filtering precedes pagination and does not mutate fixtures", async () => {
  const fixtures = [...demoListings].reverse();
  fixtures.unshift({ ...demoListings[0], id: "private", status: "hidden" });
  const original = structuredClone(fixtures);
  const result = await createMockListingsClient(fixtures).getListings({
    limit: 2,
    offset: 2,
  });
  assert.equal(result.total, 6);
  assert.deepEqual(
    result.items.map(({ id }) => id),
    ["plant", "bicycle"],
  );
  result.items[0].publisher.name = "Changed";
  assert.deepEqual(fixtures, original);
});

test("mock source handles empty and out-of-range pages", async () => {
  assert.deepEqual(await createMockListingsClient([]).getListings(), {
    items: [],
    total: 0,
    limit: 20,
    offset: 0,
  });
  assert.deepEqual(await client().getListings({ offset: 100 }), {
    items: [],
    total: 6,
    limit: 20,
    offset: 100,
  });
});

for (const source of ["api", "mock"]) {
  test(`${source} rejects invalid pagination before accessing data`, async () => {
    const service = client({
      source,
      fetcher: () => {
        throw new Error("Unexpected fetch");
      },
    });
    for (const query of [
      { limit: 0 },
      { limit: 101 },
      { limit: 1.5 },
      { offset: -1 },
      { offset: NaN },
      { offset: 0.5 },
    ]) {
      await assert.rejects(service.getListings(query), /must be/);
    }
  });
}

for (const baseUrl of [
  "http://marketplace:8000",
  "http://localhost:8080/api/",
]) {
  test(`API source preserves the base URL path: ${baseUrl}`, async () => {
    const expected = await client().getListings({ limit: 2, offset: 1 });
    const service = client({
      source: "api",
      baseUrl,
      fetcher: async (url, options) => {
        assert.equal(
          String(url),
          `${baseUrl.replace(/\/+$/, "")}/listings?limit=2&offset=1`,
        );
        assert.equal(options.cache, "no-store");
        assert.ok(options.signal instanceof AbortSignal);
        assert.equal(url.searchParams.has("q"), false);
        return Response.json(expected);
      },
    });
    assert.deepEqual(
      await service.getListings({ limit: 2, offset: 1 }),
      expected,
    );
  });
}

test("API errors are surfaced without falling back to mocks", async () => {
  await assert.rejects(
    client({
      source: "api",
      fetcher: async () => new Response(null, { status: 503 }),
    }).getListings(),
    /HTTP 503/,
  );
  await assert.rejects(
    client({
      source: "api",
      fetcher: async () => {
        throw new Error("Connection refused");
      },
    }).getListings(),
    /Connection refused/,
  );
});

test("API source validates the envelope and nested listing fields", async () => {
  const valid = await client().getListings();
  for (const invalid of [
    null,
    {},
    { ...valid, total: -1 },
    { ...valid, offset: 1 },
    { ...valid, limit: 100 },
    { ...valid, items: [{ ...valid.items[0], publisher: null }] },
    { ...valid, items: [{ ...valid.items[0], created_at: "bad date" }] },
    { ...valid, total: 1 },
  ]) {
    await assert.rejects(
      client({
        source: "api",
        fetcher: async () => Response.json(invalid),
      }).getListings(),
      /invalid response/,
    );
  }
  await assert.rejects(
    client({
      source: "api",
      fetcher: async () => new Response("not JSON"),
    }).getListings(),
    SyntaxError,
  );
});

test("unknown source names fail instead of silently selecting a provider", () => {
  assert.throws(() => client({ source: "typo" }), /LISTINGS_SOURCE/);
});

test("mock detail lookup returns an isolated available listing without fetching", async () => {
  const fixtures = structuredClone(demoListings);
  const service = createMockListingsClient([
    ...fixtures,
    { ...fixtures[0], id: "private", status: "hidden" },
  ]);
  const listing = await service.getListing("chair");
  assert.deepEqual(listing, fixtures[0]);
  listing.publisher.name = "Changed";
  assert.equal(fixtures[0].publisher.name, "Emma Wilson");
  assert.equal(await service.getListing("private"), undefined);
  assert.equal(await service.getListing("missing"), undefined);
  assert.equal(
    await createMockListingsClient([]).getListing("missing"),
    undefined,
  );
});

test("API detail lookup reaches later pages and stops at the end", async () => {
  const offsets = [];
  const service = client({
    source: "api",
    fetcher: async (url) => {
      const limit = Number(url.searchParams.get("limit"));
      const offset = Number(url.searchParams.get("offset"));
      offsets.push(offset);
      return Response.json({
        items:
          offset === 0
            ? Array.from({ length: 100 }, (_, id) => ({
                ...demoListings[0],
                id: String(id),
              }))
            : [{ ...demoListings[0], id: "last" }],
        total: 101,
        limit,
        offset,
      });
    },
  });
  assert.equal((await service.getListing("last")).id, "last");
  assert.deepEqual(offsets, [0, 100]);
  offsets.length = 0;
  assert.equal(await service.getListing("missing"), undefined);
  assert.deepEqual(offsets, [0, 100]);
});

test("API detail lookup stops for an empty collection and propagates failures", async () => {
  const empty = client({
    source: "api",
    fetcher: async () =>
      Response.json({ items: [], total: 0, limit: 100, offset: 0 }),
  });
  assert.equal(await empty.getListing("missing"), undefined);
  const failing = client({
    source: "api",
    fetcher: async () => new Response(null, { status: 503 }),
  });
  await assert.rejects(failing.getListing("chair"), /HTTP 503/);
});
