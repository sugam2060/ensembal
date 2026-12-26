import { describe, expect, it } from "vitest";

import { eventReader } from "../src/sse";

const stream =
  ': ping\n\nevent: text\ndata: {"delta":"Héllo 👋 wörld"}\n\n' +
  'event: citation\ndata: {"number":1,"title":"A","page":null}\n\n: ping\n\n' +
  'event: done\ndata: {"text":"Héllo 👋 wörld [1]"}\n\n';
const expected = [
  ["text", { delta: "Héllo 👋 wörld" }],
  ["citation", { number: 1, title: "A", page: null }],
  ["done", { text: "Héllo 👋 wörld [1]" }],
];

function read(chunks: Uint8Array[]) {
  const got: [string, unknown][] = [];
  const feed = eventReader((name, data) => got.push([name, data]));
  chunks.forEach(feed);
  return got;
}

describe("eventReader", () => {
  const bytes = new TextEncoder().encode(stream);

  it("reads the stream split in two at every byte", () => {
    for (let at = 0; at <= bytes.length; at++) {
      expect(read([bytes.slice(0, at), bytes.slice(at)]), `split at ${at}`).toEqual(expected);
    }
  });

  it("reads it one byte at a time", () => {
    expect(read([...bytes].map((byte) => Uint8Array.of(byte)))).toEqual(expected);
  });

  it("skips what is not JSON and what never ends", () => {
    const bad = new TextEncoder().encode('event: text\ndata: {oops\n\nevent: done\ndata: {}');
    expect(read([bad])).toEqual([]);
  });
});
