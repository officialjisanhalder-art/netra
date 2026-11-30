"use client";

import { useState } from "react";

export default function CandidateAvatar({
  src,
  name,
  className = "h-14 w-14 rounded-lg",
  textClassName = "text-xl",
}: {
  src: string | null | undefined;
  name: string;
  className?: string;
  textClassName?: string;
}) {
  const [failed, setFailed] = useState(false);

  if (!src || failed) {
    return (
      <span
        className={`flex shrink-0 items-center justify-center border border-[#e7d5af] bg-[#fdf6e7] font-editorial font-bold text-[#0f2744] ${className} ${textClassName}`}
      >
        {(name || "?").charAt(0)}
      </span>
    );
  }

  return (
    <img
      src={src}
      alt={name}
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className={`shrink-0 border border-[#e6dfd1] bg-[#fdf6e7] object-cover ${className}`}
    />
  );
}
