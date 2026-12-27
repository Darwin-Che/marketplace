import assert from "node:assert/strict";
import test from "node:test";
import { createListingsClient } from "../src/lib/listings-client.ts";
import { createMockListingsClient } from "../src/lib/listings/mock-client.ts";
import { readSuggestions } from "../src/lib/listings/shared.ts";

test("a single letter suggests available titles beginning with it before matching later words", async () => {
  const {
    items: [sample],
  } = await createMockListingsClient().getListings();
  const fixtures = [
    "Bicycle",
    "City bike",
    "Blue chair",
    "BICYCLE",
    "Cabinet",
    "Road-bike",
    "Banned",
  ].map((title, index) => ({
    ...sample,
    title,
    id: String(index),
    status: title === "Banned" ? "hidden" : "available",
  }));
  const client = createMockListingsClient(fixtures);
  assert.deepEqual(await client.getSuggestions(" b "), [
    "BICYCLE",
    "Blue chair",
    "Road-bike",
    "City bike",
  ]);
  assert.deepEqual(await client.getSuggestions("bi"), [
    "BICYCLE",
    "Road-bike",
    "City bike",
  ]);
  assert.deepEqual(await client.getSuggestions("%"), []);
  assert.deepEqual(await client.getSuggestions(" "), []);
  assert.deepEqual(await createMockListingsClient().getSuggestions("b"), [
    "City bicycle",
  ]);
});

test("suggestions are bounded, case-insensitive and support non-English titles", async () => {
  const {
    items: [sample],
  } = await createMockListingsClient().getListings();
  const listings = Array.from({ length: 9 }, (_, i) => ({
    ...sample,
    id: String(i),
    title: "自行车 " + i,
  }));
  const titles = await createMockListingsClient(listings).getSuggestions("自");
  assert.equal(titles.length, 6);
  assert.equal(titles[0], "自行车 8");
});

test("API suggestions use a dedicated uncached title endpoint, including for special characters", async () => {
  let calls = 0;
  const client = createListingsClient({
    source: "api",
    baseUrl: "http://marketplace:8000/api/",
    fetcher: async (url, options) => {
      calls++;
      assert.equal(url.pathname, "/api/listings/suggestions");
      assert.equal(url.searchParams.get("query"), "C++ & 50% #1");
      assert.equal(options.cache, "no-store");
      assert.ok(options.signal instanceof AbortSignal);
      return Response.json(["C++ & 50% #1 textbook"]);
    },
  });
  assert.deepEqual(await client.getSuggestions(" "), []);
  await assert.rejects(client.getSuggestions("a".repeat(201)));
  assert.deepEqual(await client.getSuggestions(" C++ & 50% #1 "), [
    "C++ & 50% #1 textbook",
  ]);
  assert.equal(calls, 1);
});

test("invalid suggestion responses cannot be used as dropdown options", async () => {
  for (const data of [
    null,
    {},
    [""],
    ["bike", "bike"],
    ["bike", 4],
    ["x".repeat(31)],
    ["a", "b", "c", "d", "e", "f", "g"],
  ]) {
    await assert.rejects(readSuggestions(Response.json(data)));
  }
  await assert.rejects(readSuggestions(Response.json([], { status: 503 })));
  assert.deepEqual(await readSuggestions(Response.json([])), []);
});
