"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  adminFetch,
  adminUploadImport,
  fetchCandidates,
  fetchConstituencies,
  fetchParties,
} from "@/lib/api";
import {
  CandidateSummary,
  Constituency,
  DataConflictItem,
  Party,
  PoliticalPromiseItem,
  VerificationStatus,
} from "@/lib/types";
import VerificationBadge from "@/components/VerificationBadge";
import { BRANDING } from "@/lib/branding";

interface AdminStats {
  total_candidates: number;
  total_parties: number;
  total_elections: number;
  total_source_documents: number;
  verified_records: number;
  unverified_records: number;
  duplicate_candidates: number;
  failed_ingestion_jobs: number;
  last_sync_at: string | null;
}

interface SourceRegistryItem {
  id: number;
  code: string;
  name: string;
  base_url: string;
  source_tier: string;
  access_method: string;
  enabled: boolean;
  sync_frequency: string;
  last_health_status: string | null;
  last_latency_ms: number | null;
}

interface SyncJobItem {
  id: number;
  source_code: string;
  status: string;
  items_discovered: number;
  items_created: number;
  items_updated: number;
  items_skipped: number;
  error_message: string | null;
}

interface DuplicatePair {
  candidate_a: CandidateSummary;
  candidate_b: CandidateSummary;
  similarity: number;
  reason: string;
}

interface ChangeHistoryItem {
  id: number;
  table_name: string;
  change_type: string;
  field_name: string | null;
  new_value: string | null;
  changed_by: string;
  changed_at: string;
}

interface FeedbackItem {
  id: number;
  extracted_text: string | null;
  correct_candidate_name: string | null;
  notes: string | null;
  status: string;
}

type AdminTab = "sync" | "import" | "candidates" | "promises" | "history";

interface PromiseAdminStats {
  total_promises: number;
  politicians_analyzed: number;
  total_sources: number;
  videos_processed: number;
  verified_promises: number;
  unverified_promises: number;
  repeated_themes: number;
  duplicate_sources: number;
  failed_jobs: number;
}

