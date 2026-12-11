import type { Metadata, Viewport } from "next";
import "./globals.css";
import { CommodityProvider } from "@/components/CommodityContext";
import Nav from "@/components/Nav";

export const metadata: Metadata = {
  title: "Karnataka Agricultural Commodity Intelligence",
  description: "Daily Prices | Historical Trends | Market Analytics for Arecanut, Arabica Coffee and Cocoa (INR)",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#166534" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body className="min-h-screen antialiased">
        <CommodityProvider>
          <Nav />
          <main className="mx-auto max-w-6xl px-4 py-5">{children}</main>
          <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-neutral-500">
            All prices in Indian Rupees (₹). Sources: AGMARKNET via data.gov.in (GODL licence), Coffee Board of India.
            Mandi, farmgate and auction prices are labelled separately. No price is estimated or filled in.
          </footer>
        </CommodityProvider>
      </body>
    </html>
  );
}
