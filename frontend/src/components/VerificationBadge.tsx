import { VerificationStatus } from "@/lib/types";

const CONFIG: Record<
  VerificationStatus,
  { label: string; dot: string; classes: string }
> = {
  verified_official: {
    label: "ECI / Sansad Verified",
    dot: "bg-emerald-600",
    classes: "bg-emerald-50/80 text-emerald-900 border-emerald-200/80",
  },
  secondary_public: {
    label: "Secondary Public Source",
    dot: "bg-sky-600",
    classes: "bg-sky-50/80 text-sky-900 border-sky-200/80",
  },
  awaiting_verification: {
    label: "Awaiting Verification",
    dot: "bg-amber-600",
    classes: "bg-amber-50/80 text-amber-900 border-amber-200/80",
  },
};

export default function VerificationBadge({ status }: { status: VerificationStatus }) {
  const cfg = CONFIG[status] || CONFIG.awaiting_verification;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-medium tracking-tight ${cfg.classes}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} />
      {cfg.label}
    </span>
  );
}
