"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { fetchCandidate, fetchCandidatePromises } from "@/lib/api";
import {
  CandidateReportCard,
  CandidateSummary,
  PromiseIntelligenceResponse,
} from "@/lib/types";
import VerificationBadge from "@/components/VerificationBadge";
import CandidateAvatar from "@/components/CandidateAvatar";
import NetraChatWorkspace from "@/components/NetraChatWorkspace";
import { BRANDING } from "@/lib/branding";
import {
  DocumentIcon,
  ExternalLinkIcon,
  GavelIcon,
  ScaleIcon,
  TrophyIcon,
  UsersIcon,
  VerifiedTickIcon,
} from "@/components/Icons";

type ProfileTab =
  | "overview"
  | "ai"
  | "journey"
  | "performance"
  | "promises"
  | "records"
  | "sources";

export default function CandidateReportCardPage() {
  const params = useParams<{ id: string }>();
  const [candidate, setCandidate] = useState<CandidateReportCard | null>(null);
  const [promisesData, setPromisesData] = useState<PromiseIntelligenceResponse | null>(null);
  const [tab, setTab] = useState<ProfileTab>("overview");
  const [expandBio, setExpandBio] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const id = Number(params.id);
    if (!id) return;
    setLoading(true);
    fetchCandidate(id)
      .then((res) => {
        setCandidate(res.candidate);
        fetchCandidatePromises(id)
          .then(setPromisesData)
          .catch(() => {
            setPromisesData({
              candidate_id: id,
              repeated_promises: [],
              candidate_promises: [],
              manifesto_commitments: [],
              common_constituency_promises: {
                constituency: res.candidate.constituency,
                total_candidates: 0,
                common_themes: [],
              },
              timeline: [],
            });
          });
        try {
          const raw = localStorage.getItem("recent_candidates");
          const list: CandidateSummary[] = raw ? JSON.parse(raw) : [];
          const filtered = list.filter((item) => item.id !== res.candidate.id);
          const summary: CandidateSummary = {
            id: res.candidate.id,
            full_name: res.candidate.full_name,
            party: res.candidate.party,
            constituency: res.candidate.constituency,
            state: res.candidate.state,
            candidate_type: res.candidate.candidate_type,
            photograph_url: res.candidate.photograph_url,
            verification_status: res.candidate.verification_status,
            latest_election_year: res.candidate.latest_election_year,
            updated_at: res.candidate.updated_at,
          };
          localStorage.setItem(
            "recent_candidates",
            JSON.stringify([summary, ...filtered].slice(0, 6))
          );
        } catch {
          // ignore storage errors
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load profile"))
      .finally(() => setLoading(false));
  }, [params.id]);

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <div className="h-72 animate-pulse rounded-xl bg-[#efe7d8]" />
      </div>
    );
  }

  if (error || !candidate) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-900">
          {error || "Candidate not found."}
        </div>
      </div>
    );
  }

  const aff = candidate.latest_affidavit;
  const parl = candidate.parliamentary_record;
  const elections = [...candidate.election_records].sort(
    (a, b) => (a.election_year || 0) - (b.election_year || 0)
  );
  const wonCount = elections.filter((e) => (e.election_result || "").toLowerCase() === "won").length;
  const winRate = elections.length > 0 ? Math.round((wonCount / elections.length) * 100) : null;

  const journeyItems = [
    ...elections.map((er) => ({
      year: String(er.election_year || "—"),
      text: `${er.election_result || "Contested"} ${er.election_type || ""} election from ${
        er.constituency_name || candidate.state
      }${er.vote_percentage != null ? ` (${er.vote_percentage}% vote share)` : ""}`,
    })),
    ...(candidate.previous_offices
      ? candidate.previous_offices
          .split(",")
          .slice(0, 3)
          .map((office) => ({
            year: "Office",
            text: office.trim(),
          }))
      : []),
  ];

  const bioText = candidate.biography || "No public biography recorded yet.";
  const bioTruncated = !expandBio && bioText.length > 210 ? `${bioText.slice(0, 210)}...` : bioText;

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link href="/#directory" className="text-xs font-medium text-[#556070] hover:text-[#0f2744]">
          ← Back to {BRANDING.appName} Directory
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setTab("ai")}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#c8922d] bg-[#fdf6e7] px-3.5 py-2 text-xs font-semibold text-[#0f2744] hover:bg-[#f6ead0]"
          >
            <span>Ask {BRANDING.products.ai}</span>
          </button>
          <Link
            href={`/chat?candidate_id=${candidate.id}`}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#d5cbb9] bg-white px-3 py-2 text-xs font-semibold text-[#0f2744] hover:bg-[#fbf8f1]"
          >
            <span>Full AI Workspace ↗</span>
          </Link>
          <Link
            href={`/compare?a=${candidate.id}`}
            className="inline-flex items-center gap-1.5 rounded-md bg-[#0f2744] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#193961]"
          >
            <ScaleIcon className="h-3.5 w-3.5" />
            <span>{BRANDING.products.compare}</span>
          </Link>
        </div>
      </div>

      {/* Profile Header Card */}
      <section className="rounded-2xl border border-[#e6dfd1] bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-start">
          <CandidateAvatar
            src={candidate.photograph_url}
            name={candidate.full_name}
            className="h-36 w-36 rounded-xl border-2 border-[#e7d5af] shadow-xs"
            textClassName="text-5xl"
          />

          <div className="flex-1 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="font-editorial text-3xl font-bold text-[#0f2744] sm:text-4xl">
                    {candidate.full_name}
                  </h1>
                  {candidate.verification_status === "verified_official" && (
                    <VerifiedTickIcon className="h-6 w-6 text-[#2563eb]" />
                  )}
                </div>
                <p className="mt-0.5 text-sm text-[#475569]">
                  {candidate.candidate_type === "MP"
                    ? "Member of Parliament"
                    : candidate.candidate_type === "MLA"
                    ? "Member of Legislative Assembly"
                    : "Election Candidate"}{" "}
                  • {candidate.state}
                </p>
              </div>
              <VerificationBadge status={candidate.verification_status} />
            </div>

            {/* Gold/Cream Pill Badges */}
            <div className="flex flex-wrap gap-2">
              {candidate.party && (
                <span className="rounded-full border border-[#e7d5af] bg-[#fdf6e7] px-3 py-1 text-xs font-semibold text-[#0f2744]">
                  {candidate.party.party_abbreviation}
                </span>
              )}
              {candidate.constituency && (
                <span className="rounded-full border border-[#e6dfd1] bg-[#f5efe3] px-3 py-1 text-xs font-medium text-[#334155]">
                  {candidate.constituency.constituency_name}
                </span>
              )}
              <span className="rounded-full border border-[#e6dfd1] bg-[#f5efe3] px-3 py-1 text-xs font-medium text-[#334155]">
                {candidate.candidate_type}
              </span>
            </div>

            {/* Profile Navigation Tabs */}
            <div className="flex flex-wrap gap-1 border-t border-[#efe7d8] pt-3">
              {(
                [
                  ["overview", `${BRANDING.products.reportCard}`],
                  ["ai", `Ask ${BRANDING.products.ai}`],
                  ["promises", BRANDING.products.promiseIntelligence],
                  ["journey", "Political Journey"],
                  ["performance", "Election Performance"],
                  ["records", "Public Records"],
                  ["sources", "Sources"],
                ] as [ProfileTab, string][]
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTab(key)}
                  className={`border-b-2 px-3 py-1.5 text-xs font-semibold transition ${
                    tab === key
                      ? "border-[#0f2744] text-[#0f2744]"
                      : "border-transparent text-[#64748b] hover:text-[#0f2744]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Embedded Netra AI Tab */}
      {tab === "ai" && (
        <section>
          <NetraChatWorkspace initialCandidateId={candidate.id} embedded />
        </section>
      )}

      {/* 4-Card KPI Strip */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl border border-[#e6dfd1] bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-[#556070]">
            <UsersIcon className="h-4 w-4 text-[#c8922d]" />
            <span>Elections Contested</span>
          </div>
          <p className="mt-2 font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
            {elections.length || "—"}
          </p>
        </div>

        <div className="rounded-xl border border-[#e6dfd1] bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-[#556070]">
            <TrophyIcon className="h-4 w-4 text-[#c8922d]" />
            <span>Winning Rate</span>
          </div>
          <p className="mt-2 font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
            {winRate != null ? `${winRate}%` : "N/A"}
          </p>
        </div>

        <div className="rounded-xl border border-[#e6dfd1] bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-[#556070]">
            <DocumentIcon className="h-4 w-4 text-[#c8922d]" />
            <span>Declared Assets</span>
          </div>
          <p className="mt-2 font-editorial text-xl font-bold text-[#0f2744] tabular-nums">
            {aff?.declared_assets || "Not verified"}
          </p>
        </div>

        <div className="rounded-xl border border-[#e6dfd1] bg-white p-4">
          <div className="flex items-center gap-2 text-xs text-[#556070]">
            <GavelIcon className="h-4 w-4 text-[#c8922d]" />
            <span>Criminal Cases</span>
          </div>
          <p className="mt-2 font-editorial text-2xl font-bold text-[#0f2744] tabular-nums">
            {aff ? aff.criminal_case_summary.total_declared : "N/A"}
          </p>
        </div>
      </section>

      {/* Main 3-Column Overview Layout */}
      {(tab === "overview" || tab === "journey" || tab === "performance") && (
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* About Card */}
          <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 lg:col-span-4 space-y-3">
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">About</h2>
            <p className="text-sm leading-relaxed text-[#475569]">{bioTruncated}</p>
            {bioText.length > 210 && (
              <button
                type="button"
                onClick={() => setExpandBio((v) => !v)}
                className="text-xs font-semibold text-[#c8922d] hover:underline"
              >
                {expandBio ? "Show Less" : "Read More →"}
              </button>
            )}
          </div>

          {/* Political Journey Timeline */}
          <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 lg:col-span-4 space-y-4">
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">Political Journey</h2>
            {journeyItems.length === 0 ? (
              <p className="text-xs text-[#64748b]">No verified timeline entries recorded yet.</p>
            ) : (
              <ol className="relative ml-2 border-l-2 border-[#e7d5af] pl-4 space-y-4">
                {journeyItems.slice(0, 5).map((item, i) => (
                  <li key={i} className="relative">
                    <span className="absolute -left-[22px] top-1 h-2.5 w-2.5 rounded-full bg-[#c8922d]" />
                    <div className="flex items-baseline gap-2.5">
                      <span className="font-mono text-xs font-semibold text-[#0f2744]">
                        {item.year}
                      </span>
                      <span className="text-xs leading-relaxed text-[#334155]">{item.text}</span>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </div>

          {/* Election Performance Bar Chart */}
          <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 lg:col-span-4 space-y-4">
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
              Election Performance
            </h2>
            {elections.length === 0 ? (
              <p className="text-xs text-[#64748b]">
                No election vote share data available in verified local records yet.
              </p>
            ) : (
              <div className="flex h-44 items-end justify-around gap-3 border-b border-[#e6dfd1] pt-6 pb-2">
                {elections.map((er) => {
                  const pct = Math.min(100, Math.max(8, er.vote_percentage || 0));
                  return (
                    <div key={er.id} className="flex flex-1 flex-col items-center gap-1.5">
                      <span className="font-mono text-[11px] font-semibold text-[#0f2744]">
                        {er.vote_percentage != null ? `${er.vote_percentage}%` : "—"}
                      </span>
                      <div
                        className="w-full max-w-[44px] rounded-t-md bg-[#0f2744] transition-all"
                        style={{ height: `${Math.max(24, Math.round(pct * 1.4))}px` }}
                        title={`${er.election_year}: ${er.election_result || ""}`}
                      />
                      <span className="font-mono text-[11px] text-[#556070]">
                        {er.election_year}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      )}

      {/* Detailed Public & Affidavit Records */}
      {(tab === "overview" || tab === "records") && (
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-3">
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
              Education, Profession &amp; Assets
            </h2>
            {aff ? (
              <div className="space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-lg bg-[#fbf8f1] p-3">
                    <span className="block text-[#556070]">Education</span>
                    <span className="mt-0.5 block font-semibold text-[#0f2744]">
                      {aff.education || "Not declared"}
                    </span>
                    {aff.education_institution && (
                      <span className="text-[11px] text-[#64748b]">
                        {aff.education_institution}
                      </span>
                    )}
                  </div>
                  <div className="rounded-lg bg-[#fbf8f1] p-3">
                    <span className="block text-[#556070]">Profession</span>
                    <span className="mt-0.5 block font-semibold text-[#0f2744]">
                      {aff.profession || "Not declared"}
                    </span>
                  </div>
                  <div className="rounded-lg bg-[#fbf8f1] p-3">
                    <span className="block text-[#556070]">Movable / Immovable</span>
                    <span className="mt-0.5 block font-mono font-semibold text-[#0f2744]">
                      {aff.movable_assets || "N/A"} / {aff.immovable_assets || "N/A"}
                    </span>
                  </div>
                  <div className="rounded-lg bg-[#fbf8f1] p-3">
                    <span className="block text-[#556070]">Liabilities ({aff.declaration_year})</span>
                    <span className="mt-0.5 block font-mono font-semibold text-[#0f2744]">
                      {aff.declared_liabilities || "N/A"}
                    </span>
                  </div>
                </div>
              </div>
            ) : candidate.education_records && candidate.education_records.length > 0 ? (
              <div className="space-y-2 text-xs text-[#334155]">
                <p className="font-semibold text-[#0f2744]">Documented Public Institutions:</p>
                {candidate.education_records.map((edu) => (
                  <p key={edu.id}>{edu.institution || edu.qualification}</p>
                ))}
                <p className="text-[#64748b]">
                  Sworn ECI Form 26 asset/liability affidavit has not been imported for this leader yet.
                </p>
              </div>
            ) : (
              <p className="text-xs text-[#64748b]">
                Sworn ECI Form 26 financial affidavit not available in verified sources yet.
              </p>
            )}
          </div>

          <div className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-3">
            <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
              Criminal Disclosures &amp; Parliamentary Record
            </h2>

            {aff ? (
              <div className="space-y-2 text-xs">
                <p className="rounded bg-[#fdf6e7] p-2.5 text-[#556070]">
                  Pending cases are allegations, not convictions. Total declared:{" "}
                  <strong className="text-[#0f2744]">
                    {aff.criminal_case_summary.total_declared}
                  </strong>{" "}
                  (Pending: {aff.criminal_case_summary.pending_count}, Convicted:{" "}
                  {aff.criminal_case_summary.convicted_count}).
                </p>
                {aff.declared_criminal_cases.map((c, idx) => (
                  <div key={idx} className="rounded border border-[#e6dfd1] p-2.5">
                    <span className="font-semibold text-[#0f2744]">
                      {c.category} {c.case_number ? `(${c.case_number})` : ""}
                    </span>
                    <span className="ml-2 rounded bg-[#f5efe3] px-1.5 py-0.5 font-mono text-[10px]">
                      {c.convicted ? "Convicted" : c.status || "Pending"}
                    </span>
                    {c.details && <p className="mt-1 text-[#64748b]">{c.details}</p>}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[#64748b]">
                Affidavit criminal disclosure unavailable in local database yet.
              </p>
            )}

            <div className="border-t border-[#efe7d8] pt-3 text-xs">
              <strong className="text-[#0f2744]">Parliamentary Performance: </strong>
              {parl ? (
                <span className="font-mono text-[#334155]">
                  Questions: {parl.questions_asked ?? "N/A"} • Attendance:{" "}
                  {parl.attendance_percentage ?? "N/A"}% • Debates:{" "}
                  {parl.debates_participated ?? "N/A"}
                </span>
              ) : (
                <span className="text-[#64748b]">No parliamentary record available.</span>
              )}
            </div>
          </div>
        </section>
      )}

      {/* PROMISES & COMMITMENTS Intelligence Section */}
      {(tab === "overview" || tab === "promises") && (
        <section className="space-y-5 rounded-xl border border-[#e6dfd1] bg-white p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#efe7d8] pb-3">
            <div>
              <span className="font-mono text-[10px] font-semibold uppercase tracking-widest text-[#c8922d]">
                {BRANDING.products.promiseIntelligence}
              </span>
              <h2 className="font-editorial text-2xl font-bold text-[#0f2744]">
                Promises &amp; Commitments
              </h2>
            </div>
            <span className="font-mono text-xs text-[#556070]">
              {promisesData
                ? `${promisesData.candidate_promises.length} candidate statements • ${promisesData.manifesto_commitments.length} manifesto items`
                : "Researching public speeches & news..."}
            </span>
          </div>

          {!promisesData ? (
            <div className="h-28 animate-pulse rounded-lg bg-[#f5efe3]" />
          ) : (
            <div className="space-y-6">
              {/* Most Repeated Promises (Level A) */}
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-[#0f2744]">Most Repeated Promises</h3>
                {promisesData.repeated_promises.length === 0 ? (
                  <p className="text-xs text-[#64748b]">
                    No verified repeated promise statements extracted yet for this candidate.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {promisesData.repeated_promises.map((theme) => (
                      <div
                        key={theme.theme_id}
                        className="rounded-xl border border-[#e6dfd1] bg-[#fbf8f1] p-4 space-y-2.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <span className="rounded border border-[#e7d5af] bg-[#fdf6e7] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#c8922d]">
                              {theme.category}
                            </span>
                            <h4 className="font-editorial mt-1 text-base font-bold text-[#0f2744]">
                              {theme.theme_name}
                            </h4>
                          </div>
                          <span
                            className="font-mono text-[11px] font-semibold text-[#0f2744]"
                            title={theme.rank_breakdown?.formula || "Frequency rank"}
                          >
                            Score {theme.rank_score}
                          </span>
                        </div>
                        <p className="text-xs text-[#334155]">
                          Mentioned in{" "}
                          <strong className="text-[#0f2744]">
                            {theme.verified_mention_count} verified statement(s)
                          </strong>{" "}
                          across{" "}
                          <strong className="text-[#0f2744]">
                            {theme.independent_source_count} independent source(s)
                          </strong>
                          .
                        </p>
                        {(theme.first_mentioned_at || theme.last_mentioned_at) && (
                          <p className="font-mono text-[10px] text-[#64748b]">
                            First: {theme.first_mentioned_at || "—"} • Latest:{" "}
                            {theme.last_mentioned_at || "—"}
                          </p>
                        )}
                        <div className="flex flex-wrap gap-2 pt-1">
                          {theme.sources.slice(0, 3).map((s) => (
                            <a
                              key={s.id}
                              href={s.source_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 rounded border border-[#d5cbb9] bg-white px-2 py-0.5 text-[11px] font-medium text-[#0f2744] hover:border-[#c8922d]"
                            >
                              <span>{s.source_name}</span>
                              {s.timestamp_in_video && (
                                <span className="font-mono text-[10px] text-[#c8922d]">
                                  @{s.timestamp_in_video}
                                </span>
                              )}
                              <ExternalLinkIcon className="h-2.5 w-2.5" />
                            </a>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Common Constituency Promises (Level B) */}
              {promisesData.common_constituency_promises.common_themes.length > 0 && (
                <div className="space-y-2.5 rounded-xl border border-[#e6dfd1] bg-[#f5efe3]/50 p-4">
                  <h3 className="text-sm font-bold text-[#0f2744]">
                    Common Constituency Promises (
                    {promisesData.common_constituency_promises.constituency?.constituency_name})
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    {promisesData.common_constituency_promises.common_themes.map((ct) => (
                      <div
                        key={ct.theme_id}
                        className="rounded-lg border border-[#e6dfd1] bg-white px-3 py-2 text-xs"
                      >
                        <strong className="text-[#0f2744]">{ct.theme_name}</strong>
                        <span className="ml-2 font-mono text-[11px] text-[#c8922d]">
                          {ct.candidate_count}/{ct.total_candidates} candidates
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Candidate Statements vs Party Manifesto Commitments */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="space-y-2.5">
                  <h3 className="text-sm font-bold text-[#0f2744]">
                    Individual Candidate Promises ({promisesData.candidate_promises.length})
                  </h3>
                  {promisesData.candidate_promises.length === 0 ? (
                    <p className="text-xs text-[#64748b]">No individual speech/news promises recorded.</p>
                  ) : (
                    <div className="space-y-2">
                      {promisesData.candidate_promises.slice(0, 6).map((p) => (
                        <div key={p.id} className="rounded-lg border border-[#e6dfd1] p-3 text-xs space-y-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-[10px] font-semibold uppercase text-[#c8922d]">
                              {p.promise_category}
                              {p.numerical_commitment ? ` • ${p.numerical_commitment}` : ""}
                            </span>
                            <span className="rounded bg-[#f5efe3] px-2 py-0.5 font-mono text-[10px] text-[#0f2744]">
                              {p.fulfillment_status.replace(/_/g, " ")}
                            </span>
                          </div>
                          <p className="font-medium text-[#111827]">{p.promise_text}</p>
                          {p.sources[0] && (
                            <a
                              href={p.sources[0].source_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[11px] text-[#0f2744] underline"
                            >
                              <span>
                                {p.sources[0].source_name}
                                {p.promise_date ? ` (${p.promise_date})` : ""}
                              </span>
                              <ExternalLinkIcon className="h-3 w-3" />
                            </a>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2.5">
                  <h3 className="text-sm font-bold text-[#0f2744]">
                    Manifesto Commitments ({promisesData.manifesto_commitments.length})
                  </h3>
                  {promisesData.manifesto_commitments.length === 0 ? (
                    <p className="text-xs text-[#64748b]">
                      No party manifesto commitments ingested separately yet.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {promisesData.manifesto_commitments.slice(0, 6).map((p) => (
                        <div key={p.id} className="rounded-lg border border-[#e6dfd1] bg-[#fbf8f1] p-3 text-xs space-y-1">
                          <div className="flex justify-between">
                            <span className="font-mono text-[10px] font-semibold uppercase text-[#0f2744]">
                              {p.promise_category}
                            </span>
                            {p.sources[0]?.page_number && (
                              <span className="font-mono text-[10px] text-[#556070]">
                                Page {p.sources[0].page_number}
                              </span>
                            )}
                          </div>
                          <p className="text-[#111827]">{p.promise_text}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Sources */}
      {(tab === "overview" || tab === "sources") && (
        <section className="rounded-xl border border-[#e6dfd1] bg-white p-5 space-y-3">
          <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
            Verified Sources &amp; Provenance
          </h2>
          <div className="flex flex-wrap gap-3">
            {candidate.sources.map((s) => (
              <a
                key={s.id}
                href={s.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#e6dfd1] bg-[#fbf8f1] px-3 py-2 text-xs font-semibold text-[#0f2744] hover:border-[#c8922d]"
              >
                <span>{s.source_name}</span>
                <ExternalLinkIcon className="h-3.5 w-3.5 text-[#c8922d]" />
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
