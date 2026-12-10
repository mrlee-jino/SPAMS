import type { Metadata } from "next";
import "./globals.css";
import "./research.css";
export const metadata: Metadata = {
  title: "SPAMS · Smart Pond Aqua-Quality Monitoring System",
  description:
    "Two-node water-quality monitoring and Nile tilapia feeding-response research dashboard.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
