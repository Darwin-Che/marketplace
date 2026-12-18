import assert from "node:assert/strict";
import test from "node:test";
import {
  createListing,
  ListingRequestError,
} from "../src/lib/create-listing.ts";
import { createMockListingsClient } from "../src/lib/listings/mock-client.ts";

const fixture = (await createMockListingsClient().getListings()).items[0];
const input = {
  title: "A chair",
  description: "Good condition",
  price: "45.25",
  quantity: 1,
  region_id: "region-id",
  status: "available",
  logistics: [{ method: "delivery", max_distance_km: 5 }],
};

for (const status of ["available", "hidden"]) {
  test(`POSTs JSON with the session cookie and accepts saved ${status} listings without images`, async () => {
    const saved = { ...fixture, status, images: [], cover_image: "" };
    const result = await createListing(input, async (url, init) => {
      assert.equal(url, "/api/listings");
      assert.equal(init.method, "POST");
      assert.equal(init.credentials, "same-origin");
      assert.equal(init.headers["Content-Type"], "application/json");
      assert.deepEqual(JSON.parse(init.body), input);
      return Response.json(saved, { status: 201 });
    });
    assert.deepEqual(result, saved);
  });
}

test("maps backend validation errors to form fields", async () => {
  await assert.rejects(
    createListing(input, async () =>
      Response.json(
        {
          detail: [
            { loc: ["body", "region_id"], msg: "Select an existing region" },
            { loc: ["body", "price"], msg: "Invalid price" },
            {
              loc: ["body", "logistics", 0, "max_distance_km"],
              msg: "Invalid distance",
            },
          ],
        },
        { status: 422 },
      ),
    ),
    (error) => {
      assert.ok(error instanceof ListingRequestError);
      assert.deepEqual(error.fields, {
        region: "Select an existing region",
        price: "Invalid price",
        deliveryDistance: "Invalid distance",
      });
      return true;
    },
  );
});

for (const [status, pattern] of [
  [401, /sign in/],
  [403, /account/],
  [503, /try again/],
  [422, /review the form/],
]) {
  test(`handles HTTP ${status} without reporting success`, async () => {
    await assert.rejects(
      createListing(input, async () => new Response("unavailable", { status })),
      pattern,
    );
  });
}

test("rejects malformed success responses and propagates network failure", async () => {
  await assert.rejects(
    createListing(input, async () => Response.json({})),
    /invalid creation response/,
  );
  await assert.rejects(
    createListing(input, async () => {
      throw new Error("offline");
    }),
    /offline/,
  );
});
