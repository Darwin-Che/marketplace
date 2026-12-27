import assert from "node:assert/strict";
import test from "node:test";
import {
  fetchProposalDetail,
  ProposalDetailRequestError,
  proposalHistory,
} from "../src/lib/proposal-detail-client.ts";

const detail = {
  id: "proposal",
  listing_id: "listing",
  buyer_id: "buyer",
  quantity: 1,
  total_price: "12.00",
  logistic_method: "pickup",
  comment: null,
  status: "pending",
  created_at: "2026-12-20T00:00:00Z",
  updated_at: "2026-12-21T00:00:00Z",
  buyer: { id: "buyer", name: "Bea", avatar_url: null },
  seller: { id: "seller", name: "Sam", avatar_url: null },
  listing: {
    id: "listing",
    title: "Chair",
    cover_image: "",
    status: "available",
    publisher: { id: "seller", name: "sam" },
  },
  viewer: "seller",
};

function load(body, init) {
  return fetchProposalDetail(
    "http://backend/api/",
    "proposal",
    "mp_session=test",
    async (url, options) => {
      assert.equal(String(url), "http://backend/api/proposals/proposal");
      assert.equal(options.headers.Cookie, "mp_session=test");
      assert.equal(options.cache, "no-store");
      return Response.json(body, init);
    },
  );
}

test("loads one proposal with the viewer's session", async () => {
  assert.deepEqual(await load(detail), detail);
});

test("treats unknown proposals and malformed IDs as not found", async () => {
  assert.equal(await load({}, { status: 404 }), undefined);
  assert.equal(await load({}, { status: 422 }), undefined);
});

test("preserves other failures and rejects malformed details", async () => {
  for (const status of [401, 403, 503]) {
    await assert.rejects(
      load({}, { status }),
      (error) =>
        error instanceof ProposalDetailRequestError && error.status === status,
    );
  }
  for (const change of [
    { id: "another" },
    { viewer: "admin" },
    { listing: { ...detail.listing, id: "another" } },
    { seller: { ...detail.seller, id: "another" } },
    { seller: null },
  ]) {
    await assert.rejects(load({ ...detail, ...change }));
  }
});

test("history adds the final status once a proposal is settled", () => {
  const sent = { status: "pending", at: detail.created_at };
  assert.deepEqual(proposalHistory(detail), [sent]);
  assert.deepEqual(proposalHistory({ ...detail, status: "accepted" }), [
    sent,
    { status: "accepted", at: detail.updated_at },
  ]);
});
