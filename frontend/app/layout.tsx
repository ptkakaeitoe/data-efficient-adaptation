import type { Metadata } from "next";
import "./globals.css";
import "./research.css";

export const metadata: Metadata = {
  title: "Model Studio · Data Efficiency Research",
  description: "Compare repetition and synthetic augmentation with reproducible local language-model experiments.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
