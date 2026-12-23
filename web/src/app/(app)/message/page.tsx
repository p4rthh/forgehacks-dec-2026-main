import type { Metadata } from "next";
import { Suspense } from "react";
import { MessageFlow } from "./message-flow";

export const metadata: Metadata = { title: "Check a message · SameDeal" };

export default function MessagePage() {
  return (
    <Suspense>
      <MessageFlow />
    </Suspense>
  );
}
