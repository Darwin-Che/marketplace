import assert from "node:assert/strict";
import test from "node:test";
import {
  fetchProposalGroups,
  ProposalGroupsRequestError,
} from "../src/lib/proposal-groups-client.ts";

const proposal = {
  id: "proposal",
  listing_id: "listing",
  buyer_id: "buyer",
  quantity: 1,
  total_price: "12.00",
  logistic_method: "pickup",
  comment: null,
  status: "pending",
  created_at: "2026-12-20T00:00:00Z",
  updated_at: "2026-12-20T00:00:00Z",
  buyer: { id: "buyer", name: "Bea", avatar_url: null },
};
const group = {
  listing: {
    id: "listing",
    title: "Chair",
    cover_image: "",
    status: "sold",
    publisher: { id: "seller", name: "Sam" },
  },
  proposals: [proposal],
};
const page = { items: [group], total: 3, limit: 2, offset: 2 };

function load(body, init) {
  return fetchProposalGroups(
    "http://backend/api",
    "buyer",
    "mp_session=test",
    { limit: 2, offset: 2 },
    async () => Response.json(body, init),
  );
}

for (const side of ["buyer", "seller"]) {
  test(`forwards the session and pagination to the ${side} list`, async () => {
    const result = await fetchProposalGroups(
      "http://backend/api/",
      side,
      "mp_session=test",
      { limit: 2, offset: 2 },
      async (url, init) => {
        assert.equal(
          String(url),
          `http://backend/api/proposals/${side}?limit=2&offset=2`,
        );
        assert.equal(init.headers.Cookie, "mp_session=test");
        assert.equal(init.cache, "no-store");
        return Response.json(page);
      },
    );
    assert.deepEqual(result, page);
  });
}

for (const status of [401, 403, 503]) {
  test(`preserves HTTP ${status} for the proposals page`, async () => {
    await assert.rejects(
      load({}, { status }),
      (error) =>
        error instanceof ProposalGroupsRequestError && error.status === status,
    );
  });
}

test("rejects malformed proposal groups", async () => {
  for (const body of [
    {},
    { ...page, total: 0 },
    { ...page, limit: 99 },
    { ...page, items: [{ ...group, proposals: [] }] },
    { ...page, items: [{ ...group, listing: { ...group.listing, id: "x" } }] },
    {
      ...page,
      items: [{ ...group, listing: { ...group.listing, status: 1 } }],
    },
  ]) {
    await assert.rejects(load(body));
  }
});
