"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowRightIcon } from "./Icons";
import { NetraLogo } from "./NetraLogo";
import { BRANDING } from "@/lib/branding";

const NAV_ITEMS = [
  { href: "/", label: "Home" },
  { href: "/#directory", label: "Directory" },
  { href: "/scan", label: BRANDING.products.scan },
  { href: "/compare", label: BRANDING.products.compare },
  { href: "/chat", label: BRANDING.products.ai },
  { href: "/analytics", label: "Analytics" },
  { href: "/coverage", label: BRANDING.products.tracker },
  { href: "/admin", label: "Admin" },
];

export default function Navbar() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-40 border-b border-[#e6dfd1] bg-[#fbf8f1]/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5 shrink-0">
          <NetraLogo className="h-9 w-9 shrink-0 rounded-lg shadow-xs" />
          <div className="flex flex-col leading-none">
            <span className="font-editorial text-lg font-bold tracking-wider text-[#0f2744] sm:text-xl">
              {BRANDING.appName}
            </span>
            <span className="font-mono text-[9px] font-medium tracking-widest text-[#b78223] uppercase">
              {BRANDING.subtitle}
            </span>
          </div>
        </Link>

        <nav className="hidden items-center gap-1 lg:flex">
          {NAV_ITEMS.map((item) => {
            const active =
              item.href === "/"
                ? pathname === "/"
                : item.href !== "/#directory" && pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-[#0f2744] font-semibold text-white"
                    : "text-[#475569] hover:bg-[#f2ead9]/70 hover:text-[#0f2744]"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2 shrink-0">
          <Link
            href="/chat"
            className="hidden sm:inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border border-[#c8922d] bg-[#fdf6e7] px-3 py-2 text-xs font-semibold text-[#0f2744] transition hover:bg-[#f6ead0]"
          >
            <span>{BRANDING.products.ai}</span>
          </Link>
          <Link
            href="/scan"
            className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-md bg-[#0f2744] px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-[#193961]"
          >
            <span>{BRANDING.products.scan}</span>
            <ArrowRightIcon className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>

      {/* Mobile & Tablet Nav Strip */}
      <nav className="flex items-center gap-1 overflow-x-auto border-t border-[#ece5d8] px-4 py-1.5 lg:hidden">
        {NAV_ITEMS.map((item) => {
          const active =
            item.href === "/"
              ? pathname === "/"
              : item.href !== "/#directory" && pathname?.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`shrink-0 rounded px-2.5 py-1 text-xs font-medium ${
                active ? "bg-[#0f2744] text-white" : "text-[#475569]"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}
