const TONE_STYLES = {
  critical: "border-[#d9d9d9] text-[#eeeeee] font-bold",
  high: "border-[#d9d9d9] text-[#eeeeee] font-bold",
  medium: "border-[#505050] text-[#b4b4b4]",
  low: "border-[#202020] text-[#606060]",
  verified: "border-[#3a3a3a] text-[#eeeeee]",
  default: "border-[#3a3a3a] text-[#b4b4b4]",
};

function resolveTone(tone, level) {
  if (tone) return tone;
  const normalized = String(level || "").trim().toUpperCase();
  if (normalized === "CRITICAL") return "critical";
  if (normalized === "HIGH") return "high";
  if (normalized === "MEDIUM") return "medium";
  if (normalized === "LOW") return "low";
  if (
    normalized === "VERIFIED" ||
    normalized === "SUPPORTED" ||
    normalized === "COMPLETE"
  ) {
    return "verified";
  }
  return "default";
}

export default function AxiomTag({ label, tone, level, className = "" }) {
  const resolved = resolveTone(tone, level);
  const style = TONE_STYLES[resolved] || TONE_STYLES.default;
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-[2px] bg-[#111111] border font-mono text-[12px] leading-[1.4] uppercase tracking-normal ${style} ${className}`}
    >
      [{label}]
    </span>
  );
}
