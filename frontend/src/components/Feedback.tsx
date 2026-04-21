export function Feedback({
  message,
  tone = "info",
}: {
  message?: string | null;
  tone?: "info" | "error";
}) {
  if (!message) return null;
  const classes =
    tone === "error"
      ? "border-red-200 bg-red-50 text-linkedin-error"
      : "border-blue-200 bg-linkedin-blue-light text-[#16437d]";

  return (
    <p className={`rounded border px-4 py-3 text-sm font-semibold ${classes}`}>
      {message}
    </p>
  );
}
