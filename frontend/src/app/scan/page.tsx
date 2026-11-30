"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { deleteScanImage, fetchCandidate, scanPoster, submitMatchFeedback } from "@/lib/api";
import { CandidateReportCard, ScanResponse } from "@/lib/types";
import VerificationBadge from "@/components/VerificationBadge";
import { BRANDING } from "@/lib/branding";
import {
  ArrowRightIcon,
  CameraIcon,
  CloudUploadIcon,
  ExternalLinkIcon,
  RotateIcon,
  ScaleIcon,
  UploadIcon,
} from "@/components/Icons";

async function prepareImageForUpload(file: File, rotateDeg: number): Promise<File> {
  return new Promise((resolve) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    img.onload = () => {
      try {
        const maxDim = 1600;
        let w = img.naturalWidth || img.width;
        let h = img.naturalHeight || img.height;
        if (Math.max(w, h) > maxDim) {
          const scale = maxDim / Math.max(w, h);
          w = Math.round(w * scale);
          h = Math.round(h * scale);
        }

        const swap = rotateDeg % 180 !== 0;
        const canvas = document.createElement("canvas");
        canvas.width = swap ? h : w;
        canvas.height = swap ? w : h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          URL.revokeObjectURL(objectUrl);
          resolve(file);
          return;
        }
        ctx.translate(canvas.width / 2, canvas.height / 2);
        ctx.rotate((rotateDeg * Math.PI) / 180);
        ctx.drawImage(img, -w / 2, -h / 2, w, h);

        canvas.toBlob(
          (blob) => {
            URL.revokeObjectURL(objectUrl);
            if (!blob) {
              resolve(file);
              return;
            }
            resolve(new File([blob], "poster.jpg", { type: "image/jpeg" }));
          },
          "image/jpeg",
          0.88
        );
      } catch {
        URL.revokeObjectURL(objectUrl);
        resolve(file);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      resolve(file);
    };
    img.src = objectUrl;
  });
}

