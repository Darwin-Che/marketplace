import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { conversationStream, mergeMessages } from "../src/lib/chat-socket.ts";

const msg = (seq) => ({
  id: String(seq),
  seq,
  conversation_id: "a",
  body: "Hello",
});

test("REST and socket copies merge once in sequence order in either order", () => {
  for (const first of [msg(1), msg(2)]) {
    const messages = mergeMessages([first], [msg(2), msg(1)]);
    assert.deepEqual(messages, [msg(1), msg(2)]);
  }
});

function setup(t, fetchPage) {
  const state = { messages: [], read: [], visible: true, errors: [] };
  const stream = conversationStream(
    "a",
    fetchPage,
    (batch) => {
      state.messages = mergeMessages(state.messages, batch);
    },
    async (seq) => {
      state.read.push(seq);
    },
    () => state.visible,
    (err) => state.errors.push(err),
    () => {},
  );
  t.after(() => {
    stream.stop();
    assert.deepEqual(state.errors, []);
  });
  return { state, stream };
}

test("filters other rooms, catches a gap and defers reads while hidden", async (t) => {
  const { state, stream } = setup(t, async (after) =>
    after === undefined ? [msg(1)] : after === 1 ? [msg(2), msg(3)] : [],
  );
  stream.refresh();
  await settle();
  state.visible = false;
  stream.message({ ...msg(4), conversation_id: "b" });
  stream.message(msg(3));
  await settle();
  assert.deepEqual(state.messages, [msg(1), msg(2), msg(3)]);
  assert.deepEqual(state.read, [1]);
  state.visible = true;
  stream.refresh();
  await settle();
  assert.deepEqual(state.read, [1, 3]);
});

test("reconnect catches up across pages even with a concurrent socket update", async (t) => {
  const cursors = [];
  const { state, stream } = setup(t, async (after) => {
    cursors.push(after);
    if (after === undefined) return [msg(1)];
    if (after === 1) return Array.from({ length: 50 }, (_, i) => msg(i + 2));
    return after === 51 ? [msg(52)] : [];
  });
  stream.refresh();
  await settle();
  stream.refresh();
  stream.message(msg(52));
  await settle();
  assert.deepEqual(cursors.slice(0, 3), [undefined, 1, 51]);
  assert.deepEqual(
    state.messages,
    Array.from({ length: 52 }, (_, i) => msg(i + 1)),
  );
  assert.equal(state.read.at(-1), 52);
});

test("stopped conversation ignores late history and events", async (t) => {
  const { state, stream } = setup(t, async () => [msg(1)]);
  stream.refresh();
  stream.stop();
  stream.message(msg(2));
  await settle();
  assert.deepEqual(state.messages, []);
  assert.deepEqual(state.read, []);
});
