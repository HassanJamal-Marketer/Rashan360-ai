interface BrandProps {
  compact?: boolean;
  showTagline?: boolean;
  tagline?: string;
}

export function BrandMark({ size = 36 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect width="64" height="64" rx="16" fill="#14532D" />
      <path
        d="M51 32a19 19 0 1 1-5.56-13.44"
        stroke="#DCFCE7"
        strokeWidth="3.2"
        strokeLinecap="round"
      />
      <path
        d="M47 13v7h-7"
        stroke="#16A34A"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M21 29h22l-2.6 13.5a2.5 2.5 0 0 1-2.45 2H26.05a2.5 2.5 0 0 1-2.45-2L21 29Z"
        fill="#FFFFFF"
      />
      <path
        d="M26 29l3.2-6.5M38 29l-3.2-6.5"
        stroke="#DCFCE7"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M28 34v5M32 34v5M36 34v5"
        stroke="#14532D"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Brand({
  compact = false,
  showTagline = false,
  tagline = 'Every Rupee Matters. Every Household Counts.',
}: BrandProps) {
  return (
    <div className="flex items-center gap-2.5">
      <BrandMark size={compact ? 32 : 38} />
      <div className="min-w-0">
        <div className="flex items-baseline gap-1">
          <span className="truncate text-base font-bold tracking-tight text-[#14532D]">
            Rashan360
          </span>
          <span className="rounded bg-[#DCFCE7] px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#14532D]">
            AI
          </span>
        </div>
        {showTagline && !compact && (
          <p className="truncate text-[11px] text-[#64748B]">{tagline}</p>
        )}
      </div>
    </div>
  );
}
