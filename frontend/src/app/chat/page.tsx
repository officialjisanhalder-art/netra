"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import NetraChatWorkspace from "@/components/NetraChatWorkspace";
import { BRANDING } from "@/lib/branding";

function ChatPageInner() {
  const sp = useSearchParams();
  const candId = Number(sp.get("candidate_id") || 0) || null;
  const compareRaw = sp.get("compare_id") || "";
  const compareIds = compareRaw
    .split(",")
    .map((x) => Number(x.trim()))
    .filter((x) => x > 0);
  const initialQ = sp.get("q") || "";

  return (
    <div className="mx-auto max-w-5xl space-y-5 px-3 py-5 sm:px-6 sm:py-8">
      <div className="space-y-1">
        <span className="font-mono text-[10px] font-semibold uppercase tracking-widest text-[#b78223]">
          {BRANDING.appName} • RAG Voter Research Console
        </span>
        <h1 className="font-editorial text-2xl font-bold text-[#0f2744] sm:text-4xl">
          {BRANDING.products.ai}
        </h1>
        <p className="text-xs text-[#475569] sm:text-sm">
          Ask source-cited civic questions in English, हिन्दी, or বাংলা across candidate affidavits, elections, parliamentary records, and {BRANDING.products.promiseIntelligence}.
        </p>
      </div>

      <NetraChatWorkspace
        initialCandidateId={candId}
        initialCompareIds={compareIds}
        initialPrompt={initialQ}
      />
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-5xl p-6">
          <div className="h-96 animate-pulse rounded-2xl bg-[#efe7d8]" />
        </div>
      }
    >
      <ChatPageInner />
    </Suspense>
  );
}