export default function AdminDashboardPage() {
  const [adminKey, setAdminKey] = useState("");
  const [authenticated, setAuthenticated] = useState(false);
  const [activeTab, setActiveTab] = useState<AdminTab>("sync");

  const [stats, setStats] = useState<AdminStats | null>(null);
  const [sources, setSources] = useState<SourceRegistryItem[]>([]);
  const [jobs, setJobs] = useState<SyncJobItem[]>([]);
  const [duplicates, setDuplicates] = useState<DuplicatePair[]>([]);
  const [history, setHistory] = useState<ChangeHistoryItem[]>([]);
  const [candidates, setCandidates] = useState<CandidateSummary[]>([]);
  const [parties, setParties] = useState<Party[]>([]);
  const [constituencies, setConstituencies] = useState<Constituency[]>([]);
  const [feedback, setFeedback] = useState<FeedbackItem[]>([]);
  const [conflicts, setConflicts] = useState<DataConflictItem[]>([]);
  const [promiseStats, setPromiseStats] = useState<PromiseAdminStats | null>(null);
  const [promisesList, setPromisesList] = useState<PoliticalPromiseItem[]>([]);

  // Promise research/ingest controls
  const [researchCandidateId, setResearchCandidateId] = useState<string>("");
  const [ingestCandId, setIngestCandId] = useState<string>("");
  const [ingestUrl, setIngestUrl] = useState("");
  const [ingestSourceName, setIngestSourceName] = useState("YouTube / News / Manifesto");
  const [ingestType, setIngestType] = useState<"candidate" | "party_manifesto">("candidate");
  const [ingestRawText, setIngestRawText] = useState("");

  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Add candidate form
  const [fullName, setFullName] = useState("");
  const [stateName, setStateName] = useState("");
  const [candidateType, setCandidateType] = useState("Candidate");
  const [partyId, setPartyId] = useState<string>("");
  const [constituencyId, setConstituencyId] = useState<string>("");
  const [verificationStatus, setVerificationStatus] =
    useState<VerificationStatus>("awaiting_verification");

  // Bulk import form
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importSourceName, setImportSourceName] = useState("ECI / Open Civic Dataset");
  const [importSourceUrl, setImportSourceUrl] = useState("https://www.eci.gov.in/");
  const [importSourceType, setImportSourceType] = useState<VerificationStatus>("verified_official");

  useEffect(() => {
    Promise.all([fetchParties(), fetchConstituencies()])
      .then(([pRes, conRes]) => {
        setParties(pRes.parties);
        setConstituencies(conRes.constituencies);
      })
      .catch(() => {});
  }, []);

  async function loadAdminData(key: string, refreshHealth = false) {
    setError(null);
    try {
      const [statsRes, srcRes, jobRes, dupRes, histRes, fbRes, cRes, pStatsRes, pListRes, confRes] =
        await Promise.all([
          adminFetch("/api/admin/stats", key),
          adminFetch(`/api/admin/source-health?refresh=${refreshHealth}`, key),
          adminFetch("/api/admin/sync-status", key),
          adminFetch("/api/admin/duplicates", key),
          adminFetch("/api/admin/change-history", key),
          adminFetch("/api/admin/feedback", key),
          fetchCandidates({ per_page: 100 }),
          adminFetch("/api/admin/promises/stats", key),
          adminFetch("/api/admin/promises", key),
          adminFetch("/api/admin/conflicts?status=open", key),
        ]);
      setStats(statsRes as AdminStats);
      setSources((srcRes as { sources: SourceRegistryItem[] }).sources);
      setJobs((jobRes as { jobs: SyncJobItem[] }).jobs);
      setDuplicates((dupRes as { duplicates: DuplicatePair[] }).duplicates);
      setHistory((histRes as { history: ChangeHistoryItem[] }).history);
      setFeedback((fbRes as { feedback: FeedbackItem[] }).feedback);
      setCandidates(cRes.candidates);
      setPromiseStats(pStatsRes as PromiseAdminStats);
      setPromisesList((pListRes as { promises: PoliticalPromiseItem[] }).promises);
      setConflicts((confRes as { conflicts: DataConflictItem[] }).conflicts || []);
      setAuthenticated(true);
    } catch (err) {
      setAuthenticated(false);
      setError(err instanceof Error ? err.message : "Admin authentication failed");
    }
  }

  async function handleTriggerSync(sourceCode: string) {
    setMessage(null);
    try {
      await adminFetch("/api/admin/sync", adminKey, {
        method: "POST",
        body: JSON.stringify({ source_code: sourceCode, async: false }),
      });
      setMessage(`Synchronization completed for ${sourceCode}.`);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    }
  }

  async function handleRetryJob(jobId: number) {
    setMessage(null);
    try {
      await adminFetch(`/api/admin/jobs/${jobId}/retry`, adminKey, { method: "POST" });
      setMessage(`Re-queued job #${jobId}.`);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry failed");
    }
  }

  async function handleDiscoverSources() {
    setMessage(null);
    setError(null);
    try {
      const res = (await adminFetch("/api/admin/sources/discover", adminKey, { method: "POST" })) as {
        discovery: { newly_registered: number; total_sources: number };
      };
      setMessage(
        `Source discovery finished: ${res.discovery.newly_registered} new sources registered (${res.discovery.total_sources} total).`
      );
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Source discovery failed");
    }
  }

  async function handleTriggerBulkIngest() {
    setMessage(null);
    setError(null);
    try {
      const res = (await adminFetch("/api/admin/bulk-ingest", adminKey, {
        method: "POST",
        body: JSON.stringify({}),
      })) as { jobs: SyncJobItem[] };
      setMessage(`Queued ${res.jobs.length} India national dataset sync jobs in the background.`);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk ingest trigger failed");
    }
  }

  async function handleResolveConflict(conflictId: number, status: "resolved" | "dismissed") {
    setMessage(null);
    try {
      await adminFetch(`/api/admin/conflicts/${conflictId}`, adminKey, {
        method: "PUT",
        body: JSON.stringify({ status }),
      });
      setMessage(`Marked conflict #${conflictId} as ${status}.`);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Conflict resolution failed");
    }
  }

  async function handleBulkImport(e: React.FormEvent) {
    e.preventDefault();
    if (!importFile) {
      setError("Select a CSV or JSON file to import.");
      return;
    }
    setMessage(null);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("source_name", importSourceName);
      fd.append("source_url", importSourceUrl);
      fd.append("source_type", importSourceType);
      const res = await adminUploadImport(adminKey, fd);
      const s = res.summary;
      setMessage(
        `Import complete: ${s.created} created, ${s.updated} updated, ${s.skipped} skipped (discovered ${s.discovered}).`
      );
      setImportFile(null);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    }
  }

  async function handleMerge(primaryId: number, duplicateId: number) {
    setMessage(null);
    try {
      await adminFetch("/api/admin/duplicates/merge", adminKey, {
        method: "POST",
        body: JSON.stringify({ primary_id: primaryId, duplicate_id: duplicateId }),
      });
      setMessage(`Merged candidate #${duplicateId} into #${primaryId}.`);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Merge failed");
    }
  }

  async function handleCreateCandidate(e: React.FormEvent) {
    e.preventDefault();
    setMessage(null);
    setError(null);
    try {
      await adminFetch("/api/admin/candidates", adminKey, {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          state: stateName,
          candidate_type: candidateType,
          party_id: partyId ? Number(partyId) : null,
          constituency_id: constituencyId ? Number(constituencyId) : null,
          verification_status: verificationStatus,
        }),
      });
      setFullName("");
      setStateName("");
      setMessage("Candidate created and logged.");
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create candidate");
    }
  }

  async function handleVerify(id: number, status: VerificationStatus) {
    setMessage(null);
    try {
      await adminFetch(`/api/admin/candidates/${id}`, adminKey, {
        method: "PUT",
        body: JSON.stringify({ verification_status: status }),
      });
      setMessage(`Updated verification status for candidate #${id}.`);
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  async function handleResolveFeedback(id: number) {
    try {
      await adminFetch(`/api/admin/feedback/${id}`, adminKey, {
        method: "PUT",
        body: JSON.stringify({ status: "resolved" }),
      });
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve feedback");
    }
  }

  async function handlePromiseResearch(scope: "politician" | "all") {
    setMessage(null);
    try {
      await adminFetch("/api/admin/promises/research", adminKey, {
        method: "POST",
        body: JSON.stringify({
          scope,
          target_id: scope === "politician" && researchCandidateId ? Number(researchCandidateId) : null,
          async: false,
        }),
      });
      setMessage("Promise research job completed.");
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Promise research failed");
    }
  }

  async function handleIngestPromiseSource(e: React.FormEvent) {
    e.preventDefault();
    setMessage(null);
    try {
      const res = await adminFetch("/api/admin/promises/ingest-url", adminKey, {
        method: "POST",
        body: JSON.stringify({
          politician_id: ingestCandId ? Number(ingestCandId) : null,
          source_url: ingestUrl,
          source_name: ingestSourceName,
          promise_type: ingestType,
          raw_text: ingestRawText || undefined,
        }),
      });
      const sum = (res as { summary: { promises_extracted: number; duplicates_skipped: number } }).summary;
      setMessage(`Extracted ${sum.promises_extracted} promise(s) (${sum.duplicates_skipped} duplicates skipped).`);
      setIngestRawText("");
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to ingest promise source");
    }
  }

  async function handleUpdatePromise(id: number, patch: Record<string, string>) {
    try {
      await adminFetch(`/api/admin/promises/${id}`, adminKey, {
        method: "PUT",
        body: JSON.stringify(patch),
      });
      await loadAdminData(adminKey);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Promise update failed");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8 sm:px-6">
      <div className="border-b border-[#e6dfd1] pb-4">
        <span className="font-mono text-[11px] uppercase tracking-wider text-[#c8922d]">
          {BRANDING.appName} Administration
        </span>
        <h1 className="font-editorial mt-1 text-3xl font-bold text-[#0f2744]">
          Ingestion, Verification &amp; Source Registry
        </h1>
      </div>

      {/* Admin Auth Bar */}
      <div className="flex flex-col gap-2 rounded-lg border border-[#dfd9cd] bg-white p-4 sm:flex-row sm:items-center">
        <input
          type="password"
          value={adminKey}
          onChange={(e) => setAdminKey(e.target.value)}
          placeholder="Enter X-Admin-Key"
          className="flex-1 rounded-md border border-[#cfc8ba] bg-white px-3 py-2 font-mono text-xs text-[#151b24]"
        />
        <button
          type="button"
          onClick={() => loadAdminData(adminKey, false)}
          className="rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white hover:bg-[#193961]"
        >
          {authenticated ? "Refresh Dashboard" : `Unlock ${BRANDING.appName} Admin`}
        </button>
        {authenticated && (
          <button
            type="button"
            onClick={() => loadAdminData(adminKey, true)}
            className="rounded-md border border-[#cfc8ba] bg-white px-4 py-2 text-xs font-semibold text-[#151b24] hover:bg-[#f0ece3]"
          >
            Run Live Health Check
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
          {message}
        </div>
      )}

      {authenticated && stats && (
        <>
          {/* KPI Strip */}
          <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[
              ["Candidates", stats.total_candidates],
              ["Parties", stats.total_parties],
              ["Elections", stats.total_elections],
              ["Source Docs", stats.total_source_documents],
              ["Verified", stats.verified_records],
              ["Unverified / Sec.", stats.unverified_records],
              ["Duplicates", stats.duplicate_candidates],
              ["Failed Jobs", stats.failed_ingestion_jobs],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-lg border border-[#dfd9cd] bg-white p-3.5">
                <p className="font-mono text-[11px] uppercase text-[#525b68]">{label}</p>
                <p className="mt-1 font-mono text-2xl font-semibold text-[#151b24] tabular-nums">
                  {val}
                </p>
              </div>
            ))}
          </section>

          {/* Tab Navigation */}
          <div className="flex flex-wrap gap-1 border-b border-[#dfd9cd]">
            {(
              [
                ["sync", "Sources & Sync Jobs"],
                ["import", "Bulk CSV / JSON Import"],
                ["candidates", "Candidates & Duplicates"],
                ["promises", BRANDING.products.promiseIntelligence],
                ["history", "Change History & Feedback"],
              ] as [AdminTab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setActiveTab(key)}
                className={`border-b-2 px-4 py-2.5 text-xs font-semibold transition ${
                  activeTab === key
                    ? "border-[#143b5d] text-[#143b5d]"
                    : "border-transparent text-[#525b68] hover:text-[#151b24]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === "sync" && (
            <div className="space-y-5">
              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold text-[#151b24]">
                      Registered Online Sources ({sources.length})
                    </h2>
                    <span className="font-mono text-[11px] text-[#525b68]">
                      Last sync:{" "}
                      {stats.last_sync_at
                        ? new Date(stats.last_sync_at).toLocaleString("en-IN")
                        : "Never"}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleDiscoverSources}
                      className="rounded border border-[#d5cbb9] bg-[#fbf8f1] px-3 py-1.5 text-xs font-semibold text-[#0f2744] hover:bg-[#efe7d8]"
                    >
                      Discover New Sources Online
                    </button>
                    <button
                      type="button"
                      onClick={handleTriggerBulkIngest}
                      className="rounded bg-[#0f2744] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#193961]"
                    >
                      Queue India Bulk Sync
                    </button>
                    <Link
                      href="/coverage"
                      className="rounded border border-[#c8922d] bg-[#fdf6e7] px-3 py-1.5 text-xs font-semibold text-[#0f2744]"
                    >
                      India Coverage Audit →
                    </Link>
                  </div>
                </div>
                <div className="divide-y divide-[#efeae0]">
                  {sources.map((s) => (
                    <div
                      key={s.id}
                      className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center"
                    >
                      <div className="space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-[#151b24]">{s.name}</span>
                          <span className="rounded border border-[#dfd9cd] bg-[#f7f5f0] px-2 py-0.5 font-mono text-[10px] text-[#374151]">
                            {s.access_method}
                          </span>
                          <span
                            className={`rounded px-2 py-0.5 font-mono text-[10px] font-medium ${
                              s.last_health_status === "healthy"
                                ? "bg-emerald-100 text-emerald-900"
                                : s.last_health_status === "gated"
                                ? "bg-amber-100 text-amber-900"
                                : "bg-[#efeae0] text-[#525b68]"
                            }`}
                          >
                            {s.last_health_status || "unchecked"}
                            {s.last_latency_ms != null ? ` (${s.last_latency_ms}ms)` : ""}
                          </span>
                        </div>
                        <p className="font-mono text-[11px] text-[#525b68]">
                          {s.base_url} • {s.sync_frequency}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleTriggerSync(s.code)}
                        className="shrink-0 rounded bg-[#143b5d] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0f2d47]"
                      >
                        Sync Now
                      </button>
                    </div>
                  ))}
                </div>
              </section>

              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <h2 className="text-sm font-bold text-[#151b24]">Recent Sync Jobs ({jobs.length})</h2>
                {jobs.length === 0 ? (
                  <p className="text-xs text-[#525b68]">No synchronization jobs logged yet.</p>
                ) : (
                  <div className="space-y-2">
                    {jobs.map((j) => (
                      <div
                        key={j.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#ebe6dc] bg-[#f7f5f0] p-3 text-xs"
                      >
                        <div>
                          <span className="font-mono font-semibold text-[#151b24]">
                            #{j.id} • {j.source_code} ({j.status})
                          </span>
                          <p className="font-mono text-[11px] text-[#525b68]">
                            Discovered: {j.items_discovered} • Created: {j.items_created} • Updated:{" "}
                            {j.items_updated} • Skipped: {j.items_skipped}
                          </p>
                          {j.error_message && <p className="text-amber-900">{j.error_message}</p>}
                        </div>
                        {j.status === "failed" && (
                          <button
                            type="button"
                            onClick={() => handleRetryJob(j.id)}
                            className="rounded bg-[#143b5d] px-3 py-1 text-xs font-semibold text-white"
                          >
                            Retry
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <h2 className="text-sm font-bold text-[#151b24]">
                  Ambiguous Identity & Source Conflict Queue ({conflicts.length})
                </h2>
                {conflicts.length === 0 ? (
                  <p className="text-xs text-[#525b68]">
                    No pending cross-source identity conflicts awaiting review.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {conflicts.map((cf) => (
                      <div
                        key={cf.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#ebe6dc] bg-[#f7f5f0] p-3 text-xs"
                      >
                        <div>
                          <span className="font-mono font-semibold text-[#151b24]">
                            #{cf.id} • {cf.conflict_type} ({cf.field_name || "identity"})
                          </span>
                          <p className="text-[11px] text-[#525b68]">
                            Source A: {cf.source_a_value || "—"} | Source B: {cf.source_b_value || "—"}
                          </p>
                        </div>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleResolveConflict(cf.id, "resolved")}
                            className="rounded bg-[#143b5d] px-2.5 py-1 text-xs font-semibold text-white"
                          >
                            Resolve
                          </button>
                          <button
                            type="button"
                            onClick={() => handleResolveConflict(cf.id, "dismissed")}
                            className="rounded border border-[#d5cbb9] bg-white px-2.5 py-1 text-xs font-semibold text-[#475569]"
                          >
                            Dismiss
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}

          {activeTab === "import" && (
            <form
              onSubmit={handleBulkImport}
              className="space-y-4 rounded-lg border border-[#dfd9cd] bg-white p-5"
            >
              <h2 className="text-sm font-bold text-[#151b24]">
                Import Official CSV / JSON Dataset
              </h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input
                  type="text"
                  required
                  value={importSourceName}
                  onChange={(e) => setImportSourceName(e.target.value)}
                  placeholder="Source Name"
                  className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                />
                <input
                  type="url"
                  required
                  value={importSourceUrl}
                  onChange={(e) => setImportSourceUrl(e.target.value)}
                  placeholder="Source URL"
                  className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                />
                <select
                  value={importSourceType}
                  onChange={(e) => setImportSourceType(e.target.value as VerificationStatus)}
                  className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                >
                  <option value="verified_official">Verified Official</option>
                  <option value="secondary_public">Secondary Public</option>
                  <option value="awaiting_verification">Awaiting Verification</option>
                </select>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="file"
                  accept=".csv,.json"
                  onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                  className="text-xs text-[#525b68]"
                />
                <button
                  type="submit"
                  className="rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white hover:bg-[#193961]"
                >
                  Ingest Dataset
                </button>
              </div>
            </form>
          )}

          {activeTab === "candidates" && (
            <div className="space-y-5">
              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <h2 className="text-sm font-bold text-[#151b24]">
                  Potential Duplicates ({duplicates.length})
                </h2>
                {duplicates.length === 0 ? (
                  <p className="text-xs text-[#525b68]">No duplicate records detected.</p>
                ) : (
                  <div className="space-y-2">
                    {duplicates.map((d, idx) => (
                      <div
                        key={idx}
                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#ebe6dc] bg-[#f7f5f0] p-3 text-xs"
                      >
                        <div>
                          <p className="font-semibold text-[#151b24]">
                            {d.candidate_a.full_name} (#{d.candidate_a.id}) ↔{" "}
                            {d.candidate_b.full_name} (#{d.candidate_b.id}) — {d.similarity}%
                          </p>
                          <p className="text-[#525b68]">{d.reason}</p>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleMerge(d.candidate_a.id, d.candidate_b.id)}
                          className="rounded bg-[#143b5d] px-3 py-1.5 text-xs font-semibold text-white"
                        >
                          Merge #{d.candidate_b.id} → #{d.candidate_a.id}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <form
                onSubmit={handleCreateCandidate}
                className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5"
              >
                <h2 className="text-sm font-bold text-[#151b24]">Add Single Candidate</h2>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Full Name"
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                  />
                  <input
                    type="text"
                    required
                    value={stateName}
                    onChange={(e) => setStateName(e.target.value)}
                    placeholder="State"
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                  />
                  <select
                    value={candidateType}
                    onChange={(e) => setCandidateType(e.target.value)}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                  >
                    <option value="Candidate">Candidate</option>
                    <option value="MP">MP</option>
                    <option value="MLA">MLA</option>
                  </select>
                  <select
                    value={partyId}
                    onChange={(e) => setPartyId(e.target.value)}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                  >
                    <option value="">Select Party (Optional)</option>
                    {parties.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.party_name} ({p.party_abbreviation})
                      </option>
                    ))}
                  </select>
                  <select
                    value={constituencyId}
                    onChange={(e) => setConstituencyId(e.target.value)}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                  >
                    <option value="">Select Constituency (Optional)</option>
                    {constituencies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.constituency_name} ({c.state})
                      </option>
                    ))}
                  </select>
                  <select
                    value={verificationStatus}
                    onChange={(e) => setVerificationStatus(e.target.value as VerificationStatus)}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-sm text-[#151b24]"
                  >
                    <option value="awaiting_verification">Awaiting Verification</option>
                    <option value="secondary_public">Secondary Public Source</option>
                    <option value="verified_official">Verified Official</option>
                  </select>
                </div>
                <button
                  type="submit"
                  className="rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white hover:bg-[#193961]"
                >
                  Create Candidate Record
                </button>
              </form>

              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <h2 className="text-sm font-bold text-[#151b24]">
                  Verification Queue ({candidates.length})
                </h2>
                <div className="divide-y divide-[#efeae0]">
                  {candidates.map((c) => (
                    <div
                      key={c.id}
                      className="flex flex-col justify-between gap-2 py-2.5 sm:flex-row sm:items-center"
                    >
                      <div>
                        <p className="text-sm font-semibold text-[#151b24]">{c.full_name}</p>
                        <p className="text-xs text-[#525b68]">
                          {c.party?.party_abbreviation || "IND"} •{" "}
                          {c.constituency?.constituency_name || c.state}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <VerificationBadge status={c.verification_status} />
                        <button
                          type="button"
                          onClick={() => handleVerify(c.id, "verified_official")}
                          className="rounded border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-900 hover:bg-emerald-100"
                        >
                          Verify
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {activeTab === "promises" && promiseStats && (
            <div className="space-y-5">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {[
                  ["Total Promises", promiseStats.total_promises],
                  ["Politicians Analyzed", promiseStats.politicians_analyzed],
                  ["Verified Promises", promiseStats.verified_promises],
                  ["Repeated Themes", promiseStats.repeated_themes],
                  ["Videos Processed", promiseStats.videos_processed],
                ].map(([lbl, v]) => (
                  <div key={String(lbl)} className="rounded-lg border border-[#dfd9cd] bg-white p-3">
                    <p className="font-mono text-[10px] uppercase text-[#525b68]">{lbl}</p>
                    <p className="mt-1 font-mono text-xl font-bold text-[#0f2744]">{v}</p>
                  </div>
                ))}
              </div>

              <div className="rounded-lg border border-[#dfd9cd] bg-white p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-bold text-[#0f2744]">
                    Automated Promise Research Engine
                  </h2>
                  <a
                    href={`/api/admin/promises/export?format=csv`}
                    onClick={(e) => {
                      e.preventDefault();
                      fetch("/api/admin/promises/export?format=csv", {
                        headers: { "X-Admin-Key": adminKey },
                      })
                        .then((r) => r.blob())
                        .then((b) => {
                          const url = URL.createObjectURL(b);
                          const a = document.createElement("a");
                          a.href = url;
                          a.download = "political_promises.csv";
                          a.click();
                        });
                    }}
                    className="rounded border border-[#d5cbb9] bg-[#fbf8f1] px-3 py-1 text-xs font-semibold text-[#0f2744]"
                  >
                    Export CSV Dataset
                  </a>
                </div>
                <div className="flex flex-wrap gap-2">
                  <select
                    value={researchCandidateId}
                    onChange={(e) => setResearchCandidateId(e.target.value)}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-xs text-[#151b24]"
                  >
                    <option value="">Select Politician to Research</option>
                    {candidates.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.full_name} ({c.party?.party_abbreviation || "IND"})
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={!researchCandidateId}
                    onClick={() => handlePromiseResearch("politician")}
                    className="rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                  >
                    Research Selected Politician
                  </button>
                  <button
                    type="button"
                    onClick={() => handlePromiseResearch("all")}
                    className="rounded-md border border-[#cfc8ba] bg-white px-4 py-2 text-xs font-semibold text-[#0f2744]"
                  >
                    Batch Refresh All
                  </button>
                </div>
              </div>

              <form
                onSubmit={handleIngestPromiseSource}
                className="rounded-lg border border-[#dfd9cd] bg-white p-5 space-y-3"
              >
                <h2 className="text-sm font-bold text-[#0f2744]">
                  Ingest Article, YouTube Video Transcript, or Manifesto Text
                </h2>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                  <select
                    value={ingestCandId}
                    onChange={(e) => setIngestCandId(e.target.value)}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-xs"
                  >
                    <option value="">Speaker / Politician (or Party-only)</option>
                    {candidates.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.full_name}
                      </option>
                    ))}
                  </select>
                  <input
                    type="url"
                    required
                    value={ingestUrl}
                    onChange={(e) => setIngestUrl(e.target.value)}
                    placeholder="Source URL (YouTube / Article / PDF)"
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-xs"
                  />
                  <input
                    type="text"
                    required
                    value={ingestSourceName}
                    onChange={(e) => setIngestSourceName(e.target.value)}
                    placeholder="Source Title / Publisher"
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-xs"
                  />
                  <select
                    value={ingestType}
                    onChange={(e) => setIngestType(e.target.value as "candidate" | "party_manifesto")}
                    className="rounded-md border border-[#cfc8ba] bg-white px-3 py-2 text-xs"
                  >
                    <option value="candidate">Candidate Speech / Interview</option>
                    <option value="party_manifesto">Party Manifesto</option>
                  </select>
                </div>
                <textarea
                  rows={2}
                  value={ingestRawText}
                  onChange={(e) => setIngestRawText(e.target.value)}
                  placeholder="Optional transcript/speech excerpt (auto-fetched if YouTube or public webpage)..."
                  className="w-full rounded-md border border-[#cfc8ba] bg-white p-2.5 text-xs"
                />
                <button
                  type="submit"
                  className="rounded-md bg-[#0f2744] px-4 py-2 text-xs font-semibold text-white"
                >
                  Extract &amp; Cluster Promises
                </button>
              </form>

              <section className="rounded-lg border border-[#dfd9cd] bg-white p-5 space-y-3">
                <h2 className="text-sm font-bold text-[#0f2744]">
                  Extracted Promises Review ({promisesList.length})
                </h2>
                <div className="divide-y divide-[#efeae0]">
                  {promisesList.slice(0, 25).map((p) => (
                    <div key={p.id} className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2 font-mono text-[10px]">
                          <span className="rounded bg-[#fdf6e7] px-2 py-0.5 font-semibold text-[#c8922d]">
                            {p.promise_category}
                          </span>
                          <span className="text-[#556070]">{p.verification_status}</span>
                          {p.is_duplicate_speech && (
                            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-900">
                              duplicate speech copy
                            </span>
                          )}
                        </div>
                        <p className="text-xs font-medium text-[#111827]">{p.promise_text}</p>
                      </div>
                      <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                        <select
                          value={p.fulfillment_status}
                          onChange={(e) =>
                            handleUpdatePromise(p.id, { fulfillment_status: e.target.value })
                          }
                          className="rounded border border-[#cfc8ba] bg-white px-2 py-1 text-[11px]"
                        >
                          <option value="not_yet_evaluated">Not evaluated</option>
                          <option value="in_progress">In progress</option>
                          <option value="partially_fulfilled">Partially fulfilled</option>
                          <option value="fulfilled">Fulfilled</option>
                          <option value="not_fulfilled">Not fulfilled</option>
                          <option value="unable_to_verify">Unable to verify</option>
                        </select>
                        <button
                          type="button"
                          onClick={() =>
                            handleUpdatePromise(p.id, { verification_status: "verified_official" })
                          }
                          className="rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-[11px] font-medium text-emerald-900"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleUpdatePromise(p.id, { verification_status: "rejected" })
                          }
                          className="rounded border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-medium text-rose-900"
                        >
                          Reject
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {activeTab === "history" && (
            <div className="space-y-5">
              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <h2 className="text-sm font-bold text-[#151b24]">
                  Reported Match Issues ({feedback.length})
                </h2>
                {feedback.length === 0 ? (
                  <p className="text-xs text-[#525b68]">No match feedback reports.</p>
                ) : (
                  <div className="space-y-2">
                    {feedback.map((f) => (
                      <div
                        key={f.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#ebe6dc] bg-[#f7f5f0] p-3 text-xs"
                      >
                        <div>
                          <p className="font-semibold text-[#151b24]">
                            Expected: {f.correct_candidate_name || "N/A"} ({f.status})
                          </p>
                          <p className="text-[#525b68]">{f.notes || f.extracted_text}</p>
                        </div>
                        {f.status !== "resolved" && (
                          <button
                            type="button"
                            onClick={() => handleResolveFeedback(f.id)}
                            className="rounded bg-[#143b5d] px-3 py-1 text-xs font-semibold text-white"
                          >
                            Resolve
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="space-y-3 rounded-lg border border-[#dfd9cd] bg-white p-5">
                <h2 className="text-sm font-bold text-[#151b24]">
                  Data Change History ({history.length})
                </h2>
                {history.length === 0 ? (
                  <p className="text-xs text-[#525b68]">No data changes logged yet.</p>
                ) : (
                  <ul className="space-y-1.5 font-mono text-[11px] text-[#374151]">
                    {history.slice(0, 25).map((h) => (
                      <li key={h.id} className="rounded border border-[#ebe6dc] bg-[#f7f5f0] px-3 py-2">
                        <strong className="text-[#151b24]">
                          [{h.change_type}] {h.table_name}.{h.field_name}
                        </strong>{" "}
                        — {h.new_value} (by {h.changed_by})
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
