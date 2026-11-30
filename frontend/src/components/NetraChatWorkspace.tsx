"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  clearChatSession,
  fetchCandidate,
  fetchCandidates,
  fetchChatSession,
  fetchChatSuggestions,
  inspectChatSource,
  sendChatMessage,
} from "@/lib/api";
import { BRANDING } from "@/lib/branding";
import {
  CandidateSummary,
  ChatLanguage,
  NetraChatMessage,
  NetraCitation,
  NetraSourceInspection,
} from "@/lib/types";
import CandidateAvatar from "./CandidateAvatar";
import VerificationBadge from "./VerificationBadge";
import {
  ExternalLinkIcon,
  ScaleIcon,
  SearchIcon,
  ShieldCheckIcon,
} from "./Icons";
import { NetraLogo } from "./NetraLogo";

interface NetraChatWorkspaceProps {
  initialCandidateId?: number | null;
  initialCompareIds?: number[];
  initialPrompt?: string;
  embedded?: boolean;
}

const LANG_OPTIONS: { code: ChatLanguage; label: string; placeholder: string }[] = [
  {
    code: "en",
    label: "English",
    placeholder: "Ask about assets, criminal cases, promises, election history, or local issues...",
  },
  {
    code: "hi",
    label: "हिन्दी",
    placeholder: "संपत्ति, आपराधिक मामले, वादे, चुनावी इतिहास या क्षेत्रीय मुद्दों के बारे में पूछें...",
  },
  {
    code: "bn",
    label: "বাংলা",
    placeholder: "সম্পত্তি, ফৌজদারি মামলা, প্রতিশ্রুতি, নির্বাচনী ইতিহাস বা স্থানীয় সমস্যা সম্পর্কে জিজ্ঞাসা করুন...",
  },
];

const LOADING_STEPS = [
  "Retrieving verified candidate affidavits & election history...",
  "Running semantic similarity search across promises & transcripts...",
  "Checking fulfillment evidence & assembling source citations...",
];

