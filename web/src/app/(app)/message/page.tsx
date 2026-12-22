import { Suspense } from "react";
import { MessageFlow } from "./message-flow";

export default function MessagePage() {
  return (
    <Suspense>
      <MessageFlow />
    </Suspense>
  );
}