function ScanWorkspace() {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const nativeCameraInputRef = useRef<HTMLInputElement | null>(null);

  const [cameraActive, setCameraActive] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [rotateDeg, setRotateDeg] = useState(0);
  const [language, setLanguage] = useState("auto");
  const [keepImage, setKeepImage] = useState(false);
  const [manualText, setManualText] = useState("");
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState<ScanResponse | null>(null);
  const [selectedReportCard, setSelectedReportCard] = useState<CandidateReportCard | null>(null);
  const [loadingCard, setLoadingCard] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showFeedback, setShowFeedback] = useState(false);
  const [feedbackName, setFeedbackName] = useState("");
  const [feedbackNotes, setFeedbackNotes] = useState("");
  const [feedbackSent, setFeedbackSent] = useState(false);

  useEffect(() => {
    return () => stopCamera();
  }, []);

  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      nativeCameraInputRef.current?.click();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraActive(true);
    } catch {
      nativeCameraInputRef.current?.click();
    }
  }

  function stopCamera() {
    const stream = videoRef.current?.srcObject as MediaStream | null;
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      if (videoRef.current) videoRef.current.srcObject = null;
    }
    setCameraActive(false);
  }

  function capturePhoto() {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        applySelectedFile(new File([blob], "captured-poster.jpg", { type: "image/jpeg" }));
        stopCamera();
      },
      "image/jpeg",
      0.9
    );
  }

  function applySelectedFile(file: File) {
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setRotateDeg(0);
    setManualText("");
    setResult(null);
    setSelectedReportCard(null);
    setError(null);
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) applySelectedFile(file);
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file && file.type.startsWith("image/")) {
      applySelectedFile(file);
    }
  }

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile && !manualText.trim()) {
      setError("Upload or capture a poster image, or enter poster text below.");
      return;
    }
    setScanning(true);
    setError(null);
    setFeedbackSent(false);
    try {
      const fd = new FormData();
      if (selectedFile) {
        const prepared = await prepareImageForUpload(selectedFile, rotateDeg);
        fd.append("image", prepared);
      }
      fd.append("language", language);
      fd.append("rotate", "0");
      fd.append("keep_image", String(keepImage));
      if (manualText.trim()) fd.append("manual_text", manualText.trim());

      const res = await scanPoster(fd);
      setResult(res);
      setSelectedReportCard(null);
      if (!manualText.trim() && res.extracted.raw_text) {
        setManualText(res.extracted.raw_text);
      }
      if (res.matches.length > 0 && res.matches[0].confidence >= 45) {
        loadReportCardPreview(res.matches[0].candidate.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze poster");
    } finally {
      setScanning(false);
    }
  }

  async function loadReportCardPreview(candidateId: number) {
    setLoadingCard(true);
    try {
      const cardRes = await fetchCandidate(candidateId);
      setSelectedReportCard(cardRes.candidate);
    } catch {
      // ignore preview error
    } finally {
      setLoadingCard(false);
    }
  }

  async function handleDeleteImage() {
    if (!result?.scan_id) return;
    try {
      await deleteScanImage(result.scan_id);
      setResult({ ...result, scan_id: null });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete image");
    }
  }

  async function handleSendFeedback(e: React.FormEvent) {
    e.preventDefault();
    try {
      await submitMatchFeedback({
        extracted_text: result?.extracted.raw_text || manualText,
        suggested_candidate_id: result?.matches[0]?.candidate.id || null,
        correct_candidate_name: feedbackName,
        notes: feedbackNotes,
      });
      setFeedbackSent(true);
      setShowFeedback(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit feedback");
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-8 px-4 py-8 sm:px-6">
      <div className="space-y-1.5 text-center">
        <p className="font-mono text-[10px] font-semibold uppercase tracking-widest text-[#b78223]">
          {BRANDING.appName} • Optical &amp; Facial Identification
        </p>
        <h1 className="font-editorial text-3xl font-bold text-[#0f2744] sm:text-4xl">
          {BRANDING.products.scan}
        </h1>
        <p className="text-sm text-[#475569]">
          Upload a campaign poster or take a photo to match leaders via OCR &amp; face recognition.
        </p>
      </div>

      {/* Clean Upload Card matching mockup */}
      <form
        onSubmit={handleAnalyze}
        className="space-y-5 rounded-2xl border border-[#e6dfd1] bg-white p-6 shadow-xs sm:p-8"
      >
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${
            dragOver
              ? "border-[#c8922d] bg-[#fdf6e7]"
              : "border-[#d5cbb9] bg-[#fbf8f1]/50"
          }`}
        >
          <CloudUploadIcon className="h-12 w-12 text-[#0f2744]/80" />
          <p className="mt-3 text-base font-medium text-[#0f2744]">Drag &amp; drop your image here</p>
          <p className="my-2 text-xs text-[#64748b]">or</p>

          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={startCamera}
              className="inline-flex items-center gap-2 rounded-md bg-[#0f2744] px-4 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-[#193961]"
            >
              <CameraIcon className="h-4 w-4" />
              <span>Take Photo</span>
            </button>

            <input
              ref={nativeCameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              onChange={handleFileChange}
              className="hidden"
            />

            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md border border-[#cfc5b2] bg-white px-4 py-2.5 text-xs font-semibold text-[#0f2744] transition hover:bg-[#f5efe3]">
              <UploadIcon className="h-4 w-4" />
              <span>Choose File</span>
              <input
                type="file"
                accept="image/*"
                onChange={handleFileChange}
                className="hidden"
              />
            </label>
          </div>

          <p className="mt-4 font-mono text-[11px] text-[#64748b]">
            Supported formats: JPG, PNG, WEBP | Max size: 25MB • EN / HI / BN scripts
          </p>
        </div>

        {/* Live Camera Video */}
        <div className={cameraActive ? "space-y-3" : "hidden"}>
          <video
            ref={videoRef}
            playsInline
            className="max-h-80 w-full rounded-lg border border-[#d5cbb9] bg-black object-contain"
          />
          <div className="flex gap-2">
            <button
              type="button"
              onClick={capturePhoto}
              className="flex-1 rounded-md bg-emerald-700 py-2.5 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              Capture Frame
            </button>
            <button
              type="button"
              onClick={stopCamera}
              className="rounded-md border border-[#cfc5b2] bg-white px-4 py-2.5 text-xs font-semibold text-[#0f2744]"
            >
              Cancel
            </button>
          </div>
        </div>
        <canvas ref={canvasRef} className="hidden" />

        {/* Preview + Rotate */}
        {previewUrl && !cameraActive && (
          <div className="space-y-2 rounded-xl border border-[#e6dfd1] bg-[#fbf8f1] p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs text-[#475569]">
                Poster Preview ({rotateDeg}°)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setRotateDeg((d) => (d + 90) % 360)}
                  className="inline-flex items-center gap-1 rounded border border-[#cfc5b2] bg-white px-2.5 py-1 text-xs font-medium text-[#0f2744]"
                >
                  <RotateIcon className="h-3.5 w-3.5" />
                  <span>Rotate</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFile(null);
                    setPreviewUrl(null);
                  }}
                  className="rounded border border-rose-200 bg-white px-2.5 py-1 text-xs font-medium text-rose-800"
                >
                  Remove
                </button>
              </div>
            </div>
            <div className="flex justify-center overflow-hidden rounded-lg bg-white p-2">
              <img
                src={previewUrl}
                alt="Poster preview"
                style={{ transform: `rotate(${rotateDeg}deg)` }}
                className="max-h-60 object-contain transition-transform"
              />
            </div>
          </div>
        )}

        {/* Language & Optional Text Override */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="poster-lang" className="block text-xs font-semibold text-[#0f2744]">
              Poster Language
            </label>
            <select
              id="poster-lang"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="mt-1 w-full rounded-md border border-[#d5cbb9] bg-white px-3 py-2 text-xs text-[#111827]"
            >
              <option value="auto">Auto (EN / HI / BN)</option>
              <option value="en">English</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="bn">Bengali (বাংলা)</option>
            </select>
          </div>
          <div className="sm:col-span-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-[#0f2744]">
                Poster Text (OCR output or manual text)
              </label>
              <button
                type="button"
                onClick={() =>
                  setManualText("Vote for Narendra Modi\nBharatiya Janata Party (BJP)\nVaranasi 2024")
                }
                className="text-[11px] font-medium text-[#c8922d] underline"
              >
                Load sample text
              </button>
            </div>
            <textarea
              rows={2}
              value={manualText}
              onChange={(e) => setManualText(e.target.value)}
              placeholder="OCR reads text automatically from your poster, or type/paste text here..."
              className="mt-1 w-full rounded-md border border-[#d5cbb9] bg-white p-2.5 text-xs text-[#111827]"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-[#556070]">
            <input
              type="checkbox"
              checked={keepImage}
              onChange={(e) => setKeepImage(e.target.checked)}
              className="rounded border-[#d5cbb9]"
            />
            <span>Temporarily keep uploaded image on server (off by default)</span>
          </label>

          <button
            type="submit"
            disabled={scanning}
            className="rounded-md bg-[#0f2744] px-6 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-[#193961] disabled:opacity-60"
          >
            {scanning ? "Analyzing Poster..." : "Analyze Poster & Show Report Card"}
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
            {error}
          </div>
        )}
      </form>

      {/* Results & Inline Report Card */}
      {result && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-[#e6dfd1] bg-white p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#efe7d8] pb-3">
              <div>
                <h2 className="font-editorial text-xl font-bold text-[#0f2744]">
                  Extracted Information &amp; Matches ({result.matches.length})
                </h2>
                <p className="font-mono text-[11px] text-[#556070]">
                  OCR: {result.ocr_engine}
                  {result.face_recognition?.enabled
                    ? ` • Face Recognition: ${result.face_recognition.faces_detected} face(s) detected, ${result.face_recognition.face_matches_count} match(es)`
                    : ""}
                </p>
              </div>
              {result.scan_id && (
                <button
                  type="button"
                  onClick={handleDeleteImage}
                  className="rounded border border-rose-200 bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-800"
                >
                  Delete Uploaded Image
                </button>
              )}
            </div>

            {result.ocr_warning && (
              <p className="rounded border border-[#e7d5af] bg-[#fdf6e7] p-3 text-xs text-[#556070]">
                {result.ocr_warning}
              </p>
            )}

            <div className="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-4">
              <div className="rounded-lg bg-[#fbf8f1] p-2.5">
                <span className="block text-[10px] uppercase text-[#556070]">Names</span>
                <span className="font-semibold text-[#0f2744]">
                  {result.extracted.candidate_names.join(", ") || "None"}
                </span>
              </div>
              <div className="rounded-lg bg-[#fbf8f1] p-2.5">
                <span className="block text-[10px] uppercase text-[#556070]">Party</span>
                <span className="font-semibold text-[#0f2744]">
                  {result.extracted.parties.map((p) => p.party_name).join(", ") || "None"}
                </span>
              </div>
              <div className="rounded-lg bg-[#fbf8f1] p-2.5">
                <span className="block text-[10px] uppercase text-[#556070]">Constituency</span>
                <span className="font-semibold text-[#0f2744]">
                  {result.extracted.constituencies.join(", ") || "None"}
                </span>
              </div>
              <div className="rounded-lg bg-[#fbf8f1] p-2.5">
                <span className="block text-[10px] uppercase text-[#556070]">Year</span>
                <span className="font-mono font-semibold text-[#0f2744]">
                  {result.extracted.election_years.join(", ") || "None"}
                </span>
              </div>
            </div>

            {result.matches.length === 0 ? (
              <div className="rounded-lg bg-[#fbf8f1] p-4 text-xs text-[#475569] space-y-2">
                <p className="font-semibold text-[#0f2744]">
                  No verified candidate match found locally.
                </p>
                <div className="flex flex-wrap gap-3 font-medium">
                  <a href="https://affidavit.eci.gov.in/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#0f2744] underline">
                    <span>ECI Affidavit Portal</span>
                    <ExternalLinkIcon className="h-3 w-3" />
                  </a>
                  <a href="https://www.myneta.info/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#0f2744] underline">
                    <span>ADR / MyNeta</span>
                    <ExternalLinkIcon className="h-3 w-3" />
                  </a>
                </div>
              </div>
            ) : (
              <div className="space-y-2.5">
                {result.matches.map((m) => (
                  <div
                    key={m.candidate.id}
                    className="flex flex-col justify-between gap-3 rounded-xl border border-[#e6dfd1] p-3.5 sm:flex-row sm:items-center"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-editorial text-base font-bold text-[#0f2744]">
                          {m.candidate.full_name}
                        </span>
                        <span className="rounded-full border border-[#e7d5af] bg-[#fdf6e7] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#c8922d]">
                          {m.confidence}% ({m.confidence_label})
                        </span>
                        <VerificationBadge status={m.candidate.verification_status} />
                      </div>
                      <p className="text-xs text-[#556070]">
                        {m.candidate.party?.party_name || "Independent"} •{" "}
                        {m.candidate.constituency?.constituency_name || m.candidate.state} • Signals:{" "}
                        {m.matched_signals.join(", ")}
                      </p>
                    </div>
                    <div className="flex shrink-0 gap-2">
                      <button
                        type="button"
                        onClick={() => loadReportCardPreview(m.candidate.id)}
                        className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                          selectedReportCard?.id === m.candidate.id
                            ? "bg-emerald-800 text-white"
                            : "border border-[#cfc5b2] bg-white text-[#0f2744]"
                        }`}
                      >
                        {selectedReportCard?.id === m.candidate.id ? "Showing Report" : "Confirm"}
                      </button>
                      <button
                        type="button"
                        onClick={() => router.push(`/candidates/${m.candidate.id}`)}
                        className="inline-flex items-center gap-1 rounded-md bg-[#0f2744] px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        <span>Full Profile</span>
                        <ArrowRightIcon className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="border-t border-[#efe7d8] pt-2">
              {feedbackSent ? (
                <p className="text-xs font-medium text-emerald-800">
                  Match feedback logged for admin review.
                </p>
              ) : !showFeedback ? (
                <button
                  type="button"
                  onClick={() => setShowFeedback(true)}
                  className="text-xs font-medium text-[#556070] underline"
                >
                  Wrong match? Report issue
                </button>
              ) : (
                <form onSubmit={handleSendFeedback} className="mt-2 space-y-2 rounded-lg bg-[#fbf8f1] p-3">
                  <input
                    type="text"
                    required
                    value={feedbackName}
                    onChange={(e) => setFeedbackName(e.target.value)}
                    placeholder="Expected candidate name"
                    className="w-full rounded border border-[#d5cbb9] bg-white px-3 py-1.5 text-xs"
                  />
                  <input
                    type="text"
                    value={feedbackNotes}
                    onChange={(e) => setFeedbackNotes(e.target.value)}
                    placeholder="Notes (optional)"
                    className="w-full rounded border border-[#d5cbb9] bg-white px-3 py-1.5 text-xs"
                  />
                  <div className="flex gap-2">
                    <button type="submit" className="rounded bg-[#0f2744] px-3 py-1 text-xs font-semibold text-white">
                      Submit
                    </button>
                    <button type="button" onClick={() => setShowFeedback(false)} className="rounded border px-3 py-1 text-xs">
                      Cancel
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>

          {loadingCard && <div className="h-44 animate-pulse rounded-2xl bg-[#efe7d8]" />}

          {selectedReportCard && !loadingCard && (
            <div className="rounded-2xl border-2 border-[#0f2744] bg-white p-6 space-y-4 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#efe7d8] pb-3">
                <div className="flex items-center gap-3.5">
                  {selectedReportCard.photograph_url && (
                    <img
                      src={selectedReportCard.photograph_url}
                      alt={selectedReportCard.full_name}
                      className="h-16 w-16 rounded-lg border border-[#e7d5af] object-cover"
                    />
                  )}
                  <div>
                    <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#c8922d]">
                      Confirmed {BRANDING.products.reportCard}
                    </span>
                    <h3 className="font-editorial text-2xl font-bold text-[#0f2744]">
                      {selectedReportCard.full_name}
                    </h3>
                    <p className="text-xs text-[#556070]">
                      {selectedReportCard.party
                        ? `${selectedReportCard.party.party_name} (${selectedReportCard.party.party_abbreviation})`
                        : "Independent"}{" "}
                      • {selectedReportCard.constituency?.constituency_name || selectedReportCard.state}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Link
                    href={`/chat?candidate_id=${selectedReportCard.id}`}
                    className="inline-flex items-center gap-1 rounded-md border border-[#c8922d] bg-[#fdf6e7] px-3 py-1.5 text-xs font-semibold text-[#0f2744] hover:bg-[#f6ead0]"
                  >
                    <span>Ask {BRANDING.products.ai} →</span>
                  </Link>
                  <Link
                    href={`/compare?a=${selectedReportCard.id}`}
                    className="inline-flex items-center gap-1 rounded-md border border-[#cfc5b2] bg-white px-3 py-1.5 text-xs font-semibold text-[#0f2744]"
                  >
                    <ScaleIcon className="h-3.5 w-3.5" />
                    <span>{BRANDING.products.compare}</span>
                  </Link>
                  <Link
                    href={`/candidates/${selectedReportCard.id}`}
                    className="inline-flex items-center gap-1 rounded-md bg-[#0f2744] px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    <span>Open Full Report</span>
                    <ArrowRightIcon className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg bg-[#fbf8f1] p-3">
                  <span className="block text-[11px] text-[#556070]">Education</span>
                  <span className="mt-0.5 block text-xs font-semibold text-[#0f2744]">
                    {selectedReportCard.latest_affidavit?.education ||
                      selectedReportCard.education_records?.[0]?.institution ||
                      "Not available"}
                  </span>
                </div>
                <div className="rounded-lg bg-[#fbf8f1] p-3">
                  <span className="block text-[11px] text-[#556070]">Declared Assets</span>
                  <span className="mt-0.5 block font-mono text-xs font-semibold text-[#0f2744]">
                    {selectedReportCard.latest_affidavit?.declared_assets || "Not verified"}
                  </span>
                </div>
                <div className="rounded-lg bg-[#fbf8f1] p-3">
                  <span className="block text-[11px] text-[#556070]">Criminal Disclosures</span>
                  <span className="mt-0.5 block text-xs font-semibold text-[#0f2744]">
                    {selectedReportCard.latest_affidavit
                      ? `${selectedReportCard.latest_affidavit.criminal_case_summary.total_declared} (${selectedReportCard.latest_affidavit.criminal_case_summary.pending_count} pending)`
                      : "Not verified"}
                  </span>
                </div>
                <div className="rounded-lg bg-[#fbf8f1] p-3">
                  <span className="block text-[11px] text-[#556070]">Parliamentary Attendance</span>
                  <span className="mt-0.5 block font-mono text-xs font-semibold text-[#0f2744]">
                    {selectedReportCard.parliamentary_record?.attendance_percentage != null
                      ? `${selectedReportCard.parliamentary_record.attendance_percentage}%`
                      : "No record"}
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ScanPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-4xl p-8"><div className="h-72 animate-pulse rounded-xl bg-[#efe7d8]" /></div>}>
      <ScanWorkspace />
    </Suspense>
  );
}
