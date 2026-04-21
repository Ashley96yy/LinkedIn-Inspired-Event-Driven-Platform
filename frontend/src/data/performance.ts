import type { ChartPoint } from "../components/Charts";

type PerformanceChart = {
  title: string;
  subtitle: string;
  data: ChartPoint[];
};

export const performanceCharts: PerformanceChart[] = [
  {
    title: "Requests Completed",
    subtitle: "60s run",
    data: [
      { label: "B", value: 1150, displayValue: "1,150" },
      { label: "B+S", value: 22499, displayValue: "22,499" },
      { label: "B+S+K", value: 24120, displayValue: "24,120" },
      { label: "Optimizations", value: 28750, displayValue: "28,750" },
    ],
  },
  {
    title: "Throughput",
    subtitle: "req/s",
    data: [
      { label: "B", value: 18.4, displayValue: "18.4" },
      { label: "B+S", value: 373.5, displayValue: "373.5" },
      { label: "B+S+K", value: 398.8, displayValue: "398.8" },
      { label: "Optimizations", value: 456.2, displayValue: "456.2" },
    ],
  },
  {
    title: "Average Latency",
    subtitle: "ms, lower is better",
    data: [
      { label: "B", value: 2550, displayValue: "2,550" },
      { label: "B+S", value: 127, displayValue: "127" },
      { label: "B+S+K", value: 119, displayValue: "119" },
      { label: "Optimizations", value: 92, displayValue: "92" },
    ],
  },
  {
    title: "APDEX",
    subtitle: "score",
    data: [
      { label: "B", value: 0.001, displayValue: "0.000" },
      { label: "B+S", value: 0.999, displayValue: "0.999" },
      { label: "B+S+K", value: 0.999, displayValue: "0.999" },
      { label: "Optimizations", value: 1, displayValue: "1.000" },
    ],
  },
];
