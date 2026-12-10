import { expect, test } from "vitest";
import { readEvents } from "./sse";

test("events survive being split anywhere, including inside a multi-byte character", async () => {
  const sent = [{ text: "₹1,62,000" }, { text: "मेरी फीस" }];
  const bytes = new TextEncoder().encode(
    sent.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
  );
  const oneByteAtATime = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
      controller.close();
    },
  });
  const received = [];
  for await (const event of readEvents(oneByteAtATime)) received.push(event);
  expect(received).toEqual(sent);
});
