import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Jurista",
  description: "Research assistant for Shiite jurists — not a mufti.",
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
