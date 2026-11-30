"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { fetchCoverageStats } from "@/lib/api";
import { BRANDING } from "@/lib/branding";
import { CoverageStatsResponse } from "@/lib/types";

export default function DatabaseCoveragePage() {
  const [data, setData] = useState<CoverageStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [regionFilter, setRegionFilter] = useState<"all" | "State" | "Union Territory">("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "complete" | "partial" | "missing">("all");
  const [search, setSearch] = useState("");

  useEffect(() => {
    fetchCoverageStats()
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load coverage statistics"))
      .finally(() => setLoading(false));
  }, []);

  const filteredRegions = useMemo(() => {
    if (!data) return [];
    return data.regions.filter((r) => {
      if (regionFilter !== "all" && r.region_type !== regionFilter) return false;
      if (statusFilter !== "all" && r.coverage_status !== statusFilter) return false;
      if (search.trim() && !r.state_name.toLowerCase().includes(search.trim().toLowerCase())) return false;
      return true;
    });
  }, [data, regionFilter, statusFilter, search]);

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl space-y-6 px-4 py-10 sm:px-6">
        <div className="h-10 w-80 animate-pulse rounded bg-[#ede5d6]" />
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-[#ede5d6]" />
          ))}
        </div>
        <div className="h-96 animate-pulse rounded-2xl bg-[#ede5d6]" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12 text-center">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-900">
          {error || "Database coverage telemetry could not be loaded."}
        </div>
      </div>
    );
  }

  const t = data.totals;
  const statePct = t.total_states > 0 ? Math.round((t.states_covered / t.total_states) * 100) : 0;
  const utPct = t.total_uts > 0 ? Math.round((t.uts_covered / t.total_uts) * 100) : 0;

  const primaryKpis = [
    { label: "Unique Politicians", value: t.unique_politicians.toLocaleString() },
    { label: "Election Candidates", value: t.unique_election_candidates.toLocaleString() },
    { label: "Historical Election Rows", value: t.historical_election_records.toLocaleString() },
    { label: "Sworn Affidavits", value: t.affidavits.toLocaleString() },
    { label: "Verified Official", value: t.verified_official_records.toLocaleString() },
    { label: "Secondary / Pending", value: t.secondary_and_unverified_records.toLocaleString() },
  ];

  const roleCards = [
    { label: "Current MPs (LS & RS)", value: t.current_mps.toLocaleString(), query: "candidate_type=MP&is_current=true" },
    { label: "Former MPs", value: t.former_mps.toLocaleString(), query: "candidate_type=MP&is_current=false" },
    { label: "Current State MLAs", value: t.current_mlas.toLocaleString(), query: "candidate_type=MLA&is_current=true" },
    { label: "Former State MLAs", value: t.former_mlas.toLocaleString(), query: "candidate_type=MLA&is_current=false" },
    { label: "Legislative Council (MLCs)", value: t.mlcs.toLocaleString(), query: "house=Vidhan%20Parishad" },
    { label: "Ministers, CMs & Governors", value: t.ministers_and_governors.toLocaleString(), query: "" },
  ];

  return (
    <div className="mx-auto max-w-6xl space-y-8 px-4 py-8 sm:px-6">
      {/* Header */}
      <div className="flex flex-col gap-4 border-b border-[#e6dfd1] pb-6 md:flex-row md:items-end md:justify-between">
        <div className="space-y-2">
          <p className="font-mono-label text-[11px] font-semibold tracking-wider text-[#b78223] uppercase">
            {BRANDING.products.tracker} • National Coverage Audit
          </p>
          <h1 className="font-editorial text-3xl font-bold text-[#0f2744] sm:text-4xl">
            {BRANDING.appName} India Political Database Coverage
          </h1>
          <p className="max-w-2xl text-sm text-[#475569]">
            Live SQL metrics across parliamentary chambers, state legislatures, executive offices, sworn affidavits,
            and election history across all 28 Indian states and 8 union territories.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link
            href="/chat"
            className="rounded-lg border border-[#c8922d] bg-[#fdf6e7] px-4 py-2 text-xs font-semibold text-[#0f2744] hover:bg-[#f6ead0]"
          >
            Ask {BRANDING.products.ai}
          </Link>
          <Link
            href="/#directory"
            className="rounded-lg border border-[#d5cbb9] bg-white px-4 py-2 text-xs font-semibold text-[#0f2744] hover:bg-[#fbf8f1]"
          >
            Browse Directory
          </Link>
          <Link
            href="/admin"
            className="rounded-lg bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white hover:bg-[#193961]"
          >
            Manage Sources & Conflicts
          </Link>
        </div>
      </div>

      {/* Primary KPI Grid */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {primaryKpis.map((item) => (
          <div
            key={item.label}
            className="rounded-xl border border-[#e6dfd1] bg-white p-4 shadow-xs"
          >
            <p className="font-editorial text-2xl font-bold text-[#0f2744] sm:text-3xl">{item.value}</p>
            <p className="mt-1 text-xs font-medium text-[#556070]">{item.label}</p>
          </div>
        ))}
      </section>

      {/* Role Classification & National Progress */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 rounded-2xl border border-[#e6dfd1] bg-white p-5 shadow-xs lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
              Classification by Constitutional Role
            </h2>
            <span className="font-mono-label text-[11px] text-[#64748b] uppercase">
              Disjoint role tracking
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {roleCards.map((rc) => (
              <div
                key={rc.label}
                className="rounded-xl border border-[#ece5d8] bg-[#fbf8f1]/70 p-3.5"
              >
                <p className="font-editorial text-xl font-bold text-[#0f2744]">{rc.value}</p>
                <p className="mt-0.5 text-xs text-[#475569]">{rc.label}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 rounded-2xl border border-[#e6dfd1] bg-white p-5 shadow-xs">
          <h2 className="font-editorial text-xl font-bold text-[#0f2744]">Pipeline & Integrity</h2>

          <div className="space-y-2">
            <div className="flex justify-between text-xs font-medium text-[#0f2744]">
              <span>Indian States Covered</span>
              <span>
                {t.states_covered} / {t.total_states} ({statePct}%)
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#efe7d8]">
              <div className="h-full rounded-full bg-[#0f2744]" style={{ width: `${statePct}%` }} />
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex justify-between text-xs font-medium text-[#0f2744]">
              <span>Union Territories Covered</span>
              <span>
                {t.uts_covered} / {t.total_uts} ({utPct}%)
              </span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#efe7d8]">
              <div className="h-full rounded-full bg-[#c8922d]" style={{ width: `${utPct}%` }} />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 pt-2 text-xs">
            <div className="rounded-lg bg-[#fbf8f1] p-2.5">
              <p className="font-semibold text-[#0f2744]">{t.source_documents}</p>
              <p className="text-[#64748b]">Source Archives</p>
            </div>
            <div className="rounded-lg bg-[#fbf8f1] p-2.5">
              <p className="font-semibold text-[#0f2744]">{t.open_conflict_reviews}</p>
              <p className="text-[#64748b]">Open Conflicts</p>
            </div>
            <div className="rounded-lg bg-emerald-50/70 p-2.5">
              <p className="font-semibold text-emerald-900">{t.successful_imports}</p>
              <p className="text-emerald-700">Successful Syncs</p>
            </div>
            <div className="rounded-lg bg-amber-50/70 p-2.5">
              <p className="font-semibold text-amber-900">{t.failed_imports}</p>
              <p className="text-amber-700">Failed Imports</p>
            </div>
          </div>
        </div>
      </section>

      {/* Geographic Coverage Table: 28 States + 8 Union Territories */}
      <section className="space-y-4 rounded-2xl border border-[#e6dfd1] bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
              State & Union Territory Coverage ({filteredRegions.length})
            </h2>
            <p className="text-xs text-[#64748b]">
              Regional totals include Lok Sabha, Vidhan Sabha, by-election, and Rajya Sabha records linked to each state/UT.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter state or UT..."
              className="rounded-lg border border-[#d5cbb9] bg-[#fbf8f1]/50 px-3 py-1.5 text-xs text-[#0f2744]"
            />
            <select
              value={regionFilter}
              onChange={(e) => setRegionFilter(e.target.value as "all" | "State" | "Union Territory")}
              aria-label="Filter region type"
              className="rounded-lg border border-[#d5cbb9] bg-white px-2.5 py-1.5 text-xs text-[#0f2744]"
            >
              <option value="all">All (36)</option>
              <option value="State">States (28)</option>
              <option value="Union Territory">Union Territories (8)</option>
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as "all" | "complete" | "partial" | "missing")}
              aria-label="Filter coverage status"
              className="rounded-lg border border-[#d5cbb9] bg-white px-2.5 py-1.5 text-xs text-[#0f2744]"
            >
              <option value="all">All Statuses</option>
              <option value="complete">Complete</option>
              <option value="partial">Partial</option>
              <option value="missing">Missing</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-xs">
            <thead>
              <tr className="border-b border-[#e6dfd1] bg-[#fbf8f1] text-[11px] font-semibold text-[#556070] uppercase">
                <th className="px-3 py-2.5">State / UT</th>
                <th className="px-3 py-2.5">Type</th>
                <th className="px-3 py-2.5 text-right">Politicians</th>
                <th className="px-3 py-2.5 text-right">Elected Reps</th>
                <th className="px-3 py-2.5 text-right">PC Seats</th>
                <th className="px-3 py-2.5 text-right">AC Seats</th>
                <th className="px-3 py-2.5 text-right">Affidavits</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">Missing Datasets / Gaps</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#efe7d8]">
              {filteredRegions.map((reg) => {
                const badgeClass =
                  reg.coverage_status === "complete"
                    ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                    : reg.coverage_status === "partial"
                      ? "bg-amber-50 text-amber-800 border-amber-200"
                      : "bg-red-50 text-red-800 border-red-200";
                return (
                  <tr key={reg.id} className="hover:bg-[#fbf8f1]/70">
                    <td className="px-3 py-2.5 font-semibold text-[#0f2744]">
                      <Link
                        href={`/?state=${encodeURIComponent(reg.state_name)}#directory`}
                        className="hover:text-[#b78223] hover:underline"
                      >
                        {reg.state_name}
                      </Link>
                    </td>
                    <td className="px-3 py-2.5 text-[#556070]">{reg.region_type}</td>
                    <td className="px-3 py-2.5 text-right font-medium text-[#0f2744]">
                      {reg.total_candidates.toLocaleString()}
                    </td>
                    <td className="px-3 py-2.5 text-right text-[#475569]">
                      {reg.elected_representatives.toLocaleString()}
                    </td>
                    <td className="px-3 py-2.5 text-right text-[#475569]">
                      {reg.parliamentary_constituencies_count}
                    </td>
                    <td className="px-3 py-2.5 text-right text-[#475569]">
                      {reg.assembly_elections_count}
                    </td>
                    <td className="px-3 py-2.5 text-right text-[#475569]">
                      {reg.affidavits_count.toLocaleString()}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${badgeClass}`}
                      >
                        {reg.coverage_status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-[#64748b]">
                      {reg.missing_datasets || "Core archives loaded"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Source Provenance & Honest Coverage Gaps */}
      <section className="rounded-2xl border border-[#e6dfd1] bg-[#fbf8f1] p-5 text-xs text-[#475569] space-y-2">
        <h3 className="font-editorial text-base font-bold text-[#0f2744]">
          Public Source Provenance & Known Access Boundaries
        </h3>
        <p>
          Records above are imported strictly from publicly accessible election & legislative archives (TCPD Lok Dhaba GE/AE
          archives 1962-2022, TCPD Rajya Sabha 1952-2022, in-rolls ECI Statistical Result releases 2022-2026, DataMeet MyNeta
          Form 26 CSV archives, and Wikidata civic SPARQL). Official interactive portals with CAPTCHA/session protection
          (such as <span className="font-mono">affidavit.eci.gov.in</span>) are linked for source verification rather than bypassed.
        </p>
      </section>
    </div>
  );
}
