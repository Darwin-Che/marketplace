import assert from "node:assert/strict";
import test from "node:test";
import { saveListing } from "../src/lib/edit-listing.ts";
import { ListingRequestError } from "../src/lib/create-listing.ts";
import {
  createListingDraft,
  hasListingChanges,
  prepareListing,
} from "../src/lib/publish-listing.ts";
import { createMockListingsClient } from "../src/lib/listings/mock-client.ts";
import { fetchListingForViewer } from "../src/lib/listing-management-client.ts";

const fixture = (await createMockListingsClient().getListings()).items[0];
const editable = {
  ...fixture,
  description: "A useful item",
  images: ["/existing-one", "/existing-two"],
  image_ids: ["image-one", "image-two"],
  logistics: [
    { method: "pickup", max_distance_km: null },
    { method: "delivery", max_distance_km: 12.5 },
  ],
};

test("preloads every editable field and preserves existing images in order", () => {
  const draft = createListingDraft(editable);
  assert.equal(draft.title, editable.title);
  assert.equal(draft.description, editable.description);
  assert.equal(draft.price, String(editable.price));
  assert.equal(draft.quantity, String(editable.quantity));
  assert.deepEqual(draft.region, editable.region);
  assert.deepEqual(draft.distances, { dropoff: "", delivery: "12.5" });
  const result = prepareListing(draft);
  assert.ok(result.data);
  assert.deepEqual(result.data.image_ids, editable.image_ids);
  assert.deepEqual(result.data.logistics, editable.logistics);
});

test("returning to listings is safe only when editable values match the last saved listing", () => {
  const draft = createListingDraft(editable);
  assert.equal(hasListingChanges(draft, editable), false);
  const edits = [
    { title: "Another title" },
    { description: "Another description" },
    { price: "99.99" },
    { quantity: "50" },
    { region: null },
    { methods: ["pickup"] },
    { distances: { ...draft.distances, delivery: "30" } },
    { images: [...draft.images].reverse() },
    { images: draft.images.slice(1) },
    {
      images: [
        ...draft.images,
        { id: "pending-upload", url: "blob:pending", status: "uploading" },
      ],
    },
  ];
  for (const edit of edits) {
    assert.equal(hasListingChanges({ ...draft, ...edit }, editable), true);
  }
  assert.equal(
    hasListingChanges(
      { ...draft, status: "sold" },
      { ...editable, status: "available" },
    ),
    true,
  );
  assert.equal(
    hasListingChanges(createListingDraft(editable), editable),
    false,
  );
  const saved = { ...editable, title: "Saved new title", status: "sold" };
  assert.equal(hasListingChanges(createListingDraft(saved), saved), false);
  assert.equal(
    hasListingChanges(
      {
        ...draft,
        images: draft.images.map((image) => ({
          ...image,
          name: "New display name",
          progress: 100,
        })),
      },
      editable,
    ),
    false,
  );
});

for (const status of ["available", "hidden", "sold", "archived"]) {
  test(`saves ${status} using PUT with all fields and no publication timestamp`, async () => {
    const input = {
      ...prepareListing(createListingDraft(editable)).data,
      status,
    };
    const result = await saveListing(editable.id, input, async (url, init) => {
      assert.equal(url, `/api/listings/${editable.id}`);
      assert.equal(init.method, "PUT");
      assert.equal(init.credentials, "same-origin");
      assert.equal(init.cache, "no-store");
      assert.deepEqual(JSON.parse(init.body), input);
      assert.equal("created_at" in JSON.parse(init.body), false);
      return Response.json({ ...editable, status });
    });
    assert.equal(result.status, status);
    assert.equal(result.created_at, editable.created_at);
  });
}

test("maps update validation failures to the same form fields as publishing", async () => {
  await assert.rejects(
    saveListing(
      editable.id,
      prepareListing(createListingDraft(editable)).data,
      async () =>
        Response.json(
          { detail: [{ loc: ["body", "image_ids"], msg: "Invalid images" }] },
          { status: 422 },
        ),
    ),
    (error) =>
      error instanceof ListingRequestError &&
      error.fields.images === "Invalid images",
  );
});

for (const status of [401, 403, 404, 503]) {
  test(`does not report a successful save after HTTP ${status}`, async () => {
    await assert.rejects(
      saveListing(editable.id, {}, async () => new Response(null, { status })),
      ListingRequestError,
    );
  });
}

test("management reads forward cookies without caching and accept private listings", async () => {
  const result = await fetchListingForViewer(
    "http://backend/api/",
    editable.id,
    "mp_session=test",
    true,
    async (url, init) => {
      assert.equal(url, `http://backend/api/listings/${editable.id}/edit`);
      assert.equal(init.headers.Cookie, "mp_session=test");
      assert.equal(init.cache, "no-store");
      return Response.json({ ...editable, status: "hidden" });
    },
  );
  assert.equal(result.status, "hidden");
});

test("viewer reads accept private owner responses for the redirect and hide inaccessible listings", async () => {
  const owner = await fetchListingForViewer(
    "http://backend/api",
    editable.id,
    "mp_session=test",
    false,
    async () => Response.json({ ...editable, status: "archived" }),
  );
  assert.equal(owner.status, "archived");
  for (const status of [401, 403, 404]) {
    assert.equal(
      await fetchListingForViewer(
        "http://backend/api",
        editable.id,
        "",
        true,
        async () => new Response(null, { status }),
      ),
      undefined,
    );
  }
  await assert.rejects(
    fetchListingForViewer(
      "http://backend/api",
      editable.id,
      "",
      true,
      async () => Response.json({ ...editable, image_ids: [] }),
    ),
    /invalid edit response/,
  );
});
