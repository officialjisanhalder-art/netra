import type { Metadata, Viewport } from "next";
import { Playfair_Display, Plus_Jakarta_Sans, IBM_Plex_Mono } from "next/font/google";
import "./globals.css";
import Navbar from "@/components/Navbar";
import PwaRegister from "@/components/PwaRegister";
import { BRANDING } from "@/lib/branding";

const playfair = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-playfair",
  weight: ["600", "700"],
});

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-jakarta",
  weight: ["400", "500", "600", "700"],
});

const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  variable: "--font-plex-mono",
  weight: ["400", "500", "600"],
});

export const metadata: Metadata = {
  applicationName: BRANDING.appName,
  title: BRANDING.fullTitle,
  description: BRANDING.description,
  manifest: BRANDING.assets.manifest,
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: BRANDING.appName,
  },
  icons: {
    icon: [
      { url: BRANDING.assets.favicon, type: "image/svg+xml" },
      { url: BRANDING.assets.icon192, sizes: "192x192", type: "image/png" },
    ],
    apple: [{ url: BRANDING.assets.icon192, sizes: "192x192", type: "image/png" }],
  },
};

export const viewport: Viewport = {
  themeColor: BRANDING.colors.navy,
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${playfair.variable} ${jakarta.variable} ${plexMono.variable}`}
    >
      <body className="min-h-screen bg-[#fbf8f1] text-[#111827] antialiased">
        <PwaRegister />
        <Navbar />
        <main>{children}</main>
        <footer className="mt-14 bg-[#0f2744] py-8 text-xs text-[#cbd5e1]">
          <div className="mx-auto flex max-w-6xl flex-col justify-between gap-4 px-4 sm:flex-row sm:items-center sm:px-6">
            <div className="space-y-1">
              <p className="font-editorial text-base font-semibold text-white">
                {BRANDING.appName} — {BRANDING.motto}
              </p>
              <p className="text-[#94a3b8]">
                {BRANDING.description}
              </p>
            </div>
            <div className="flex flex-wrap gap-4 font-mono text-[11px] text-[#e7d5af]">
              <a href="https://affidavit.eci.gov.in/" target="_blank" rel="noreferrer" className="hover:underline">
                ECI Form 26
              </a>
              <a href="https://sansad.in/ls" target="_blank" rel="noreferrer" className="hover:underline">
                Digital Sansad
              </a>
              <a href="https://www.myneta.info/" target="_blank" rel="noreferrer" className="hover:underline">
                ADR / MyNeta
              </a>
            </div>
          </div>
        </footer>
      </body>
    </html>
  );
}
