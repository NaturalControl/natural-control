import type { Metadata } from "next";
import { Atkinson_Hyperlegible_Next } from "next/font/google";
import "./globals.css";

// Designed by the Braille Institute for low-vision readers: letters that are hard to confuse.
// next/font downloads it once and serves it from this app; no request goes to Google at runtime.
const hyperlegible = Atkinson_Hyperlegible_Next({ subsets: ["latin"], variable: "--font-body" });

export const metadata: Metadata = {
  title: "Natural Control",
  description: "Voice supervision of a computer agent for blind and visually impaired users.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={hyperlegible.variable}>
      <body>{children}</body>
    </html>
  );
}
