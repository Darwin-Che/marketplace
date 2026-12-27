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
      await assert.rejects(service.searchListings("bike", query), /must be/);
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
    {
      ...valid,
      items: [
        {
          ...valid.items[0],
          region: { ...valid.items[0].region, postal_code: 2108 },
        },
      ],
    },
    {
      ...valid,
      items: [
        {
          ...valid.items[0],
          region: { ...valid.items[0].region, postal_code: "2108" },
        },
      ],
    },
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

test("API source preserves leading-zero postal codes and city-only regions", async () => {
  for (const postal_code of ["02108", null]) {
    const valid = await client().getListings({ limit: 1 });
    valid.items[0].region.postal_code = postal_code;
    const result = await client({
      source: "api",
      fetcher: async () => Response.json(valid),
    }).getListings({ limit: 1 });
    assert.equal(result.items[0].region.postal_code, postal_code);
  }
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

for (const baseUrl of [
  "http://marketplace:8000",
  "http://localhost:8080/api/",
]) {
  test(`API detail makes one direct request: ${baseUrl}`, async () => {
    const expected = demoListings[0];
    let calls = 0;
    const service = client({
      source: "api",
      baseUrl,
      fetcher: async (url, options) => {
        calls++;
        assert.equal(
          String(url),
          `${baseUrl.replace(/\/+$/, "")}/listings/chair`,
        );
        assert.equal(url.search, "");
        assert.equal(options.cache, "no-store");
        assert.ok(options.signal instanceof AbortSignal);
        return Response.json(expected);
      },
    });
    assert.deepEqual(await service.getListing("chair"), expected);
    assert.equal(calls, 1);
  });
}

test("API detail encodes the ID as a path segment", async () => {
  const id = "chair ?&#%";
  const expected = { ...demoListings[0], id };
  const service = client({
    source: "api",
    fetcher: async (url) => {
      assert.equal(url.pathname, `/listings/${encodeURIComponent(id)}`);
      assert.equal(url.search, "");
      assert.equal(url.hash, "");
      return Response.json(expected);
    },
  });
  assert.deepEqual(await service.getListing(id), expected);
});

test("API detail maps 404 to undefined and propagates other failures", async () => {
  const missing = client({
    source: "api",
    fetcher: async () => new Response(null, { status: 404 }),
  });
  assert.equal(await missing.getListing("missing"), undefined);
  for (const status of [401, 403, 500, 503]) {
    const failing = client({
      source: "api",
      fetcher: async () => new Response(null, { status }),
    });
    await assert.rejects(
      failing.getListing("chair"),
      new RegExp(`HTTP ${status}`),
    );
  }
  const offline = client({
    source: "api",
    fetcher: async () => {
      throw new Error("Connection refused");
    },
  });
  await assert.rejects(offline.getListing("chair"), /Connection refused/);
});

test("API detail rejects malformed, mismatched, and unavailable listings", async () => {
  const valid = demoListings[0];
  for (const invalid of [
    null,
    {},
    { ...valid, id: "wrong" },
    { ...valid, publisher: null },
    ...["hidden", "sold", "archived"].map((status) => ({ ...valid, status })),
  ]) {
    const service = client({
      source: "api",
      fetcher: async () => Response.json(invalid),
    });
    await assert.rejects(
      service.getListing("chair"),
      /invalid listing response/,
    );
  }
  const invalidJson = client({
    source: "api",
    fetcher: async () => new Response("not JSON"),
  });
  await assert.rejects(invalidJson.getListing("chair"), SyntaxError);
});

for (const baseUrl of [
  "http://marketplace:8000",
  "http://localhost:8080/api/",
]) {
  test(`search encodes the keyword and preserves the API base path: ${baseUrl}`, async () => {
    const keyword = "C++ & 自行车 #1? 50%_";
    const expected = {
      items: [demoListings[1]],
      total: 21,
      limit: 20,
      offset: 20,
    };
    let calls = 0;
    const service = client({
      source: "api",
      baseUrl,
      fetcher: async (url, options) => {
        calls++;
        assert.equal(
          url.origin + url.pathname,
          `${baseUrl.replace(/\/+$/, "")}/listings/search`,
        );
        assert.deepEqual(Object.fromEntries(url.searchParams), {
          query: keyword,
          limit: "20",
          offset: "20",
        });
        assert.equal(url.hash, "");
        assert.equal(options.cache, "no-store");
        assert.ok(options.signal instanceof AbortSignal);
        return Response.json(expected);
      },
    });
    assert.deepEqual(
      await service.searchListings(`  ${keyword}  `, { offset: 20 }),
      expected,
    );
    assert.equal(calls, 1);
  });
}

test("blank searches request the ordinary listings page", async () => {
  const expected = await client().getListings({ limit: 2, offset: 1 });
  const service = client({
    source: "api",
    fetcher: async (url) => {
      assert.equal(
        String(url),
        "http://backend:8000/listings?limit=2&offset=1",
      );
      return Response.json(expected);
    },
  });
  for (const source of [service, client()]) {
    assert.deepEqual(
      await source.searchListings("  \t", { limit: 2, offset: 1 }),
      expected,
    );
  }
});

test("mock search matches available titles and descriptions before paging", async () => {
  const fixtures = [
    { ...demoListings[0], title: "Bike helmet", description: null },
    { ...demoListings[1], description: "Used for bike photography" },
    { ...demoListings[2], title: "Bike rack", status: "hidden" },
    { ...demoListings[3], title: "Bike shoes", status: "sold" },
    { ...demoListings[4], title: "Bike lock", status: "archived" },
    { ...demoListings[5], description: null },
  ];
  const service = createMockListingsClient(fixtures);
  const result = await service.searchListings("  bIkE ", {
    limit: 1,
    offset: 1,
  });
  assert.deepEqual(result, {
    items: [fixtures[1]],
    total: 2,
    limit: 1,
    offset: 1,
  });
  assert.deepEqual(await service.searchListings("no-match"), {
    items: [],
    total: 0,
    limit: 20,
    offset: 0,
  });
});

test("search respects the 200 character limit before contacting the API", async () => {
  const service = client({
    source: "api",
    fetcher: async () => {
      throw new Error("Unexpected fetch");
    },
  });
  for (const source of [service, client()]) {
    await assert.rejects(source.searchListings("x".repeat(201)), /at most 200/);
  }
  const result = await client().searchListings("x".repeat(200));
  assert.equal(result.total, 0);
});

test("search propagates API failures and invalid responses without mock fallback", async () => {
  await assert.rejects(
    client({
      source: "api",
      fetcher: async () => new Response(null, { status: 503 }),
    }).searchListings("chair"),
    /HTTP 503/,
  );
  await assert.rejects(
    client({
      source: "api",
      fetcher: async () => Response.json({ items: [] }),
    }).searchListings("chair"),
    /invalid response/,
  );
});
