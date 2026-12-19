import assert from "node:assert/strict";
import test from "node:test";
import {
  fetchMyListings,
  MyListingsRequestError,
} from "../src/lib/my-listings-client.ts";
import { createMockListingsClient } from "../src/lib/listings/mock-client.ts";

test("forwards the session, avoids caching, and requests owner listings with pagination", async () => {
  const fixture = await createMockListingsClient().getListings({
    limit: 2,
    offset: 2,
  });
  const result = await fetchMyListings(
    "http://backend/api/",
    "mp_session=test",
    { limit: 2, offset: 2 },
    async (url, init) => {
      assert.equal(
        String(url),
        "http://backend/api/listings/mine?limit=2&offset=2",
      );
      assert.equal(init.headers.Cookie, "mp_session=test");
      assert.equal(init.cache, "no-store");
      return Response.json(fixture);
    },
  );
  assert.deepEqual(result, fixture);
});

for (const status of [401, 403, 503]) {
  test(`preserves HTTP ${status} for the page to handle`, async () => {
    await assert.rejects(
      fetchMyListings(
        "http://backend/api",
        "mp_session=test",
        {},
        async () => new Response(null, { status }),
      ),
      (error) =>
        error instanceof MyListingsRequestError && error.status === status,
    );
  });
}

test("rejects malformed responses", async () => {
  await assert.rejects(
    fetchMyListings("http://backend/api", "mp_session=test", {}, async () =>
      Response.json({ items: [], total: 1, limit: 999, offset: 0 }),
    ),
    /invalid response/,
  );
});