export default function NetraChatWorkspace({
  initialCandidateId = null,
  initialCompareIds = [],
  initialPrompt = "",
  embedded = false,
}: NetraChatWorkspaceProps) {
  const [primaryCandidate, setPrimaryCandidate] = useState<CandidateSummary | null>(null);
  const [compareList, setCompareList] = useState<CandidateSummary[]>([]);
  const [language, setLanguage] = useState<ChatLanguage>("en");
  const [consentToStore, setConsentToStore] = useState(false);
  const [sessionToken, setSessionToken] = useState<string>("");

  const [messages, setMessages] = useState<NetraChatMessage[]>([]);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [inputQuery, setInputQuery] = useState(initialPrompt);
  const [researching, setResearching] = useState(false);
  const [loadingStepIdx, setLoadingStepIdx] = useState(0);
  const [error, setError] = useState<string | null>(null);

  // Leader & comparison search pickers
  const [showLeaderPicker, setShowLeaderPicker] = useState(false);
  const [pickerTarget, setPickerTarget] = useState<"primary" | "compare">("primary");
  const [searchTerm, setSearchTerm] = useState("");
  const [searchResults, setSearchResults] = useState<CandidateSummary[]>([]);
  const [featuredLeaders, setFeaturedLeaders] = useState<CandidateSummary[]>([]);
  const [searchingCands, setSearchingCands] = useState(false);

  // Source inspection drawer/modal
  const [inspectedCite, setInspectedCite] = useState<NetraCitation | null>(null);
  const [inspectionData, setInspectionData] = useState<NetraSourceInspection | null>(null);
  const [inspectLoading, setInspectLoading] = useState(false);

  // Load initial primary & comparison candidates + restore consented session
  useEffect(() => {
    try {
      const savedTok = localStorage.getItem("netra_ai_session_token") || "";
      const savedConsent = localStorage.getItem("netra_ai_consent") === "true";
      if (savedTok) {
        setSessionToken(savedTok);
        if (savedConsent) {
          setConsentToStore(true);
          fetchChatSession(savedTok)
            .then((res) => {
              if (!initialCandidateId && res.messages.length > 0) {
                setMessages(res.messages);
              }
            })
            .catch(() => {});
        }
      }
    } catch {
      // ignore storage access issues
    }
  }, [initialCandidateId]);

  useEffect(() => {
    if (!initialCandidateId) return;
    fetchCandidate(initialCandidateId)
      .then((res) => {
        const c = res.candidate;
        setPrimaryCandidate({
          id: c.id,
          full_name: c.full_name,
          party: c.party,
          constituency: c.constituency,
          state: c.state,
          candidate_type: c.candidate_type,
          role_category: c.role_category,
          house: c.house,
          is_current: c.is_current,
          photograph_url: c.photograph_url,
          verification_status: c.verification_status,
          latest_election_year: c.latest_election_year,
          updated_at: c.updated_at,
        });
      })
      .catch(() => {});
  }, [initialCandidateId]);

  useEffect(() => {
    if (!initialCompareIds.length) return;
    Promise.all(initialCompareIds.slice(0, 2).map((cid) => fetchCandidate(cid).catch(() => null)))
      .then((results) => {
        const valid: CandidateSummary[] = [];
        for (const r of results) {
          if (r?.candidate) {
            const c = r.candidate;
            valid.push({
              id: c.id,
              full_name: c.full_name,
              party: c.party,
              constituency: c.constituency,
              state: c.state,
              candidate_type: c.candidate_type,
              photograph_url: c.photograph_url,
              verification_status: c.verification_status,
              latest_election_year: c.latest_election_year,
              updated_at: c.updated_at,
            });
          }
        }
        if (valid.length) setCompareList(valid);
      });
  }, [initialCompareIds]);

  const refreshSuggestions = useCallback(
    (candId?: number | null, lang: ChatLanguage = language) => {
      fetchChatSuggestions({
        candidate_id: candId || undefined,
        lang,
      })
        .then((res) => setSuggestions(res.suggested_questions || []))
        .catch(() => {});
    },
    [language]
  );

  useEffect(() => {
    refreshSuggestions(primaryCandidate?.id, language);
  }, [primaryCandidate?.id, language, refreshSuggestions]);

  useEffect(() => {
    if (primaryCandidate) return;
    fetchCandidates({ per_page: 8 })
      .then((res) => setFeaturedLeaders(res.candidates || []))
      .catch(() => {});
  }, [primaryCandidate]);

  useEffect(() => {
    if (!researching) return;
    const iv = setInterval(() => {
      setLoadingStepIdx((prev) => (prev + 1) % LOADING_STEPS.length);
    }, 1100);
    return () => clearInterval(iv);
  }, [researching]);

  useEffect(() => {
    if (!showLeaderPicker) return;
    const t = setTimeout(() => {
      setSearchingCands(true);
      fetchCandidates({ q: searchTerm.trim() || undefined, per_page: 20 })
        .then((res) => setSearchResults(res.candidates))
        .catch(() => setSearchResults([]))
        .finally(() => setSearchingCands(false));
    }, 220);
    return () => clearTimeout(t);
  }, [searchTerm, showLeaderPicker]);

  async function handleAsk(questionText?: string) {
    const q = (questionText ?? inputQuery).trim();
    if (!q || researching) return;
    setError(null);
    if (!questionText) setInputQuery("");

    const userMsg: NetraChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: q,
      language,
      citations: [],
    };
    setMessages((prev) => [...prev, userMsg]);
    setResearching(true);
    setLoadingStepIdx(0);

    try {
      const res = await sendChatMessage({
        query: q,
        candidate_id: primaryCandidate?.id || null,
        compare_candidate_ids: compareList.map((c) => c.id),
        language,
        session_token: sessionToken || undefined,
        consent_to_store: consentToStore,
      });

      if (res.session_token) {
        setSessionToken(res.session_token);
        try {
          localStorage.setItem("netra_ai_session_token", res.session_token);
          localStorage.setItem("netra_ai_consent", consentToStore ? "true" : "false");
        } catch {
          // ignore
        }
      }

      if (res.primary_candidate && !primaryCandidate) {
        setPrimaryCandidate(res.primary_candidate);
      }
      if (res.suggested_questions?.length) {
        setSuggestions(res.suggested_questions);
      }

      const aiMsg: NetraChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: res.answer,
        language: res.language,
        intent: res.intents?.join(", "),
        citations: res.citations || [],
        research_breakdown: res.research_breakdown,
      };
      setMessages((prev) => [...prev, aiMsg]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Netra AI research request failed");
    } finally {
      setResearching(false);
    }
  }

  async function handleClearConversation() {
    setMessages([]);
    setError(null);
    if (sessionToken) {
      try {
        await clearChatSession(sessionToken);
      } catch {
        // ignore network errors during clear
      }
    }
  }

  async function handleInspectCitation(cite: NetraCitation) {
    setInspectedCite(cite);
    setInspectionData(null);
    setInspectLoading(true);
    try {
      const data = await inspectChatSource(cite.url, primaryCandidate?.id);
      setInspectionData(data);
    } catch {
      setInspectionData(null);
    } finally {
      setInspectLoading(false);
    }
  }

  function handleSelectCandidate(cand: CandidateSummary) {
    if (pickerTarget === "primary") {
      setPrimaryCandidate(cand);
      setCompareList((prev) => prev.filter((x) => x.id !== cand.id));
    } else {
      if (primaryCandidate?.id !== cand.id && !compareList.some((x) => x.id === cand.id)) {
        setCompareList((prev) => [...prev.slice(0, 1), cand]);
      }
    }
    setShowLeaderPicker(false);
    setSearchTerm("");
  }

  const currentLangObj = LANG_OPTIONS.find((l) => l.code === language) || LANG_OPTIONS[0];

  return (
    <div
      className={`flex flex-col overflow-hidden rounded-2xl border border-[#e6dfd1] bg-white shadow-xs ${
        embedded ? "min-h-[540px]" : "min-h-[75vh]"
      }`}
    >
      {/* Top Research Header: Branding, Candidate Context & Controls */}
      <div className="border-b border-[#e6dfd1] bg-[#0f2744] p-4 text-white sm:px-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <NetraLogo className="h-9 w-9 shrink-0 rounded-lg border border-[#c8922d]/60" />
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-editorial text-lg font-bold tracking-wide text-white sm:text-xl">
                  {BRANDING.products.ai}
                </h2>
                <span className="rounded border border-[#c8922d]/60 bg-[#c8922d]/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#e7d5af] uppercase">
                  RAG Research Assistant
                </span>
              </div>
              <p className="text-[11px] text-[#cbd5e1]">
                Non-partisan civic verification connected to affidavits, election history &amp; {BRANDING.products.promiseIntelligence}
              </p>
            </div>
          </div>

          {/* Language & Clear Controls */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-white/20 bg-white/10 p-0.5">
              {LANG_OPTIONS.map((opt) => (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => setLanguage(opt.code)}
                  className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${
                    language === opt.code
                      ? "bg-[#c8922d] text-white"
                      : "text-[#e2e8f0] hover:bg-white/10"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={handleClearConversation}
              className="rounded-lg border border-white/25 bg-white/10 px-2.5 py-1.5 text-[11px] font-medium text-white hover:bg-white/20"
            >
              Clear Chat
            </button>
          </div>
        </div>

        {/* Active Candidate & Comparison Context Strip */}
        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/15 bg-white/10 p-3">
          {primaryCandidate ? (
            <div className="flex min-w-0 items-center gap-3">
              <CandidateAvatar
                src={primaryCandidate.photograph_url}
                name={primaryCandidate.full_name}
                className="h-11 w-11 shrink-0 rounded-lg border border-[#e7d5af]/60"
                textClassName="text-base"
              />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/candidates/${primaryCandidate.id}`}
                    className="truncate font-editorial text-base font-bold text-white hover:underline"
                  >
                    {primaryCandidate.full_name}
                  </Link>
                  <VerificationBadge status={primaryCandidate.verification_status} />
                </div>
                <p className="truncate text-xs text-[#e2e8f0]">
                  {primaryCandidate.party?.party_abbreviation || "IND"} •{" "}
                  {primaryCandidate.constituency?.constituency_name || primaryCandidate.state} •{" "}
                  {primaryCandidate.candidate_type}
                </p>
              </div>
            </div>
          ) : (
            <div className="text-xs text-[#e2e8f0]">
              <strong className="text-white">General India Research Mode</strong> — Select a politician to attach full affidavit, election &amp; promise records.
            </div>
          )}

          <div className="flex flex-wrap items-center gap-1.5">
            {!embedded && (
              <button
                type="button"
                onClick={() => {
                  setPickerTarget("primary");
                  setShowLeaderPicker((v) => !v || pickerTarget !== "primary");
                }}
                className="rounded-md bg-white px-2.5 py-1.5 text-[11px] font-semibold text-[#0f2744] hover:bg-[#fbf8f1]"
              >
                {primaryCandidate ? "Switch Leader" : "Select Leader"}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setPickerTarget("compare");
                setShowLeaderPicker((v) => !v || pickerTarget !== "compare");
              }}
              className="inline-flex items-center gap-1 rounded-md border border-[#e7d5af]/60 bg-[#c8922d]/25 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-[#c8922d]/40"
            >
              <ScaleIcon className="h-3 w-3" />
              <span>+ Compare Candidate</span>
            </button>
          </div>
        </div>

        {/* Comparison Chips */}
        {compareList.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-mono text-[10px] uppercase tracking-wider text-[#e7d5af]">
              Comparing With:
            </span>
            {compareList.map((cc) => (
              <span
                key={cc.id}
                className="inline-flex items-center gap-1.5 rounded-full border border-white/25 bg-white/15 px-2.5 py-0.5 text-[11px] text-white"
              >
                <span>{cc.full_name} ({cc.party?.party_abbreviation || "IND"})</span>
                <button
                  type="button"
                  onClick={() => setCompareList((prev) => prev.filter((x) => x.id !== cc.id))}
                  aria-label={`Remove ${cc.full_name} from comparison`}
                  className="ml-0.5 text-[#e7d5af] hover:text-white"
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Inline Candidate / Comparison Picker Drawer */}
      {showLeaderPicker && (
        <div className="border-b border-[#e6dfd1] bg-[#fbf8f1] p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#0f2744]">
              {pickerTarget === "primary"
                ? "Select Primary Politician for Netra AI"
                : "Add Candidate to Side-by-Side Research Comparison"}
            </span>
            <button
              type="button"
              onClick={() => setShowLeaderPicker(false)}
              className="text-xs font-medium text-[#64748b] hover:text-[#0f2744]"
            >
              Close
            </button>
          </div>
          <div className="relative">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#64748b]" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search name, party, or constituency across India..."
              className="w-full rounded-lg border border-[#d5cbb9] bg-white py-2 pr-3 pl-9 text-xs text-[#0f2744]"
            />
          </div>
          <div className="max-h-48 overflow-y-auto divide-y divide-[#efe7d8] rounded-lg border border-[#e6dfd1] bg-white">
            {searchingCands ? (
              <p className="p-3 text-xs text-[#64748b]">Searching NETRA database...</p>
            ) : searchResults.length === 0 ? (
              <p className="p-3 text-xs text-[#64748b]">No matching politicians found.</p>
            ) : (
              searchResults.map((cand) => (
                <button
                  key={cand.id}
                  type="button"
                  onClick={() => handleSelectCandidate(cand)}
                  className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs hover:bg-[#fbf8f1]"
                >
                  <span className="font-semibold text-[#0f2744]">
                    {cand.full_name}{" "}
                    <span className="font-normal text-[#556070]">
                      ({cand.party?.party_abbreviation || "IND"} • {cand.constituency?.constituency_name || cand.state})
                    </span>
                  </span>
                  <span className="font-mono text-[10px] text-[#c8922d]">{cand.candidate_type}</span>
                </button>
              ))
            )}
          </div>
        </div>
      )}

      {/* Privacy Consent & Non-Partisan Notice Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#efe7d8] bg-[#fbf8f1]/80 px-4 py-2 text-[11px] text-[#475569]">
        <div className="flex items-center gap-1.5">
          <ShieldCheckIcon className="h-3.5 w-3.5 text-[#0f2744]" />
          <span>Every answer separates verified official records, reported claims, and unavailable gaps.</span>
        </div>
        <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-[#0f2744]">
          <input
            type="checkbox"
            checked={consentToStore}
            onChange={(e) => {
              const checked = e.target.checked;
              setConsentToStore(checked);
              try {
                localStorage.setItem("netra_ai_consent", checked ? "true" : "false");
              } catch {
                // ignore
              }
            }}
            className="h-3.5 w-3.5 rounded border-[#cfc5b2] accent-[#0f2744]"
          />
          <span>Save chat history (with consent)</span>
        </label>
      </div>

      {/* Chat Transcript Area */}
      <div className="flex-1 space-y-4 overflow-y-auto bg-[#fbf8f1]/40 p-4 sm:p-5">
        {messages.length === 0 && (
          <div className="space-y-4 rounded-xl border border-[#e6dfd1] bg-white p-5">
            <div className="space-y-1">
              <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#b78223]">
                Contextual Research Prompts ({currentLangObj.label})
              </p>
              <h3 className="font-editorial text-lg font-bold text-[#0f2744]">
                {primaryCandidate
                  ? `Start researching ${primaryCandidate.full_name}`
                  : "Ask Netra AI about Indian leaders, affidavits & promises"}
              </h3>
              <p className="text-xs text-[#556070]">
                Select any research prompt below or type your own question in English, Hindi, or Bengali.
              </p>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {suggestions.map((sq, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => handleAsk(sq)}
                  className="rounded-lg border border-[#e6dfd1] bg-[#fbf8f1]/70 p-3 text-left text-xs font-medium text-[#0f2744] transition hover:border-[#c8922d] hover:bg-[#fdf6e7]"
                >
                  {sq}
                </button>
              ))}
            </div>

            {!primaryCandidate && featuredLeaders.length > 0 && (
              <div className="space-y-2 border-t border-[#efe7d8] pt-3">
                <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#556070]">
                  Quick-Select Prominent Leaders (494,000+ Indexed Profiles)
                </p>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                  {featuredLeaders.slice(0, 8).map((fl) => (
                    <button
                      key={fl.id}
                      type="button"
                      onClick={() => setPrimaryCandidate(fl)}
                      className="flex items-center gap-2.5 rounded-lg border border-[#e6dfd1] bg-white p-2 text-left transition hover:border-[#c8922d] hover:bg-[#fbf8f1]"
                    >
                      <CandidateAvatar
                        src={fl.photograph_url}
                        name={fl.full_name}
                        className="h-8 w-8 shrink-0 rounded-md"
                        textClassName="text-xs"
                      />
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-[#0f2744]">{fl.full_name}</p>
                        <p className="truncate text-[10px] text-[#64748b]">
                          {fl.party?.party_abbreviation || "IND"} • {fl.state}
                        </p>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
          >
            <div
              className={`max-w-full sm:max-w-[90%] rounded-2xl p-4 text-xs sm:text-sm ${
                m.role === "user"
                  ? "bg-[#0f2744] text-white"
                  : "border border-[#e6dfd1] bg-white text-[#111827] shadow-xs space-y-4"
              }`}
            >
              {m.role === "user" ? (
                <p className="whitespace-pre-wrap">{m.content}</p>
              ) : (
                <>
                  {/* Assistant Grounded Answer */}
                  <div className="space-y-1.5 whitespace-pre-line leading-relaxed text-[#1e293b]">
                    {m.content}
                  </div>

                  {/* Research Transparency Breakdown */}
                  {m.research_breakdown && (
                    <div className="space-y-2.5 border-t border-[#efe7d8] pt-3 text-xs">
                      <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#556070]">
                        Research Transparency Audit
                      </p>

                      {m.research_breakdown.ai_summary && (
                        <p className="rounded-md bg-[#fbf8f1] px-3 py-1.5 font-mono text-[11px] text-[#475569]">
                          {m.research_breakdown.ai_summary}
                        </p>
                      )}

                      <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                        <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-2.5">
                          <span className="block font-mono text-[10px] font-semibold text-emerald-900 uppercase">
                            Verified Records ({m.research_breakdown.verified_facts.length})
                          </span>
                          {m.research_breakdown.verified_facts.length === 0 ? (
                            <span className="mt-1 block text-[11px] text-emerald-800">
                              No direct verified record matched this query.
                            </span>
                          ) : (
                            <ul className="mt-1 space-y-1 text-[11px] text-emerald-950 list-disc pl-3.5">
                              {m.research_breakdown.verified_facts.slice(0, 4).map((vf, i) => (
                                <li key={i}>{vf}</li>
                              ))}
                            </ul>
                          )}
                        </div>

                        <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-2.5">
                          <span className="block font-mono text-[10px] font-semibold text-amber-900 uppercase">
                            Reported Claims / Promises ({m.research_breakdown.reported_claims.length})
                          </span>
                          {m.research_breakdown.reported_claims.length === 0 ? (
                            <span className="mt-1 block text-[11px] text-amber-800">
                              No reported campaign claims needed here.
                            </span>
                          ) : (
                            <ul className="mt-1 space-y-1 text-[11px] text-amber-950 list-disc pl-3.5">
                              {m.research_breakdown.reported_claims.slice(0, 4).map((rc, i) => (
                                <li key={i}>{rc}</li>
                              ))}
                            </ul>
                          )}
                        </div>

                        <div className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-2.5">
                          <span className="block font-mono text-[10px] font-semibold text-[#475569] uppercase">
                            Unavailable Info ({m.research_breakdown.unavailable_info.length})
                          </span>
                          {m.research_breakdown.unavailable_info.length === 0 ? (
                            <span className="mt-1 block text-[11px] text-[#64748b]">
                              Requested fields covered in available records.
                            </span>
                          ) : (
                            <ul className="mt-1 space-y-1 text-[11px] text-[#475569] list-disc pl-3.5">
                              {m.research_breakdown.unavailable_info.slice(0, 4).map((ui, i) => (
                                <li key={i}>{ui}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Clickable Source Citation Cards */}
                  {m.citations && m.citations.length > 0 && (
                    <div className="space-y-2 border-t border-[#efe7d8] pt-3">
                      <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#0f2744]">
                        Sources &amp; Citations ({m.citations.length})
                      </p>
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        {m.citations.map((cite) => (
                          <div
                            key={`${cite.index}-${cite.url}`}
                            className="flex flex-col justify-between gap-1.5 rounded-lg border border-[#e6dfd1] bg-[#fbf8f1]/70 p-2.5 text-xs"
                          >
                            <div className="space-y-1">
                              <div className="flex flex-wrap items-center justify-between gap-1">
                                <span className="font-mono text-[10px] font-bold text-[#c8922d]">
                                  [{cite.index}] {(cite.category || cite.source_type).toUpperCase()}
                                </span>
                                <span className="font-mono text-[10px] text-[#64748b]">
                                  {cite.publication_date || "Date N/A"}
                                  {cite.timestamp_in_video ? ` • @${cite.timestamp_in_video}` : ""}
                                  {cite.page_number ? ` • p.${cite.page_number}` : ""}
                                </span>
                              </div>
                              <p className="font-semibold text-[#0f2744] line-clamp-2">{cite.title}</p>
                              {cite.excerpt && (
                                <p className="text-[11px] italic text-[#475569] line-clamp-2">
                                  &ldquo;{cite.excerpt}&rdquo;
                                </p>
                              )}
                            </div>

                            <div className="flex items-center justify-between gap-2 pt-1">
                              <a
                                href={cite.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0f2744] underline hover:text-[#c8922d]"
                              >
                                <span>Open Source</span>
                                <ExternalLinkIcon className="h-3 w-3" />
                              </a>
                              <button
                                type="button"
                                onClick={() => handleInspectCitation(cite)}
                                className="rounded border border-[#d5cbb9] bg-white px-2 py-0.5 text-[10px] font-medium text-[#0f2744] hover:border-[#c8922d]"
                              >
                                Inspect
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        ))}

        {/* Research Loading Indicator */}
        {researching && (
          <div className="max-w-md rounded-2xl border border-[#e6dfd1] bg-white p-4 shadow-xs">
            <div className="flex items-center gap-2.5">
              <span className="h-2.5 w-2.5 animate-ping rounded-full bg-[#c8922d]" />
              <span className="font-mono text-xs font-semibold text-[#0f2744]">
                Netra AI Researching...
              </span>
            </div>
            <p className="mt-1.5 text-xs text-[#556070]">{LOADING_STEPS[loadingStepIdx]}</p>
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
            {error}
          </div>
        )}
      </div>

      {/* Follow-up Contextual Question Pills (when chat started) */}
      {messages.length > 0 && suggestions.length > 0 && (
        <div className="flex items-center gap-2 overflow-x-auto border-t border-[#efe7d8] bg-white px-4 py-2">
          <span className="shrink-0 font-mono text-[10px] font-semibold text-[#b78223] uppercase">
            Suggested:
          </span>
          {suggestions.map((sq, i) => (
            <button
              key={i}
              type="button"
              onClick={() => handleAsk(sq)}
              disabled={researching}
              className="shrink-0 rounded-full border border-[#e6dfd1] bg-[#fbf8f1] px-3 py-1 text-[11px] font-medium text-[#0f2744] hover:border-[#c8922d] disabled:opacity-50"
            >
              {sq}
            </button>
          ))}
        </div>
      )}

      {/* Input Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleAsk();
        }}
        className="flex items-center gap-2 border-t border-[#e6dfd1] bg-white p-3 sm:p-4"
      >
        <input
          type="text"
          value={inputQuery}
          onChange={(e) => setInputQuery(e.target.value)}
          placeholder={currentLangObj.placeholder}
          aria-label="Ask Netra AI research question"
          className="flex-1 rounded-xl border border-[#d5cbb9] bg-[#fbf8f1]/60 px-3.5 py-2.5 text-xs text-[#0f2744] placeholder:text-[#8b95a5] focus:border-[#0f2744] focus:bg-white focus:outline-none sm:text-sm"
        />
        <button
          type="submit"
          disabled={researching || !inputQuery.trim()}
          className="shrink-0 rounded-xl bg-[#0f2744] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#193961] disabled:opacity-50 sm:px-5 sm:text-sm"
        >
          {researching ? "Researching..." : "Ask Netra AI"}
        </button>
      </form>

      {/* Source Inspection Modal */}
      {inspectedCite && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-[#0f2744]/50 p-4 sm:items-center">
          <div className="w-full max-w-lg rounded-2xl border border-[#e6dfd1] bg-white p-5 shadow-xl space-y-3">
            <div className="flex items-start justify-between gap-2 border-b border-[#efe7d8] pb-2">
              <div>
                <p className="font-mono text-[10px] font-semibold uppercase text-[#c8922d]">
                  Source Provenance Inspector
                </p>
                <h4 className="font-editorial text-lg font-bold text-[#0f2744]">
                  {inspectedCite.title}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setInspectedCite(null)}
                className="rounded px-2 py-1 text-xs font-semibold text-[#556070] hover:bg-[#fbf8f1]"
              >
                Close
              </button>
            </div>

            <div className="space-y-2 text-xs text-[#334155]">
              <p>
                <strong>Verification Status:</strong>{" "}
                <span className="font-mono">{inspectedCite.verification_status}</span>
              </p>
              <p>
                <strong>Publication Date:</strong> {inspectedCite.publication_date || "Not stated"}
              </p>
              {inspectedCite.timestamp_in_video && (
                <p>
                  <strong>Video Timestamp:</strong>{" "}
                  <span className="font-mono">{inspectedCite.timestamp_in_video}</span>
                </p>
              )}
              {inspectedCite.excerpt && (
                <div className="rounded-lg border border-[#e6dfd1] bg-[#fbf8f1] p-3 italic">
                  &ldquo;{inspectedCite.excerpt}&rdquo;
                </div>
              )}

              {inspectLoading && <p className="text-[#64748b]">Loading archived document metadata...</p>}

              {inspectionData?.source_document && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5 text-[11px]">
                  <p>
                    <strong>Archived Source Document:</strong>{" "}
                    {inspectionData.source_document.document_title} (
                    {inspectionData.source_document.document_type})
                  </p>
                </div>
              )}

              <div className="pt-2 flex justify-end gap-2">
                <a
                  href={inspectedCite.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white"
                >
                  <span>Visit Original Source</span>
                  <ExternalLinkIcon className="h-3.5 w-3.5" />
                </a>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
