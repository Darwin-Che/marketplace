import assert from "node:assert/strict";
import test from "node:test";
import {
  logisticsLabel,
  quantityLabel,
  regionLabel,
  REPORT_REASONS,
} from "../src/lib/listing/format.ts";

test("pickup has no distance; dropoff and delivery show miles", () => {
  assert.equal(
    logisticsLabel({ method: "pickup", max_distance_km: null }),
    "Pickup",
  );
  assert.equal(
    logisticsLabel({ method: "dropoff", max_distance_km: 8 }),
    "Dropoff within 5 mi",
  );
  assert.equal(
    logisticsLabel({ method: "delivery", max_distance_km: 20 }),
    "Delivery within 12 mi",
  );
  assert.equal(
    logisticsLabel({ method: "delivery", max_distance_km: 0.3 }),
    "Delivery within 1 mi",
  );
});

test("region shows city and state only", () => {
  assert.equal(
    regionLabel({
      id: "new-york-10001",
      label: "New York, NY, 10001",
      state_code: "NY",
      city: "New York",
      postal_code: "10001",
    }),
    "New York, NY",
  );
});

test("quantity is hidden for a single item", () => {
  assert.equal(quantityLabel(1), null);
  assert.equal(quantityLabel(3), "3 available");
});

test("report reasons match the backend's list", () => {
  assert.deepEqual(
    REPORT_REASONS.map(({ value }) => value),
    ["fake_item", "scam", "prohibited_item", "misleading_info", "other"],
  );
});
