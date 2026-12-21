import assert from "node:assert/strict";
import test from "node:test";
import {
  createProposal,
  createProposalSubmitter,
  withdrawProposal,
  prepareProposal,
  ProposalRequestError,
} from "../src/lib/proposals.ts";

const input = {
  listing_id: "listing",
  quantity: 2,
  total_price: "12.00",
  logistic_method: "pickup",
  comment: null,
};
const saved = {
  ...input,
  id: "proposal",
  buyer_id: "buyer",
  status: "pending",
  created_at: "2026-12-20T00:00:00Z",
  updated_at: "2026-12-20T00:00:00Z",
};
const listing = {
  id: "listing",
  quantity: 3,
  logistics: [{ method: "pickup" }],
};
const draft = {
  quantity: "2",
  total_price: "12",
  logistic_method: "pickup",
  comment: "",
};

test("validates offer quantity, money, logistics and comment", () => {
  assert.deepEqual(prepareProposal(draft, listing).data, input);
  for (const change of [
    { quantity: "0" },
    { quantity: "4" },
    { quantity: "1.5" },
    { total_price: "-1" },
    { total_price: "NaN" },
    { total_price: "1.234" },
    { logistic_method: "delivery" },
    { comment: "a".repeat(1001) },
  ]) {
    assert.ok(prepareProposal({ ...draft, ...change }, listing).errors);
  }
});

test("creation sends authentication cookies and idempotency key", async () => {
  const result = await createProposal(input, "key", async (url, init) => {
    assert.equal(url, "/api/proposals");
    assert.equal(init.method, "POST");
    assert.equal(init.credentials, "same-origin");
    assert.equal(init.headers["Idempotency-Key"], "key");
    assert.deepEqual(JSON.parse(init.body), input);
    return Response.json(saved, { status: 201 });
  });
  assert.deepEqual(result, saved);
});

test("lost responses retain the key; edits and success start new requests", async () => {
  const keys = [];
  let fail = true;
  const submit = createProposalSubmitter(async (_, init) => {
    keys.push(init.headers["Idempotency-Key"]);
    if (fail) throw new Error("offline");
    return Response.json({ ...saved, ...JSON.parse(init.body) });
  });
  await assert.rejects(submit(input));
  await assert.rejects(submit(input));
  assert.equal(keys[0], keys[1]);
  fail = false;
  await submit({ ...input, quantity: 1 });
  assert.notEqual(keys[1], keys[2]);
  await submit(input);
  assert.notEqual(keys[2], keys[3]);
});

test("withdrawal requires the same proposal and withdrawn status", async () => {
  const withdrawn = { ...saved, status: "withdrawn" };
  assert.deepEqual(
    await withdrawProposal(saved.id, async (url, init) => {
      assert.equal(url, "/api/proposals/proposal/withdraw");
      assert.equal(init.method, "POST");
      return Response.json(withdrawn);
    }),
    withdrawn,
  );
  await assert.rejects(
    withdrawProposal(saved.id, async () => Response.json(saved)),
  );
});

for (const status of [401, 403, 404, 409, 422, 503]) {
  test("handles action error " + status, async () => {
    await assert.rejects(
      createProposal(
        input,
        "key",
        async () => new Response("failed", { status }),
      ),
      ProposalRequestError,
    );
  });
}

test("rejects malformed successful responses", async () => {
  await assert.rejects(
    createProposal(input, "key", async () => Response.json({})),
  );
});
