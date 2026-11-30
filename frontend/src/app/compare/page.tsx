"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { compareCandidates, fetchCandidates, fetchConstituencies } from "@/lib/api";
import { CandidateReportCard, CandidateSummary, Constituency } from "@/lib/types";
import { ExternalLinkIcon, SwapIcon } from "@/components/Icons";
import CandidateAvatar from "@/components/CandidateAvatar";
import { BRANDING } from "@/lib/branding";

function CompareContent() {
  const searchParams = useSearchParams();
  const initialA = Number(searchParams.get("a") || 0);
  const initialB = Number(searchParams.get("b") || 0);

  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [selectedConstituency, setSelectedConstituency] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [candidates, setCandidates] = useState<CandidateSummary[]>([]);
  const [idA, setIdA] = useState<number>(initialA || 1);
  const [idB, setIdB] = useState<number>(initialB || 2);
  const [data, setData] = useState<{
    candidate_a: CandidateReportCard;
    candidate_b: CandidateReportCard;
    disclaimer: string;
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchConstituencies()
      .then((res) => setConstituencies(res.constituencies))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchCandidates({
        q: searchQuery.trim() || undefined,
        constituency_id: selectedConstituency ? Number(selectedConstituency) : undefined,
        per_page: 80,
      })
        .then((res) => {
          setCandidates(res.candidates);
          if (res.candidates.length >= 1 && !initialA && !searchQuery.trim()) setIdA(res.candidates[0].id);
          if (res.candidates.length >= 2 && !initialB && !searchQuery.trim()) setIdB(res.candidates[1].id);
        })
        .catch((err) => setError(err instanceof Error ? err.message : "Failed to load candidates"));
    }, 200);
    return () => clearTimeout(timer);
  }, [selectedConstituency, searchQuery, initialA, initialB]);

  useEffect(() => {
    if (!idA || !idB) return;
    setLoading(true);
    setError(null);
    compareCandidates(idA, idB)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Comparison failed"))
      .finally(() => setLoading(false));
  }, [idA, idB]);

  const a = data?.candidate_a;
  const b = data?.candidate_b;

  function calcWinRate(cand: CandidateReportCard): string {
    if (!cand.election_records.length) return "N/A";
    const won = cand.election_records.filter(
      (e) => (e.election_result || "").toLowerCase() === "won"
    ).length;
    return `${Math.round((won / cand.election_records.length) * 100)}%`;
  }

  const rows =
    a && b
      ? [
          {
            label: "Elections Contested",
            valA: a.election_records.length ? `${a.election_records.length}` : "Not recorded",
            valB: b.election_records.length ? `${b.election_records.length}` : "Not recorded",
          },
          {
            label: "Winning Rate",
            valA: calcWinRate(a),
            valB: calcWinRate(b),
          },
          {
            label: "Declared Assets",
            valA: a.latest_affidavit?.declared_assets || "Not verified",
            valB: b.latest_affidavit?.declared_assets || "Not verified",
          },
          {
            label: "Declared Liabilities",
            valA: a.latest_affidavit?.declared_liabilities || "Not verified",
            valB: b.latest_affidavit?.declared_liabilities || "Not verified",
          },
          {
            label: "Education",
            valA:
              a.latest_affidavit?.education ||
              a.education_records?.[0]?.institution ||
              "Not available",
            valB:
              b.latest_affidavit?.education ||
              b.education_records?.[0]?.institution ||
              "Not available",
          },
          {
            label: "Criminal Disclosures",
            valA: a.latest_affidavit
              ? `${a.latest_affidavit.criminal_case_summary.total_declared} (${a.latest_affidavit.criminal_case_summary.pending_count} pending)`
              : "Not verified",
            valB: b.latest_affidavit
              ? `${b.latest_affidavit.criminal_case_summary.total_declared} (${b.latest_affidavit.criminal_case_summary.pending_count} pending)`
              : "Not verified",
          },
          {
            label: "Parliamentary Attendance",
            valA:
              a.parliamentary_record?.attendance_percentage != null
                ? `${a.parliamentary_record.attendance_percentage}%`
                : "No record",
            valB:
              b.parliamentary_record?.attendance_percentage != null
                ? `${b.parliamentary_record.attendance_percentage}%`
                : "No record",
          },
        ]
      : [];

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6">
      <div className="space-y-1.5 text-center">
        <p className="font-mono text-[10px] font-semibold uppercase tracking-widest text-[#b78223]">
          {BRANDING.appName} • Side-by-Side Public Record Audit
        </p>
        <h1 className="font-editorial text-3xl font-bold text-[#0f2744] sm:text-4xl">
          {BRANDING.products.compare}
        </h1>
        <p className="text-sm text-[#475569]">
          Select leaders to neutrally compare affidavits, election history, and parliamentary performance.
        </p>
      </div>

      {/* Main Comparison Card */}
      <div className="rounded-2xl border border-[#e6dfd1] bg-white p-5 shadow-xs space-y-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#efe7d8] pb-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-[#556070]">Filter Leaders</span>
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search name, party, or state..."
              aria-label="Search politicians to compare"
              className="rounded-md border border-[#d5cbb9] bg-[#fbf8f1]/60 px-3 py-1.5 text-xs text-[#0f2744]"
            />
          </div>
          <select
            value={selectedConstituency}
            onChange={(e) => setSelectedConstituency(e.target.value)}
            aria-label="Filter by constituency"
            className="rounded-md border border-[#d5cbb9] bg-white px-3 py-1.5 text-xs text-[#0f2744]"
          >
            <option value="">All Constituencies</option>
            {constituencies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.constituency_name} ({c.state})
              </option>
            ))}
          </select>
        </div>

        {/* Side-by-Side Selectors with Swap Button */}
        <div className="flex flex-col items-center gap-3 sm:flex-row">
          <select
            value={idA}
            onChange={(e) => setIdA(Number(e.target.value))}
            aria-label="Candidate A"
            className="w-full flex-1 rounded-lg border border-[#d5cbb9] bg-[#fbf8f1]/60 px-3 py-2.5 text-sm font-medium text-[#0f2744]"
          >
            {candidates.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name} ({c.party?.party_abbreviation || "IND"})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => {
              const prevA = idA;
              setIdA(idB);
              setIdB(prevA);
            }}
            title="Swap candidates"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#d5cbb9] bg-white text-[#0f2744] hover:bg-[#f5efe3]"
          >
            <SwapIcon className="h-4 w-4" />
          </button>

          <select
            value={idB}
            onChange={(e) => setIdB(Number(e.target.value))}
            aria-label="Candidate B"
            className="w-full flex-1 rounded-lg border border-[#d5cbb9] bg-[#fbf8f1]/60 px-3 py-2.5 text-sm font-medium text-[#0f2744]"
          >
            {candidates.map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name} ({c.party?.party_abbreviation || "IND"})
              </option>
            ))}
          </select>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
            {error}
          </div>
        )}

        {loading && <div className="h-64 animate-pulse rounded-xl bg-[#efe7d8]" />}

        {a && b && !loading && (
          <div className="space-y-5">
            {/* Portrait Comparison Cards */}
            <div className="grid grid-cols-2 gap-4">
              {[
                { cand: a, dot: "bg-[#c8922d]" },
                { cand: b, dot: "bg-[#2563eb]" },
              ].map(({ cand, dot }) => (
                <Link
                  key={cand.id}
                  href={`/candidates/${cand.id}`}
                  className="group flex flex-col items-center rounded-xl border border-[#e6dfd1] bg-[#fbf8f1] p-4 text-center transition hover:border-[#c8922d]"
                >
                  <CandidateAvatar
                    src={cand.photograph_url}
                    name={cand.full_name}
                    className="h-28 w-28 rounded-xl border border-[#e7d5af] sm:h-36 sm:w-36"
                    textClassName="text-4xl"
                  />
                  <h2 className="font-editorial mt-3 text-lg font-bold text-[#0f2744] group-hover:text-[#c8922d]">
                    {cand.full_name}
                  </h2>
                  <div className="mt-1 inline-flex items-center gap-1.5 text-xs font-semibold text-[#475569]">
                    <span className={`h-2 w-2 rounded-full ${dot}`} />
                    <span>{cand.party?.party_abbreviation || "IND"}</span>
                    <span>•</span>
                    <span>{cand.constituency?.constituency_name || cand.state}</span>
                  </div>
                </Link>
              ))}
            </div>

            {/* Fact Ledger Rows */}
            <div className="divide-y divide-[#efe7d8] rounded-xl border border-[#e6dfd1]">
              {rows.map((r) => (
                <div key={r.label} className="grid grid-cols-3 items-center px-4 py-3 text-xs sm:text-sm">
                  <span className="font-medium text-[#556070]">{r.label}</span>
                  <span className="text-center font-mono font-semibold text-[#0f2744] tabular-nums">
                    {r.valA}
                  </span>
                  <span className="text-center font-mono font-semibold text-[#0f2744] tabular-nums">
                    {r.valB}
                  </span>
                </div>
              ))}
              <div className="grid grid-cols-3 items-start px-4 py-3 text-xs">
                <span className="font-medium text-[#556070]">Sources</span>
                <div className="space-y-1 text-center">
                  {a.sources.slice(0, 2).map((s) => (
                    <a
                      key={s.id}
                      href={s.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[#0f2744] underline"
                    >
                      <span>{s.source_name.split("(")[0].trim()}</span>
                      <ExternalLinkIcon className="h-3 w-3" />
                    </a>
                  ))}
                </div>
                <div className="space-y-1 text-center">
                  {b.sources.slice(0, 2).map((s) => (
                    <a
                      key={s.id}
                      href={s.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[#0f2744] underline"
                    >
                      <span>{s.source_name.split("(")[0].trim()}</span>
                      <ExternalLinkIcon className="h-3 w-3" />
                    </a>
                  ))}
                </div>
              </div>
            </div>

            <p className="text-center text-[11px] text-[#64748b]">{data?.disclaimer}</p>
            <div className="flex justify-center pt-1">
              <Link
                href={`/chat?candidate_id=${a.id}&compare_id=${b.id}`}
                className="rounded-lg border border-[#c8922d] bg-[#fdf6e7] px-4 py-2 text-xs font-semibold text-[#0f2744] hover:bg-[#f6ead0]"
              >
                Ask {BRANDING.products.ai} to Analyze {a.full_name} vs {b.full_name} →
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ComparePage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-4xl p-8"><div className="h-72 animate-pulse rounded-xl bg-[#efe7d8]" /></div>}>
      <CompareContent />
    </Suspense>
  );
}
