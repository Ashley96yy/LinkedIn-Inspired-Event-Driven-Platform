export function shortId(id?: string | null): string {
  if (!id) return "n/a";
  return id.length <= 10 ? id : `${id.slice(0, 8)}...`;
}

export function formatDate(value?: string | null): string {
  if (!value) return "Not available";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function formatNumber(value?: number | null): string {
  return new Intl.NumberFormat().format(value ?? 0);
}

export function formatCurrencyRange(
  min?: number | null,
  max?: number | null,
  currency = "USD",
): string {
  const formatter = new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  });
  if (min && max) return `${formatter.format(min)} - ${formatter.format(max)}`;
  if (min) return `${formatter.format(min)}+`;
  if (max) return `Up to ${formatter.format(max)}`;
  return "Salary not listed";
}

export function humanize(value?: string | null): string {
  if (!value) return "Not specified";
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (letter: string) => letter.toUpperCase());
}

export function statusTone(status?: string | null): string {
  const normalized = (status ?? "").toLowerCase();
  if (["offer", "approved", "completed", "open"].includes(normalized)) return "good";
  if (["interview", "reviewing", "awaiting_approval", "queued", "running"].includes(normalized)) {
    return "active";
  }
  if (["rejected", "failed", "closed"].includes(normalized)) return "danger";
  return "neutral";
}

export function truncate(value: string, length = 180): string {
  if (value.length <= length) return value;
  return `${value.slice(0, length - 3)}...`;
}

export function formatLocation(location?: string | null): string {
  if (!location) return "Location not listed";
  try {
    const parsed = JSON.parse(location) as Record<string, string>;
    const parts = [parsed.city, parsed.state, parsed.country].filter(Boolean);
    return parts.length > 0 ? parts.join(", ") : location;
  } catch {
    return location;
  }
}

export function displayNameFromEmail(email: string): string {
  const local = email.split("@")[0] || email;
  return humanize(local.replace(/[._-]+/g, " "));
}
