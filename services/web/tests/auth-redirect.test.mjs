import assert from "node:assert/strict";
import test from "node:test";
import { safeNextPath } from "../src/lib/auth/redirect.ts";

test("keeps paths inside the site", () => {
  assert.equal(safeNextPath("/listings/chair"), "/listings/chair");
  assert.equal(safeNextPath("/search?q=desk"), "/search?q=desk");
});

test("falls back to home for missing or outside destinations", () => {
  for (const value of [
    null,
    undefined,
    "",
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "listings/chair",
  ]) {
    assert.equal(safeNextPath(value), "/", String(value));
  }
});

test("does not loop back to the sign-in page", () => {
  assert.equal(safeNextPath("/signin"), "/");
  assert.equal(safeNextPath("/signin?next=%2F"), "/");
});
