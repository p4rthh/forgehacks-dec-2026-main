import { meshParts } from "./mesh-parts";

self.onmessage = (event: MessageEvent<number>) => {
  const parts = meshParts(event.data);
  const buffers = Object.values(parts).flatMap((p) => [p.position.buffer, p.normal.buffer, p.ao.buffer, p.index.buffer]);
  (self as unknown as Worker).postMessage(parts, buffers as ArrayBuffer[]);
};
