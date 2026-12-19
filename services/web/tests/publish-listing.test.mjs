import assert from "node:assert/strict";
import test from "node:test";
import {
  prepareListing,
  unicodeLength,
  limitUnicode,
} from "../src/lib/publish-listing.ts";

function draft(overrides = {}) {
  return {
    images: [],
    title: "A bike",
    description: "Good condition",
    price: "",
    quantity: "",
    region: {
      id: "nyc",
      label: "New York, NY",
      city: "New York",
      state_code: "NY",
      postal_code: null,
    },
    methods: ["pickup"],
    distances: { dropoff: "5", delivery: "25" },
    status: "available",
    ...overrides,
  };
}

test("prepares a creation request without images or client-owned identity", () => {
  const { data, errors } = prepareListing(draft());
  assert.equal(errors, undefined);
  assert.deepEqual(data, {
    title: "A bike",
    description: "Good condition",
    image_ids: [],
    price: "0.00",
    quantity: 1,
    region_id: "nyc",
    status: "available",
    logistics: [{ method: "pickup", max_distance_km: null }],
  });
  assert.equal(
    prepareListing(draft({ status: "hidden" })).data.status,
    "hidden",
  );
});

test("preserves the draft status when preparing create and edit requests", () => {
  for (const status of ["available", "hidden", "sold", "archived"]) {
    assert.equal(prepareListing(draft({ status })).data.status, status);
  }
  assert.ok(prepareListing(draft({ status: "invalid" })).errors.status);
});

test("publishes only ordered, ready asset IDs", () => {
  const images = ["first", "second"].map((id) => ({
    id,
    assetId: id,
    url: `blob:${id}`,
    name: `${id}.png`,
    status: "ready",
  }));
  assert.deepEqual(prepareListing(draft({ images })).data.image_ids, [
    "first",
    "second",
  ]);
  for (const status of ["queued", "uploading", "processing", "failed"]) {
    assert.ok(
      prepareListing(draft({ images: [{ ...images[0], status }] })).errors
        .images,
    );
  }
});

test("validates database money and quantity limits before submitting", () => {
  for (const price of ["-1", "1.001", "10000000000", "Infinity", "NaN"]) {
    assert.ok(prepareListing(draft({ price })).errors.price);
  }
  for (const quantity of ["0", "1.5", "2147483648"]) {
    assert.ok(prepareListing(draft({ quantity })).errors.quantity);
  }
  assert.equal(prepareListing(draft({ price: "85.25" })).data.price, "85.25");
});

const methods = ["pickup", "dropoff", "delivery"];
test("counts Unicode characters consistently with backend storage limits", () => {
  assert.equal(unicodeLength("😀"), 1);
  assert.equal(unicodeLength("e\u0301"), 2);
  assert.equal(limitUnicode("😀a", 1), "😀");
  assert.equal(
    prepareListing(draft({ title: "😀".repeat(30) })).errors,
    undefined,
  );
  assert.ok(prepareListing(draft({ title: "😀".repeat(31) })).errors.title);
});

for (let mask = 1; mask < 8; mask++) {
  const selected = methods.filter((_, index) => mask & (1 << index));
  test(`creates logistics for ${selected.join(" + ")}`, () => {
    const result = prepareListing(draft({ methods: selected }));
    assert.equal(result.errors, undefined);
    assert.deepEqual(
      result.data.logistics,
      selected.map((method) => ({
        method,
        max_distance_km:
          method === "pickup" ? null : method === "dropoff" ? 5 : 25,
      })),
    );
  });
}

test("requires at least one logistics method", () => {
  assert.ok(prepareListing(draft({ methods: [] })).errors.methods);
});

for (const method of ["dropoff", "delivery"]) {
  for (const distance of ["", "0", "-1", "invalid", "Infinity"]) {
    test(`rejects ${method} distance ${JSON.stringify(distance)}`, () => {
      const result = prepareListing(
        draft({
          methods,
          distances: { dropoff: "5", delivery: "25", [method]: distance },
        }),
      );
      assert.deepEqual(Object.keys(result.errors), [`${method}Distance`]);
    });
  }
}

test("ignores distances belonging to deselected methods", () => {
  const result = prepareListing(
    draft({ distances: { dropoff: "invalid", delivery: "" } }),
  );
  assert.deepEqual(result.data.logistics, [
    { method: "pickup", max_distance_km: null },
  ]);
});

test("reports both distance errors when both methods need correction", () => {
  const result = prepareListing(
    draft({ methods, distances: { dropoff: "", delivery: "0" } }),
  );
  assert.deepEqual(Object.keys(result.errors), [
    "dropoffDistance",
    "deliveryDistance",
  ]);
});
