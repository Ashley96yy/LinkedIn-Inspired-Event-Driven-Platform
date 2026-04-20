import { formatNumber } from "../utils/formatting";

export interface ChartPoint {
  label: string;
  value: number;
}

interface ChartProps {
  title: string;
  data: ChartPoint[];
  emptyLabel?: string;
  valueLabel?: string;
}

export function BarChart({
  title,
  data,
  emptyLabel = "No data returned yet.",
  valueLabel,
}: ChartProps) {
  const max = Math.max(1, ...data.map((item) => item.value));

  return (
    <section className="chart-panel" aria-label={title}>
      <div className="chart-heading">
        <h3>{title}</h3>
        {valueLabel ? <span>{valueLabel}</span> : null}
      </div>
      {data.length === 0 ? (
        <p className="empty-state">{emptyLabel}</p>
      ) : (
        <div className="bar-list">
          {data.map((item) => (
            <div className="bar-row" key={item.label}>
              <span className="bar-label" title={item.label}>
                {item.label}
              </span>
              <span className="bar-track">
                <span
                  className="bar-fill"
                  style={{ width: `${Math.max(4, (item.value / max) * 100)}%` }}
                />
              </span>
              <strong>{formatNumber(item.value)}</strong>
            </div>
          ))}
        </div>
      )}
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
    <div className="metric-tile">
      <span>{label}</span>
      <strong>{value}</strong>
      {subtext ? <small>{subtext}</small> : null}
    </div>
  );
}
