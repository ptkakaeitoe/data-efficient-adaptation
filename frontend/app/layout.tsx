import type { Metadata } from "next";
import { Geist_Mono, Inter } from "next/font/google";
import "./globals.css";
import "./research.css";

// Fonts match the presentation deck: Inter for text, Geist Mono for numbers.
// Exposed as CSS variables so only the research workspace opts in.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const geistMono = Geist_Mono({ subsets: ["latin"], variable: "--font-geist-mono", display: "swap" });

export const metadata: Metadata = {
  title: "Model Studio · Data Efficiency Research",
  description: "Compare repetition and synthetic augmentation with reproducible local language-model experiments.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" className={`${inter.variable} ${geistMono.variable}`}><body>{children}</body></html>;
}
