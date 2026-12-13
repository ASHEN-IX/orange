import type { Metadata } from "next";
import "./globals.css";
import "maplibre-gl/dist/maplibre-gl.css";
import { AppProviders } from "@/components/app-providers";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = {
  title: "CX Pulse | Customer intelligence",
  description: "Customer experience intelligence and operational insights.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const isSynthetic = (process.env.DATA_MODE ?? "synthetic") === "synthetic";
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body>
        <AppProviders isSynthetic={isSynthetic}>
          <AppShell>{children}</AppShell>
        </AppProviders>
      </body>
    </html>
  );
}
