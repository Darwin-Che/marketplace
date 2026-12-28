import assert from "node:assert/strict";
import test from "node:test";
import {
  sellerProposalAction,
  createSellerProposalSubmitter,
  ProposalRequestError,
} from "../src/lib/proposals.ts";
const saved = {
  id: "offer",
  listing_id: "listing",
  buyer_id: "buyer",
  quantity: 1,
  total_price: "10.00",
  logistic_method: "pickup",
  comment: null,
  status: "accepted",
  created_at: "2026-12-20T00:00:00Z",
  updated_at: "2026-12-26T00:00:00Z",
};
test("seller requests include session and acceptance key", async () => {
  for (const action of ["accept", "reject"]) {
    const result = await sellerProposalAction(
      "offer",
      action,
      "key",
      async (url, options) => {
        assert.equal(url, `/api/proposals/offer/${action}`);
        assert.equal(options.method, "POST");
        assert.equal(options.credentials, "same-origin");
        assert.equal(
          options.headers["Idempotency-Key"],
          action === "accept" ? "key" : undefined,
        );
        return Response.json({
          ...saved,
          status: action === "accept" ? "accepted" : "rejected",
        });
      },
    );
    assert.equal(result.id, "offer");
  }
});
test("lost acceptance response retries with same key and scopes keys by proposal", async () => {
  const keys = [];
  let fail = true;
  const submit = createSellerProposalSubmitter(async (url, options) => {
    keys.push(options.headers["Idempotency-Key"]);
    if (fail) {
      fail = false;
      throw new Error("network");
    }
    return Response.json({
      ...saved,
      id: url.includes("another") ? "another" : "offer",
    });
  });
  await assert.rejects(submit("offer", "accept"));
  await submit("offer", "accept");
  await submit("another", "accept");
  assert.equal(keys[0], keys[1]);
  assert.notEqual(keys[1], keys[2]);
});
test("seller errors preserve HTTP status and reject mismatched success", async () => {
  for (const status of [401, 403, 404, 409, 422, 503])
    await assert.rejects(
      sellerProposalAction("offer", "accept", "key", async () =>
        Response.json({ detail: "problem" }, { status }),
      ),
      (e) => e instanceof ProposalRequestError && e.status === status,
    );
  for (const changes of [
    { id: "wrong" },
    { status: "pending" },
    { quantity: 0 },
  ])
    await assert.rejects(
      sellerProposalAction("offer", "accept", "key", async () =>
        Response.json({ ...saved, ...changes }),
      ),
    );
});
