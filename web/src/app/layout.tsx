import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LinearClaw - OpenClaw Sidecar Panel",
  description: "Task orchestration panel for OpenClaw",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">
        {children}
      </body>
    </html>
  );
}
