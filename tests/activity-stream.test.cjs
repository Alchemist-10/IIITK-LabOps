const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const context = vm.createContext({ TextDecoder });
vm.runInContext(fs.readFileSync("web/activity.js", "utf8"), context);
const { consumeEvents, submit } = context.LabOpsActivity;
function bytes(text, split = 1) {
  const encoded = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < encoded.length; i += split)
        controller.enqueue(encoded.slice(i, i + split));
      controller.close();
    },
  });
}
test("receives split UTF-8 citations and CRLF frames in order", async () => {
  const received = [];
  const text =
    ': heartbeat\r\n\r\nevent: activity\r\ndata: {"quote":"₹50 · ಕಾಲೇಜು"}\r\n\r\nevent: result\ndata: {"status":"proposed"}\n\n';
  await consumeEvents(bytes(text), (kind, data) =>
    received.push([kind, JSON.parse(JSON.stringify(data))]),
  );
  assert.deepEqual(received, [
    ["activity", { quote: "₹50 · ಕಾಲೇಜು" }],
    ["result", { status: "proposed" }],
  ]);
});
test("an incomplete event fails instead of pretending the run finished", async () => {
  const body = bytes('event: result\ndata: {"status":"proposed"}');
  await assert.rejects(
    consumeEvents(body, () => {}),
    /incomplete/,
  );
  assert.equal(body.locked, false);
});
test("provider error frame remains an error and never becomes a result", async () => {
  context.fetch = async () => ({
    ok: true,
    body: bytes('event: error\ndata: {"message":"Gemini quota reached"}\n\n'),
  });
  await assert.rejects(
    submit("/local", {}, () => {}),
    /quota reached/,
  );
});
test("missing terminal frame is an interrupted check, not an automatic retry", async () => {
  let requests = 0;
  context.fetch = async () => {
    requests++;
    return {
      ok: true,
      body: bytes('event: activity\ndata: {"type":"operation.started"}\n\n'),
    };
  };
  await assert.rejects(
    submit("/local", {}, () => {}),
    (error) => error.interrupted === true,
  );
  assert.equal(requests, 1);
});
