export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <svg
        width="32"
        height="32"
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        {/* Cápsula lavanda / rosa diagonal */}
        <rect
          x="3"
          y="10"
          width="30"
          height="11"
          rx="5.5"
          transform="rotate(-38 18 18)"
          fill="#ad99d5"
        />
        <rect
          x="3"
          y="10"
          width="17"
          height="11"
          rx="5.5"
          transform="rotate(-38 18 18)"
          fill="#f2c1ea"
        />
        {/* Cápsula lima diagonal */}
        <rect
          x="3"
          y="15"
          width="30"
          height="11"
          rx="5.5"
          transform="rotate(38 18 18)"
          fill="#dfe600"
        />
        {/* Intersección suave rosa fuerte */}
        <circle cx="18" cy="18" r="5" fill="#e793cc" fillOpacity="0.85" />
      </svg>
      {!compact && (
        <span className="text-[1.35rem] font-bold tracking-tight text-ink">
          MiEstudio
        </span>
      )}
    </div>
  );
}
