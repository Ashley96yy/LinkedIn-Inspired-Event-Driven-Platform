import { formatNumber } from "../utils/formatting";

const CHART_COLORS = ["#0a66c2", "#007d8a", "#057642", "#e7a33e", "#c0392b", "#9b59b6", "#2980b9"];

export interface ChartPoint {
  label: string;
  value: number;
  displayValue?: string;
}

interface ChartProps {
  title: string;
  data: ChartPoint[];
  emptyLabel?: string;
  subtitle?: string;
}

export function BarChart({
  title,
  data,
  emptyLabel = "No data returned yet.",
  subtitle,
}: ChartProps) {
  const max = Math.max(1, ...data.map((item) => item.value));

  return (
    <section className="linkedin-card p-5" aria-label={title}>
      <div className="mb-4 flex items-baseline justify-between gap-3">
        <h3 className="text-base font-bold text-linkedin-text">{title}</h3>
        {subtitle ? (
          <span className="text-xs font-semibold text-linkedin-muted">{subtitle}</span>
        ) : null}
      </div>
      {data.length === 0 ? (
        <p className="rounded border border-dashed border-linkedin-border bg-neutral-50 p-4 text-center text-sm font-semibold text-linkedin-muted">
          {emptyLabel}
        </p>
      ) : (
        <div className="grid gap-3">
          {data.map((item) => (
            <div
              className="grid grid-cols-[minmax(88px,0.9fr)_minmax(120px,1.5fr)_minmax(54px,auto)] items-center gap-3 max-sm:grid-cols-1"
              key={item.label}
            >
              <span className="truncate text-sm font-semibold text-linkedin-muted">
                {item.label}
              </span>
              <span className="h-3 overflow-hidden rounded-full bg-neutral-200">
                <span
                  className="block h-full rounded-full bg-gradient-to-r from-linkedin-blue to-linkedin-teal"
                  style={{ width: `${Math.max(4, (item.value / max) * 100)}%` }}
                />
              </span>
              <strong className="text-right text-sm text-linkedin-text max-sm:text-left">
                {item.displayValue ?? formatNumber(item.value)}
              </strong>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function LineChart({
  title,
  data,
  emptyLabel = "No data returned yet.",
  subtitle,
}: ChartProps) {
  if (data.length === 0) {
    return (
      <section className="linkedin-card p-5" aria-label={title}>
        <div className="mb-4 flex items-baseline justify-between gap-3">
          <h3 className="text-base font-bold text-linkedin-text">{title}</h3>
        </div>
        <p className="rounded border border-dashed border-linkedin-border bg-neutral-50 p-4 text-center text-sm font-semibold text-linkedin-muted">
          {emptyLabel}
        </p>
      </section>
    );
  }

  const W = 400;
  const H = 160;
  const pad = { top: 12, right: 12, bottom: 28, left: 36 };
  const cW = W - pad.left - pad.right;
  const cH = H - pad.top - pad.bottom;
  const maxVal = Math.max(1, ...data.map((d) => d.value));

  const pts = data.map((d, i) => ({
    x: pad.left + (data.length < 2 ? cW / 2 : (i / (data.length - 1)) * cW),
    y: pad.top + cH - (d.value / maxVal) * cH,
    label: d.label,
    value: d.value,
  }));

  const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");

  const step = Math.ceil(data.length / 6);

  return (
    <section className="linkedin-card p-5" aria-label={title}>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h3 className="text-base font-bold text-linkedin-text">{title}</h3>
        {subtitle ? (
          <span className="text-xs font-semibold text-linkedin-muted">{subtitle}</span>
        ) : null}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        <line
          stroke="#e0e0e0"
          x1={pad.left}
          x2={pad.left}
          y1={pad.top}
          y2={pad.top + cH}
        />
        <line
          stroke="#e0e0e0"
          x1={pad.left}
          x2={pad.left + cW}
          y1={pad.top + cH}
          y2={pad.top + cH}
        />
        <text dominantBaseline="hanging" fill="#999" fontSize={8} textAnchor="end" x={pad.left - 3} y={pad.top}>
          {formatNumber(maxVal)}
        </text>
        <text dominantBaseline="hanging" fill="#999" fontSize={8} textAnchor="end" x={pad.left - 3} y={pad.top + cH - 8}>
          0
        </text>
        <path d={pathD} fill="none" stroke="#0a66c2" strokeLinejoin="round" strokeWidth={2} />
        {pts.map((p, i) => (
          <circle cx={p.x} cy={p.y} fill="#0a66c2" key={i} r={3} />
        ))}
        {pts
          .filter((_, i) => i % step === 0 || i === pts.length - 1)
          .map((p, i) => (
            <text
              dominantBaseline="hanging"
              fill="#999"
              fontSize={7}
              key={i}
              textAnchor="middle"
              x={p.x}
              y={pad.top + cH + 5}
            >
              {p.label.length > 5 ? p.label.slice(-5) : p.label}
            </text>
          ))}
      </svg>
    </section>
  );
}

export function PieChart({
  title,
  data,
  emptyLabel = "No data returned yet.",
  subtitle,
}: ChartProps) {
  const total = data.reduce((s, d) => s + d.value, 0);

  if (data.length === 0 || total === 0) {
    return (
      <section className="linkedin-card p-5" aria-label={title}>
        <div className="mb-4 flex items-baseline justify-between gap-3">
          <h3 className="text-base font-bold text-linkedin-text">{title}</h3>
        </div>
        <p className="rounded border border-dashed border-linkedin-border bg-neutral-50 p-4 text-center text-sm font-semibold text-linkedin-muted">
          {emptyLabel}
        </p>
      </section>
    );
  }

  const cx = 80;
  const cy = 80;
  const R = 62;
  const r = 36;
  let angle = -Math.PI / 2;

  const slices = data.map((d, i) => {
    const sweep = (d.value / total) * 2 * Math.PI;
    const a0 = angle;
    const a1 = angle + sweep;
    angle = a1;
    const large = sweep > Math.PI ? 1 : 0;
    const x0 = cx + R * Math.cos(a0);
    const y0 = cy + R * Math.sin(a0);
    const x1 = cx + R * Math.cos(a1);
    const y1 = cy + R * Math.sin(a1);
    const ix0 = cx + r * Math.cos(a1);
    const iy0 = cy + r * Math.sin(a1);
    const ix1 = cx + r * Math.cos(a0);
    const iy1 = cy + r * Math.sin(a0);
    return {
      path: `M ${x0} ${y0} A ${R} ${R} 0 ${large} 1 ${x1} ${y1} L ${ix0} ${iy0} A ${r} ${r} 0 ${large} 0 ${ix1} ${iy1} Z`,
      color: CHART_COLORS[i % CHART_COLORS.length],
      label: d.label,
      value: d.value,
      pct: Math.round((d.value / total) * 100),
    };
  });

  return (
    <section className="linkedin-card p-5" aria-label={title}>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h3 className="text-base font-bold text-linkedin-text">{title}</h3>
        {subtitle ? (
          <span className="text-xs font-semibold text-linkedin-muted">{subtitle}</span>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-6">
        <svg className="w-40 shrink-0" viewBox="0 0 160 160">
          {slices.map((s, i) => (
            <path d={s.path} fill={s.color} key={i} />
          ))}
          <text
            dominantBaseline="middle"
            fill="#333"
            fontSize={13}
            fontWeight="bold"
            textAnchor="middle"
            x={cx}
            y={cy - 4}
          >
            {formatNumber(total)}
          </text>
          <text
            dominantBaseline="middle"
            fill="#888"
            fontSize={8}
            textAnchor="middle"
            x={cx}
            y={cy + 9}
          >
            total
          </text>
        </svg>
        <div className="grid gap-2">
          {slices.map((s, i) => (
            <div className="flex items-center gap-2 text-xs" key={i}>
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: s.color }}
              />
              <span className="font-semibold text-linkedin-muted">{s.label}</span>
              <span className="ml-auto pl-4 font-bold text-linkedin-text">
                {s.value}
                <span className="ml-1 font-normal text-linkedin-muted">({s.pct}%)</span>
              </span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function MetricTile({
  label,
  value,
  subtext,
}: {
  label: string;
  value: string | number;
  subtext?: string;
}) {
  return (
    <div className="linkedin-card min-h-24 border-l-4 border-l-linkedin-blue p-5">
      <span className="text-sm font-semibold text-linkedin-muted">{label}</span>
      <strong className="mt-2 block text-3xl leading-none text-linkedin-text">
        {value}
      </strong>
      {subtext ? (
        <small className="mt-2 block text-xs font-semibold text-linkedin-muted">
          {subtext}
        </small>
      ) : null}
    </div>
  );
}
