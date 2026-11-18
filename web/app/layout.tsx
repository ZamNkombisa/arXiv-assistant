import type { Metadata } from "next";
import { Hanken_Grotesk, Literata } from "next/font/google";
import "./globals.css";

const sans = Hanken_Grotesk({ variable: "--font-sans-ui", subsets: ["latin"] });
const serif = Literata({ variable: "--font-serif-read", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "arxiv-assistant",
  description: "Ask questions about recent arXiv papers and see which passage backs each claim.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body>{children}</body>
    </html>
  );
}