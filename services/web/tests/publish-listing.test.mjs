import assert from "node:assert/strict";
import test from "node:test";
import { prepareListing } from "../src/lib/publish-listing.ts";

function draft(overrides = {}) {
  return {
    images: [{ id: "cover", url: "blob:cover", name: "cover.png" }],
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
    hidden: false,
    ...overrides,
  };
}

const methods = ["pickup", "dropoff", "delivery"];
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
