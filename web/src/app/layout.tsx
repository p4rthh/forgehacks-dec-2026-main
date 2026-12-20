import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Header } from "@/components/header";
import { LanguageProvider } from "@/components/language";
import "./tokens.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "SameDeal",
  description: "See what changed between the job you were promised and the contract.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <LanguageProvider>
          <Header />
          <main className="main">{children}</main>
        </LanguageProvider>
      </body>
    </html>
  );
}
