export const BRANDING = {
  appName: process.env.NEXT_PUBLIC_APP_NAME || "NETRA",
  subtitle: "INDIA VOTER INTELLIGENCE",
  fullTitle: "NETRA | AI Political Transparency & Voter Intelligence",
  tagline: "Know Your Leaders. Verify Their Claims.",
  description:
    "NETRA is an AI-powered political transparency and voter intelligence platform for India. Scan campaign posters, inspect sworn affidavits, audit promises, compare records, and research with Netra AI.",
  motto: "A Smarter, More Informed Democracy • Powered by NETRA",
  products: {
    scan: "Netra Scan",
    reportCard: "Netra Report Card",
    promiseIntelligence: "Netra Promise Intelligence",
    compare: "Netra Compare",
    ai: "Netra AI",
    tracker: "Netra Tracker",
  },
  colors: {
    cream: "#fbf8f1",
    navy: "#0f2744",
    gold: "#c8922d",
  },
  assets: {
    favicon: "/favicon.svg",
    icon192: "/icon-192.png",
    icon512: "/icon-512.png",
    manifest: "/manifest.json",
  },
} as const;
