"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchAnalytics, fetchPromiseAnalytics } from "@/lib/api";
import { BRANDING } from "@/lib/branding";
import { AnalyticsResponse, PromiseAnalyticsResponse } from "@/lib/types";
import {
  DocumentIcon,
  ShieldCheckIcon,
  TrophyIcon,
  UsersIcon,
} from "@/components/Icons";

const CHART_COLORS = ["#0f2744", "#2563eb", "#c8922d", "#64748b", "#94a3b8"];

function buildConicGradient(items: { count: number }[]) {
  const total = items.reduce((acc, i) => acc + i.count, 0) || 1;
  let current = 0;
  const stops: string[] = [];
  items.forEach((item, idx) => {
    const pct = (item.count / total) * 100;
    const color = CHART_COLORS[idx % CHART_COLORS.length];
    stops.push(`${color} ${current.toFixed(1)}% ${(current + pct).toFixed(1)}%`);
    current += pct;
  });
  return `conic-gradient(${stops.join(", ")})`;
}

export default function AnalyticsDashboardPage() {
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [promiseData, setPromiseData] = useState<PromiseAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([fetchAnalytics(), fetchPromiseAnalytics().catch(() => null)])
      .then(([aRes, pRes]) => {
        setData(aRes);
        if (pRes) setPromiseData(pRes);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load analytics"))
      .finally(() => setLoading(false));
  }, []);

  const totalPartyCount =
    data?.party_breakdown.reduce((acc, i) => acc + i.count, 0) || 1;
  const totalVerifCount =
    data?.verification_breakdown.reduce((acc, i) => acc + i.count, 0) || 1;

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="overflow-hidden rounded-2xl border border-[#e6dfd1] bg-white shadow-xs grid grid-cols-1 lg:grid-cols-12">
        {/* Left Navy Sidebar matching mockup */}
        <aside className="bg-[#0f2744] p-5 text-white lg:col-span-3 space-y-6">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-widest text-[#e7d5af]">
              {BRANDING.appName} Intelligence
            </p>
            <h2 className="font-editorial mt-1 text-xl font-bold">Analytics</h2>
          </div>

          <nav className="space-y-1 text-xs font-medium">
            <Link href="/analytics" className="block rounded-md bg-white/15 px-3 py-2 text-white">
              Dashboard Overview
            </Link>
            <Link href="/#directory" className="block rounded-md px-3 py-2 text-[#cbd5e1] hover:bg-white/10">
              Politicians Directory
            </Link>
            <Link href="/scan" className="block rounded-md px-3 py-2 text-[#cbd5e1] hover:bg-white/10">
              {BRANDING.products.scan}
            </Link>
            <Link href="/compare" className="block rounded-md px-3 py-2 text-[#cbd5e1] hover:bg-white/10">
              {BRANDING.products.compare}
            </Link>
            <Link href="/chat" className="block rounded-md px-3 py-2 text-[#cbd5e1] hover:bg-white/10">
              {BRANDING.products.ai}
            </Link>
            <Link href="/coverage" className="block rounded-md px-3 py-2 text-[#cbd5e1] hover:bg-white/10">
              {BRANDING.products.tracker}
            </Link>
            <Link href="/admin" className="block rounded-md px-3 py-2 text-[#e7d5af] hover:bg-white/10">
              Admin &amp; Live Sync →
            </Link>
          </nav>
        </aside>

        {/* Main Content */}
        <div className="p-6 lg:col-span-9 space-y-6 bg-[#fbf8f1]/40">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h1 className="font-editorial text-2xl font-bold text-[#0f2744] sm:text-3xl">
                Political Insights Dashboard
              </h1>
              <p className="text-xs text-[#556070]">Key insights at a glance from verified database records</p>
            </div>
            <Link
              href="/admin"
              className="rounded-md border border-[#d5cbb9] bg-white px-3 py-1.5 text-xs font-semibold text-[#0f2744] hover:bg-[#f5efe3]"
            >
              Manage Sync &amp; Import
            </Link>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900">
              {error}
            </div>
          )}

          {loading || !data ? (
            <div className="h-72 animate-pulse rounded-xl bg-[#efe7d8]" />
          ) : (
            <>
              {/* Top KPI Cards */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-[#e6dfd1] bg-white p-4 flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                    <UsersIcon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="font-editorial text-xl font-bold text-[#0f2744] tabular-nums">
                      {data.totals.candidates.toLocaleString()}
                    </p>
                    <p className="text-[11px] text-[#556070]">Politicians</p>
                  </div>
                </div>

                <div className="rounded-xl border border-[#e6dfd1] bg-white p-4 flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                    <DocumentIcon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="font-editorial text-xl font-bold text-[#0f2744] tabular-nums">
                      {data.totals.public_records}
                    </p>
                    <p className="text-[11px] text-[#556070]">Public Records</p>
                  </div>
                </div>

                <div className="rounded-xl border border-[#e6dfd1] bg-white p-4 flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                    <TrophyIcon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="font-editorial text-xl font-bold text-[#0f2744] tabular-nums">
                      {data.totals.elections}
                    </p>
                    <p className="text-[11px] text-[#556070]">Elections</p>
                  </div>
                </div>

                <div className="rounded-xl border border-[#e6dfd1] bg-white p-4 flex items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                    <ShieldCheckIcon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="font-editorial text-xl font-bold text-[#0f2744] tabular-nums">
                      {data.totals.sources}
                    </p>
                    <p className="text-[11px] text-[#556070]">Sources</p>
                  </div>
                </div>
              </div>

              {/* Pie & Donut Charts */}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {/* Party-wise Representation */}
                <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-4">
                  <h2 className="font-editorial text-lg font-bold text-[#0f2744]">
                    Party-wise Representation
                  </h2>
                  <div className="flex flex-wrap items-center gap-6">
                    <div
                      className="h-32 w-32 shrink-0 rounded-full border border-[#e6dfd1]"
                      style={{ background: buildConicGradient(data.party_breakdown) }}
                    />
                    <ul className="flex-1 space-y-2 text-xs">
                      {data.party_breakdown.map((item, idx) => (
                        <li key={item.label} className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-2 font-medium text-[#334155]">
                            <span
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                            />
                            {item.label}
                          </span>
                          <span className="font-mono font-semibold text-[#0f2744] tabular-nums">
                            {Math.round((item.count / totalPartyCount) * 100)}% ({item.count})
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>

                {/* Record Verification Status */}
                <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-4">
                  <h2 className="font-editorial text-lg font-bold text-[#0f2744]">
                    Verification &amp; Source Status
                  </h2>
                  <div className="flex flex-wrap items-center gap-6">
                    <div
                      className="relative flex h-32 w-32 shrink-0 items-center justify-center rounded-full"
                      style={{ background: buildConicGradient(data.verification_breakdown) }}
                    >
                      <div className="flex h-16 w-16 items-center justify-center rounded-full bg-white font-mono text-xs font-bold text-[#0f2744]">
                        {data.totals.candidates}
                      </div>
                    </div>
                    <ul className="flex-1 space-y-2 text-xs">
                      {data.verification_breakdown.map((item, idx) => (
                        <li key={item.label} className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-2 font-medium text-[#334155]">
                            <span
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                            />
                            {item.label}
                          </span>
                          <span className="font-mono font-semibold text-[#0f2744] tabular-nums">
                            {Math.round((item.count / totalVerifCount) * 100)}% ({item.count})
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>

              {/* Promise Intelligence Analytics */}
              {promiseData && (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-4">
                    <div className="flex items-center justify-between">
                      <h2 className="font-editorial text-lg font-bold text-[#0f2744]">
                        {BRANDING.products.promiseIntelligence} Tracking
                      </h2>
                      <span className="font-mono text-xs text-[#c8922d]">
                        {promiseData.totals.promises} promises
                      </span>
                    </div>
                    {promiseData.fulfillment_breakdown.length === 0 ? (
                      <p className="text-xs text-[#64748b]">No promises extracted yet.</p>
                    ) : (
                      <div className="flex flex-wrap items-center gap-6">
                        <div
                          className="relative flex h-32 w-32 shrink-0 items-center justify-center rounded-full"
                          style={{
                            background: buildConicGradient(promiseData.fulfillment_breakdown),
                          }}
                        >
                          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-white font-mono text-xs font-bold text-[#0f2744]">
                            {promiseData.totals.promises}
                          </div>
                        </div>
                        <ul className="flex-1 space-y-2 text-xs">
                          {promiseData.fulfillment_breakdown.map((item, idx) => (
                            <li key={item.status} className="flex items-center justify-between gap-2">
                              <span className="inline-flex items-center gap-2 font-medium text-[#334155]">
                                <span
                                  className="h-2.5 w-2.5 rounded-full"
                                  style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                                />
                                {item.label}
                              </span>
                              <span className="font-mono font-semibold text-[#0f2744]">
                                {item.count}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-3">
                    <h2 className="font-editorial text-lg font-bold text-[#0f2744]">
                      Top Promise Categories
                    </h2>
                    {promiseData.top_categories.length === 0 ? (
                      <p className="text-xs text-[#64748b]">No promise categories extracted yet.</p>
                    ) : (
                      <div className="space-y-2.5">
                        {promiseData.top_categories.map((cat) => {
                          const pct = Math.round(
                            (cat.count / (promiseData.totals.promises || 1)) * 100
                          );
                          return (
                            <div key={cat.category} className="space-y-1">
                              <div className="flex justify-between text-xs">
                                <span className="font-medium text-[#0f2744]">{cat.category}</span>
                                <span className="font-mono text-[#556070]">{cat.count}</span>
                              </div>
                              <div className="h-2 w-full overflow-hidden rounded-full bg-[#efe7d8]">
                                <div
                                  className="h-full rounded-full bg-[#c8922d]"
                                  style={{ width: `${Math.max(8, pct)}%` }}
                                />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* State Coverage Bars */}
              <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-3">
                <h2 className="font-editorial text-lg font-bold text-[#0f2744]">
                  State Coverage Breakdown
                </h2>
                <div className="space-y-2.5">
                  {data.state_breakdown.map((st) => {
                    const pct = Math.round((st.count / (data.totals.candidates || 1)) * 100);
                    return (
                      <div key={st.state} className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="font-medium text-[#0f2744]">{st.state}</span>
                          <span className="font-mono text-[#556070]">{st.count} profiles</span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-[#efe7d8]">
                          <div
                            className="h-full rounded-full bg-[#0f2744]"
                            style={{ width: `${Math.max(6, pct)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Recent Updates */}
              <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="font-editorial text-lg font-bold text-[#0f2744]">Recent Updates</h2>
                  <Link href="/admin" className="text-xs font-semibold text-[#c8922d] hover:underline">
                    View All →
                  </Link>
                </div>
                {data.recent_updates.length === 0 ? (
                  <p className="text-xs text-[#64748b]">
                    Database initialized with verified seed &amp; live civic records.
                  </p>
                ) : (
                  <ul className="divide-y divide-[#efe7d8] text-xs">
                    {data.recent_updates.map((u) => (
                      <li key={u.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                        <span className="text-[#0f2744]">
                          <strong className="font-mono uppercase text-[11px] text-[#c8922d]">
                            {u.change_type}
                          </strong>{" "}
                          • {u.new_value || u.table_name}
                        </span>
                        <span className="font-mono text-[11px] text-[#64748b]">
                          {new Date(u.changed_at).toLocaleDateString("en-IN")}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
