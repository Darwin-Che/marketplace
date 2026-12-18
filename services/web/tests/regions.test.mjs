import assert from "node:assert/strict";
import test from "node:test";
import { findCityRegion, searchRegions } from "../src/lib/regions.ts";

const regions = [
  {
    id: "postal-match",
    label: "Boston, MA, 02108",
    city: "Boston",
    state_code: "MA",
    postal_code: "02108",
  },
  {
    id: "city-only",
    label: "Boston, MA",
    city: "Boston",
    state_code: "MA",
    postal_code: null,
  },
];

test("region search encodes input and preserves API ordering and postal codes", async () => {
  const signal = new AbortController().signal;
  const result = await searchRegions(
    "  New York & %  ",
    signal,
    async (url, options) => {
      assert.equal(url, "/api/regions?input=New+York+%26+%25");
      assert.equal(options.signal, signal);
      assert.equal(options.cache, "no-store");
      return Response.json(regions);
    },
  );
  assert.deepEqual(result, regions);
});

test("blank region input never fetches and no matches returns an empty array", async () => {
  const signal = new AbortController().signal;
  assert.deepEqual(
    await searchRegions("  ", signal, () => {
      throw new Error("Unexpected fetch");
    }),
    [],
  );
  assert.deepEqual(
    await searchRegions("missing", signal, async () => Response.json([])),
    [],
  );
});

test("region search surfaces HTTP, network, and invalid response errors", async () => {
  const signal = new AbortController().signal;
  await assert.rejects(
    searchRegions(
      "Boston",
      signal,
      async () => new Response(null, { status: 503 }),
    ),
    /HTTP 503/,
  );
  await assert.rejects(
    searchRegions("Boston", signal, async () => {
      throw new Error("Offline");
    }),
    /Offline/,
  );
  for (const invalid of [
    null,
    {},
    [null],
    [{ ...regions[0], postal_code: 2108 }],
    [{ ...regions[0], label: null }],
  ]) {
    await assert.rejects(
      searchRegions("Boston", signal, async () => Response.json(invalid)),
      /invalid response/,
    );
  }
});

test("region search propagates request cancellation", async () => {
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(
    searchRegions("Boston", controller.signal, async (_url, { signal }) => {
      signal.throwIfAborted();
      return Response.json(regions);
    }),
    { name: "AbortError" },
  );
});

test("postal search scopes city and state in the API request", async () => {
  const result = await searchRegions(
    "021",
    new AbortController().signal,
    async (url) => {
      assert.equal(url, "/api/regions?input=021&city=Boston&state_code=MA");
      return Response.json([regions[0]]);
    },
    { city: "Boston", state_code: "MA" },
  );
  assert.deepEqual(result, [regions[0]]);
});

test("ZIP-first selection resolves the canonical city-only region", async () => {
  const result = await findCityRegion(
    regions[0],
    new AbortController().signal,
    async (url) => {
      assert.equal(url, "/api/regions?input=Boston&city=Boston&state_code=MA");
      return Response.json([regions[1]]);
    },
  );
  assert.equal(result.id, "city-only");
  assert.equal(result.postal_code, null);
});

test("ZIP-first lookup rejects missing or mismatched city regions", async () => {
  for (const matches of [
    [],
    [regions[0]],
    [{ ...regions[1], state_code: "NY" }],
  ]) {
    await assert.rejects(
      findCityRegion(regions[0], new AbortController().signal, async () =>
        Response.json(matches),
      ),
      /City region not found/,
    );
  }
});
