import type { Viewport } from "next";
import type { ReactNode } from "react";
import { fontRoles } from "@/app/fonts";
import { Footer } from "@/components/footer";
import { Header } from "@/components/header";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  // Lets the colour of the bar run under the notch; the bar and the footer keep their words clear of it.
  viewportFit: "cover",
  interactiveWidget: "resizes-content",
  themeColor: "#2557cc",
};

/** Every screen except the home page: the bar, the screen, the footer. */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <div className={`app ${fontRoles}`}>
      <Header />
      <main className="main">{children}</main>
      <Footer />
    </div>
  );
}
