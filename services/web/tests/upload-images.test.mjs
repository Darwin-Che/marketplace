import assert from "node:assert/strict";
import test from "node:test";
import { uploadImage, uploadImages } from "../src/lib/upload-images.ts";

function image(id = crypto.randomUUID()) {
  return {
    id,
    url: "blob:preview",
    name: "photo.png",
    file: new File(["data"], "photo.png", { type: "image/png" }),
    status: "queued",
  };
}

function mockUpload(t, { completeFailure = false, putStatus = 200 } = {}) {
  const counts = { reserve: 0, put: 0, complete: 0, active: 0, maximum: 0 };
  class XHR {
    upload = {};
    status = putStatus;
    open(method) {
      assert.equal(method, "PUT");
    }
    setRequestHeader() {}
    send() {
      counts.put++;
      counts.maximum = Math.max(counts.maximum, ++counts.active);
      setTimeout(() => {
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 4,
          total: 4,
        });
        counts.active--;
        this.onload();
      }, 5);
    }
    abort() {
      this.onabort?.();
    }
  }
  const previous = Object.getOwnPropertyDescriptor(
    globalThis,
    "XMLHttpRequest",
  );
  Object.defineProperty(globalThis, "XMLHttpRequest", {
    value: XHR,
    configurable: true,
  });
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, "XMLHttpRequest", previous);
    else delete globalThis.XMLHttpRequest;
  });
  t.mock.method(globalThis, "fetch", async (path, init) => {
    assert.equal(init.credentials, "same-origin");
    if (path === "/api/assets") {
      counts.reserve++;
      const body = JSON.parse(init.body);
      return Response.json({
        id: body.upload_id,
        status: "pending",
        upload_url: "https://storage.example/upload",
        headers: {},
      });
    }
    counts.complete++;
    if (completeFailure && counts.complete === 1)
      return Response.json({ detail: "Try processing again" }, { status: 503 });
    return Response.json({ id: path.split("/")[3], status: "ready" });
  });
  return counts;
}

test("completion retry retains uploaded file and skips reserve and PUT", async (t) => {
  const counts = mockUpload(t, { completeFailure: true });
  let current = image();
  const states = [];
  const update = (value) => {
    current = value;
    states.push(value.status);
  };
  const signal = new AbortController().signal;
  await uploadImage(current, update, signal);
  assert.equal(current.status, "failed");
  assert.equal(current.uploaded, true);
  await uploadImage(current, update, signal);
  assert.equal(current.status, "ready");
  assert.equal(counts.reserve, 1);
  assert.equal(counts.put, 1);
  assert.equal(counts.complete, 2);
  assert.ok(states.includes("processing"));
});

test("upload queue limits concurrency to two files", async (t) => {
  const counts = mockUpload(t);
  const ready = [];
  await uploadImages(
    Array.from({ length: 5 }, () => image()),
    (value) => {
      if (value.status === "ready") ready.push(value.id);
    },
    new AbortController().signal,
  );
  assert.equal(ready.length, 5);
  assert.equal(counts.maximum, 2);
});

test("an already-created GCS object is completed after a lost PUT response", async (t) => {
  const counts = mockUpload(t, { putStatus: 412 });
  let current = image();
  await uploadImage(
    current,
    (value) => {
      current = value;
    },
    new AbortController().signal,
  );
  assert.equal(current.status, "ready");
  assert.equal(counts.complete, 1);
});
