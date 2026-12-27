import assert from "node:assert/strict";
import test from "node:test";
import { createListingsClient } from "../src/lib/listings-client.ts";
import { createMockListingsClient } from "../src/lib/listings/mock-client.ts";
import {
  readSuggestions,
  searchQueryError,
  suggestionMatch,
} from "../src/lib/listings/shared.ts";

test("highlight only the first matching word prefix, preserving original case", () => {
  assert.deepEqual(suggestionMatch("Cabinet bike", " BI "), {
    start: 8,
    end: 10,
  });
  assert.deepEqual(suggestionMatch("Bike BIKE", "bi"), { start: 0, end: 2 });
  assert.equal(suggestionMatch("Cabinet", "bi"), null);
  assert.equal(suggestionMatch("1Bike", "bi"), null);
  assert.equal(suggestionMatch("车Bike", "bi"), null);
  assert.equal(suggestionMatch("Bike", "   "), null);
});

test("suggestion highlights treat punctuation literally and use Unicode boundaries", () => {
  for (const [title, query, expected] of [
    ["New_C++ notes", "c++", "C++"],
    ["Tips .* rules", ".*", ".*"],
    ["Bike - 90%_off", "90%_", "90%_"],
    ["Cabinet-bike rack", "BIKE R", "bike r"],
    ["Road / [red]", "[r", "[r"],
    ["单车🚲自行车", "自行", "自行"],
    ["İstanbul 🚲Bike", "bi", "Bi"],
    ["İtem", "i\u0307t", "İt"],
    ["New 🚲 gear", "🚲", "🚲"],
  ]) {
    const match = suggestionMatch(title, query);
    assert.ok(match, title);
    assert.equal(title.slice(match.start, match.end), expected);
  }
  assert.equal(suggestionMatch("Plain title", ".*"), null);
  assert.equal(suggestionMatch("New C notes", "C++"), null);
});

test("invalid URL search text is rejected before API requests", async () => {
  const query = new URL("https://example.test/search?q=a%00b").searchParams.get(
    "q",
  );
  assert.match(searchQueryError(query), /invalid character/);
  assert.equal(searchQueryError(""), undefined);
  assert.equal(searchQueryError("🚲".repeat(200)), undefined);
  assert.match(searchQueryError("🚲".repeat(201)), /at most 200/);
  const client = createListingsClient({
    source: "api",
    baseUrl: "http://marketplace:8000",
    fetcher: () => assert.fail("invalid query reached fetch"),
  });
  await assert.rejects(client.searchListings(query), /invalid character/);
  await assert.rejects(client.getSuggestions(query), /invalid character/);
});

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
