import type { ReactNode } from "react";
import { Header } from "@/components/header";

/** Every screen except the home page: the plain header and one narrow column. */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <Header />
      <main className="main">{children}</main>
    </>
  );
}
