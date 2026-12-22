import { meshParts, type Parts } from "./mesh-parts";

/** Models the fox off the main thread, so the page stays responsive while it happens. */
export function buildParts(detail: number): Promise<Parts> {
  return new Promise<Parts>((resolve, reject) => {
    const worker = new Worker(new URL("./parts.worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (event: MessageEvent<Parts>) => {
      worker.terminate();
      resolve(event.data);
    };
    worker.onerror = worker.onmessageerror = () => {
      worker.terminate();
      reject(new Error("The worker could not model the fox"));
    };
    worker.postMessage(detail);
    // Workers can be blocked by policy; then it happens here instead.
  }).catch(() => meshParts(detail));
}
