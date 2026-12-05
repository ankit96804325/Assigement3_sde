import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RoadDocs AI – Intelligent Project Document Assistant",
  description: "Enterprise RAG & Document Intelligence Platform for Road Construction Projects",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
