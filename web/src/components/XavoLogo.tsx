interface XavoLogoProps {
  size?: number;
  showWordmark?: boolean;
  subtitle?: string;
}

export function XavoLogo({
  size = 34,
  showWordmark = true,
  subtitle,
}: XavoLogoProps) {
  return (
    <span className="xavo-logo-lockup">
      <svg
        width={size}
        height={size}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="xavo-logo-svg"
        aria-hidden="true"
      >
        <rect x="2" y="2" width="60" height="60" rx="16" fill="#111111" />
        <rect
          x="3"
          y="3"
          width="58"
          height="58"
          rx="15"
          stroke="#FFFFFF"
          strokeOpacity="0.14"
          strokeWidth="1.5"
        />
        {/* Crisp white architectural diagonal */}
        <path d="M44.5 16H36.8L19.5 48H27.2L44.5 16Z" fill="#FFFFFF" />
        {/* Signature acid-yellow precision crossing vector */}
        <path d="M19.5 16H27.6L44.5 48H36.4L19.5 16Z" fill="#EFF853" />
        {/* Interlocking verification nexus at center */}
        <path d="M32 27.2L36.2 32L32 36.8L27.8 32L32 27.2Z" fill="#111111" />
        <circle cx="32" cy="32" r="2.1" fill="#EFF853" />
      </svg>

      {showWordmark && (
        <span className="xavo-logo-text-group">
          <span className="xavo-wordmark">Xavo</span>
          {subtitle && <span className="xavo-wordmark-sub">{subtitle}</span>}
        </span>
      )}
    </span>
  );
}
