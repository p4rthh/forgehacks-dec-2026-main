import type { Metadata } from "next";
import { Suspense } from "react";
import { Login } from "@/components/login/login";

export const metadata: Metadata = { title: "Log in · SameDeal" };

export default function LoginPage() {
  // Suspense: the form reads ?next= from the address.
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}
