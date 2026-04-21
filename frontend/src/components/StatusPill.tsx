import { humanize, statusTone } from "../utils/formatting";

const tones: Record<string, string> = {
  good: "bg-emerald-50 text-linkedin-success",
  active: "bg-linkedin-blue-light text-linkedin-blue",
  danger: "bg-red-50 text-linkedin-error",
  neutral: "bg-amber-50 text-linkedin-amber",
};

export function StatusPill({ status }: { status?: string | null }) {
  const tone = statusTone(status);
  return (
    <span
      className={`inline-flex min-h-7 items-center justify-center rounded-full px-3 text-xs font-bold ${tones[tone] ?? tones.neutral}`}
    >
      {humanize(status)}
    </span>
  );
}
