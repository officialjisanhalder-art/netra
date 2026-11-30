"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { fetchAnalytics, fetchCandidates } from "@/lib/api";
import { AnalyticsResponse, CandidateSummary } from "@/lib/types";
import VerificationBadge from "@/components/VerificationBadge";
import CandidateAvatar from "@/components/CandidateAvatar";
import { BRANDING } from "@/lib/branding";
import {
  ArrowRightIcon,
  CameraIcon,
  DocumentIcon,
  SearchIcon,
  ShieldCheckIcon,
  TrophyIcon,
  UsersIcon,
  VerifiedTickIcon,
} from "@/components/Icons";

const STATES = [
  "Delhi",
  "Uttar Pradesh",
  "West Bengal",
  "Karnataka",
  "Kerala",
  "Tamil Nadu",
  "Maharashtra",
  "Bihar",
];

export default function HomePage() {
  const [query, setQuery] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [electionType, setElectionType] = useState("");
  const [electionYear, setElectionYear] = useState("");
  const [candidates, setCandidates] = useState<CandidateSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [recent, setRecent] = useState<CandidateSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    try {
      const saved = localStorage.getItem("recent_candidates");
      if (saved) setRecent(JSON.parse(saved));
    } catch {
      // ignore storage errors
    }
    fetchAnalytics()
      .then(setAnalytics)
      .catch(() => {});
  }, []);

  const loadCandidates = useCallback(
    async (q: string, st: string, eType: string, eYear: string, forceOnline = false) => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetchCandidates({
          q: q.trim() || undefined,
          state: st || undefined,
          election_type: eType || undefined,
          election_year: eYear ? Number(eYear) : undefined,
          per_page: 50,
          online: forceOnline || undefined,
        });
        setCandidates(res.candidates);
        setTotal(res.total);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load candidates");
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    const timer = setTimeout(() => {
      loadCandidates(query, stateFilter, electionType, electionYear, false);
    }, 350);
    return () => clearTimeout(timer);
  }, [query, stateFilter, electionType, electionYear, loadCandidates]);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    loadCandidates(query, stateFilter, electionType, electionYear, true);
  }

  function clearFilters() {
    setQuery("");
    setStateFilter("");
    setElectionType("");
    setElectionYear("");
  }

  return (
    <div className="space-y-12">
      {/* Premium Editorial Hero with Parliament Backdrop */}
      <section className="overflow-hidden border-b border-[#e6dfd1] bg-[#fbf8f1]">
        <div className="relative">
          {/* Architectural Parliament illustration visible on mobile and desktop */}
          <div className="pointer-events-none absolute inset-0">
            <img
              src="/parliament-hero.png"
              alt="Parliament of India"
              className="h-full w-full object-cover object-right opacity-45 sm:opacity-75 md:opacity-95"
            />
            <div className="absolute inset-0 bg-gradient-to-r from-[#fbf8f1] via-[#fbf8f1]/85 via-45% to-[#fbf8f1]/10 md:to-transparent" />
            <div className="absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[#f6f1e6] to-transparent" />
          </div>

          <div className="relative z-10 mx-auto max-w-6xl px-4 pt-10 pb-8 sm:px-6 sm:pt-14 sm:pb-10">
          <div className="max-w-xl space-y-5">
            <h1 className="font-editorial text-4xl font-bold leading-[1.08] tracking-tight text-[#0f2744] sm:text-5xl lg:text-[54px]">
              Know Your Leaders.
              <br />
              <span className="text-[#c8922d]">Verify</span> Their Claims.
            </h1>

            <p className="max-w-md text-base leading-relaxed text-[#334155] sm:text-lg">
              <strong className="text-[#0f2744]">{BRANDING.appName}</strong> — {BRANDING.description}
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <a
                href="#directory"
                className="inline-flex items-center gap-2 rounded-md bg-[#0f2744] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#193961]"
              >
                <SearchIcon className="h-4 w-4" />
                <span>Search Politician</span>
              </a>
              <Link
                href="/scan"
                className="inline-flex items-center gap-2 rounded-md border border-[#cfc5b2] bg-white/95 px-5 py-3 text-sm font-semibold text-[#0f2744] shadow-xs transition hover:bg-[#f5efe3]"
              >
                <CameraIcon className="h-4 w-4 text-[#0f2744]" />
                <span>{BRANDING.products.scan}</span>
              </Link>
              <Link
                href="/chat"
                className="inline-flex items-center gap-2 rounded-md border border-[#c8922d] bg-[#fdf6e7]/95 px-5 py-3 text-sm font-semibold text-[#0f2744] shadow-xs transition hover:bg-[#f6ead0]"
              >
                <span>Ask {BRANDING.products.ai} →</span>
              </Link>
            </div>
          </div>

          {/* Floating Cream/White 4-Stat Metrics Bar */}
          <div className="mt-10 rounded-xl border border-[#e6dfd1] bg-[#fbf8f1]/95 px-5 py-5 shadow-md backdrop-blur-xs">
            <div className="grid grid-cols-2 gap-5 sm:grid-cols-4">
              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                  <UsersIcon className="h-5 w-5" />
                </span>
                <div>
                  <p className="font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
                    {analytics ? analytics.totals.candidates : total}
                  </p>
                  <p className="text-xs text-[#556070]">Politicians Tracked</p>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                  <DocumentIcon className="h-5 w-5" />
                </span>
                <div>
                  <p className="font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
                    {analytics ? analytics.totals.public_records : "—"}
                  </p>
                  <p className="text-xs text-[#556070]">Public Records</p>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                  <TrophyIcon className="h-5 w-5" />
                </span>
                <div>
                  <p className="font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
                    {analytics ? analytics.totals.elections : "—"}
                  </p>
                  <p className="text-xs text-[#556070]">Elections Indexed</p>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#fdf6e7] text-[#c8922d] border border-[#e7d5af]">
                  <ShieldCheckIcon className="h-5 w-5" />
                </span>
                <div>
                  <p className="font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
                    {analytics ? analytics.totals.sources : "—"}
                  </p>
                  <p className="text-xs text-[#556070]">Verified Sources</p>
                </div>
              </div>
            </div>
          </div>
        </div>
        </div>

        {/* Navy Motto Banner */}
        <div className="relative z-10 bg-[#0f2744] py-3 text-center">
          <p className="font-editorial text-sm tracking-wide text-[#f5efe3] sm:text-base">
            {BRANDING.motto}
          </p>
        </div>
      </section>

      <div className="mx-auto max-w-6xl space-y-10 px-4 sm:px-6">
        {/* Recently Viewed */}
        {recent.length > 0 && (
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-editorial text-xl font-semibold text-[#0f2744]">
                Recently Inspected Leaders
              </h2>
              <span className="font-mono text-[11px] text-[#556070]">Saved on device</span>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {recent.slice(0, 3).map((c) => (
                <Link
                  key={c.id}
                  href={`/candidates/${c.id}`}
                  className="flex items-center gap-3 rounded-xl border border-[#e6dfd1] bg-white p-3.5 transition hover:border-[#c8922d]"
                >
                  <CandidateAvatar
                    src={c.photograph_url}
                    name={c.full_name}
                    className="h-11 w-11 rounded-lg"
                    textClassName="text-base"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-[#0f2744]">{c.full_name}</p>
                    <p className="truncate text-xs text-[#556070]">
                      {c.party?.party_abbreviation || "IND"} •{" "}
                      {c.constituency?.constituency_name || c.state}
                    </p>
                  </div>
                </Link>
              ))}
            </div>
          </section>
        )}

        {/* Politician Directory */}
        <section id="directory" className="space-y-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <h2 className="font-editorial text-2xl font-bold text-[#0f2744] sm:text-3xl">
                Politician Directory
              </h2>
              <p className="text-xs text-[#556070] sm:text-sm">
                Search any Indian MP, MLA, or election candidate in English, Hindi, or Bengali.
                Missing leaders are discovered live from public records.
              </p>
            </div>
            <span className="font-mono text-xs text-[#556070] tabular-nums">
              {total} {total === 1 ? "profile" : "profiles"}
            </span>
          </div>

          <div className="rounded-xl border border-[#e6dfd1] bg-white p-4 shadow-xs space-y-3">
            <form onSubmit={handleSearch} className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <SearchIcon className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#64748b]" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search politician (e.g. Narendra Modi, Rahul Gandhi, Mamata Banerjee, BJP, Varanasi)..."
                  className="w-full rounded-lg border border-[#d9d0c0] bg-[#fbf8f1]/50 py-2.5 pr-3 pl-10 text-sm text-[#111827] placeholder:text-[#8b95a5] focus:border-[#0f2744] focus:bg-white focus:outline-none"
                />
              </div>
              <button
                type="submit"
                className="rounded-lg bg-[#0f2744] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#193961]"
              >
                Search Online &amp; Local
              </button>
            </form>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={stateFilter}
                onChange={(e) => setStateFilter(e.target.value)}
                aria-label="Filter by state"
                className="rounded-md border border-[#d9d0c0] bg-white px-3 py-1.5 text-xs text-[#111827]"
              >
                <option value="">All States / UTs</option>
                {STATES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <select
                value={electionType}
                onChange={(e) => setElectionType(e.target.value)}
                aria-label="Filter by election type"
                className="rounded-md border border-[#d9d0c0] bg-white px-3 py-1.5 text-xs text-[#111827]"
              >
                <option value="">All Election Types</option>
                <option value="Lok Sabha">Lok Sabha</option>
                <option value="Vidhan Sabha">Vidhan Sabha</option>
              </select>

              <select
                value={electionYear}
                onChange={(e) => setElectionYear(e.target.value)}
                aria-label="Filter by election year"
                className="rounded-md border border-[#d9d0c0] bg-white px-3 py-1.5 text-xs text-[#111827]"
              >
                <option value="">All Election Years</option>
                <option value="2025">2025</option>
                <option value="2024">2024</option>
                <option value="2020">2020</option>
                <option value="2019">2019</option>
              </select>

              {(query || stateFilter || electionType || electionYear) && (
                <button
                  type="button"
                  onClick={clearFilters}
                  className="px-2 py-1 text-xs font-medium text-[#c8922d] underline hover:text-[#0f2744]"
                >
                  Reset Filters
                </button>
              )}
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">
              {error} — Ensure the Flask API is running.
            </div>
          )}

          {loading ? (
            <div className="space-y-3">
              <p className="font-mono text-xs text-[#556070]">
                {query.trim().length >= 5
                  ? "Querying local database & live public civic records..."
                  : "Loading politician directory..."}
              </p>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className="h-32 animate-pulse rounded-xl bg-[#efe7d8]" />
                ))}
              </div>
            </div>
          ) : candidates.length === 0 ? (
            <div className="rounded-xl border border-[#e6dfd1] bg-white p-8 text-center text-sm text-[#556070]">
              No matching records found. Try another name or{" "}
              <Link href="/scan" className="font-semibold text-[#0f2744] underline">
                scan a campaign poster
              </Link>
              .
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {candidates.map((c) => (
                <Link
                  key={c.id}
                  href={`/candidates/${c.id}`}
                  className="group flex flex-col justify-between rounded-xl border border-[#e6dfd1] bg-white p-4 shadow-xs transition hover:border-[#c8922d]"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3.5">
                      <CandidateAvatar
                        src={c.photograph_url}
                        name={c.full_name}
                        className="h-14 w-14 rounded-lg"
                        textClassName="text-xl"
                      />

                      <div className="space-y-1">
                        <div className="flex items-center gap-1.5">
                          <h3 className="font-editorial text-lg font-bold text-[#0f2744] group-hover:text-[#c8922d]">
                            {c.full_name}
                          </h3>
                          {c.verification_status === "verified_official" && (
                            <VerifiedTickIcon className="h-4 w-4 text-[#2563eb]" />
                          )}
                        </div>
                        <p className="text-xs font-medium text-[#475569]">
                          {c.party
                            ? `${c.party.party_name} (${c.party.party_abbreviation})`
                            : "Independent"}
                        </p>
                        <p className="text-xs text-[#64748b]">
                          {c.constituency?.constituency_name || c.state}
                          {c.constituency?.constituency_name ? `, ${c.state}` : ""}
                          {c.latest_election_year ? ` • ${c.latest_election_year}` : ""}
                        </p>
                      </div>
                    </div>

                    <span className="shrink-0 rounded-full border border-[#e7d5af] bg-[#fdf6e7] px-2.5 py-0.5 font-mono text-[11px] font-medium text-[#0f2744]">
                      {c.candidate_type}
                    </span>
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-[#f2ead9] pt-3">
                    <VerificationBadge status={c.verification_status} />
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#0f2744]">
                      <span>View Profile</span>
                      <ArrowRightIcon className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
