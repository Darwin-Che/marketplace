import assert from "node:assert/strict";
import test from "node:test";
import {
  ConversationRequestError,
  startConversation,
} from "../src/lib/conversations-client.ts";

test("creates or reuses a conversation using only the listing ID", async (t) => {
  for (const status of [201, 200]) {
    const result = {
      id: "conversation",
      seller_id: "seller",
      created: status === 201,
    };
    t.mock.method(globalThis, "fetch", async (url, init) => {
      assert.equal(url, "/api/conversations");
      assert.equal(init.method, "POST");
      assert.equal(init.credentials, "same-origin");
      assert.deepEqual(JSON.parse(init.body), { listing_id: "listing" });
      return Response.json(result, { status });
    });
    assert.deepEqual(await startConversation("listing"), result);
    t.mock.restoreAll();
  }
});

test("preserves session expiry and server errors for the UI", async (t) => {
  for (const status of [400, 401, 403, 404, 503]) {
    t.mock.method(globalThis, "fetch", async () =>
      Response.json({ detail: "Request rejected" }, { status }),
    );
    await assert.rejects(
      startConversation("listing"),
      (error) =>
        error instanceof ConversationRequestError &&
        error.status === status &&
        error.message === "Request rejected",
    );
    t.mock.restoreAll();
  }
});

test("handles a proxy error without JSON", async (t) => {
  t.mock.method(
    globalThis,
    "fetch",
    async () => new Response("Unavailable", { status: 502 }),
  );
  await assert.rejects(startConversation("listing"), /Please try again/);
});

test("loads the private conversation list without caching", async (t) => {
  const { fetchConversations } =
    await import("../src/lib/conversations-client.ts");
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "/api/conversations");
    assert.equal(init.credentials, "same-origin");
    assert.equal(init.cache, "no-store");
    return Response.json([]);
  });
  assert.deepEqual(await fetchConversations(), []);
});

test("marks only the specified read sequence and accepts empty 204", async (t) => {
  const { markConversationRead } =
    await import("../src/lib/conversations-client.ts");
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "/api/conversations/chat-id/read");
    assert.equal(init.method, "POST");
    assert.deepEqual(JSON.parse(init.body), { seq: 3 });
    return new Response(null, { status: 204 });
  });
  await markConversationRead("chat-id", 3);
});

test("message reads use the REST cursor names and requested page size", async (t) => {
  const { fetchMessages } = await import("../src/lib/conversations-client.ts");
  const queries = [
    { limit: 25, before_seq: 90 },
    { limit: 50, after_seq: 120 },
    {},
  ];
  for (const query of queries) {
    t.mock.method(globalThis, "fetch", async (url, init) => {
      const parsed = new URL(url, "http://localhost");
      assert.equal(parsed.pathname, "/api/conversations/chat-id/messages");
      assert.deepEqual(
        Object.fromEntries(parsed.searchParams),
        Object.fromEntries(
          Object.entries(query).map(([k, v]) => [k, String(v)]),
        ),
      );
      assert.equal(init.cache, "no-store");
      return Response.json([]);
    });
    assert.deepEqual(await fetchMessages("chat-id", query), []);
    t.mock.restoreAll();
  }
});

test("sends text to /send and preserves the idempotency key", async (t) => {
  const { sendMessage } = await import("../src/lib/conversations-client.ts");
  const message = {
    id: "message",
    conversation_id: "chat-id",
    seq: 1,
    sender_id: "user",
    body: "Hello",
    sent_at: "2026-12-21T12:00:00Z",
    client_idem_id: "retry-id",
  };
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(url, "/api/conversations/chat-id/send");
    assert.equal(init.method, "POST");
    assert.deepEqual(JSON.parse(init.body), {
      body: "Hello",
      client_idem_id: "retry-id",
    });
    return Response.json(message, { status: 201 });
  });
  assert.deepEqual(await sendMessage("chat-id", "Hello", "retry-id"), message);
});
