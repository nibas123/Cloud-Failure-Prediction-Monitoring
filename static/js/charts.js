/**
 * Chart.js rendering module with consistent dark-mode observability styling,
 * threshold reference lines, and abnormal region shading.
 */

const chartRegistry = new Map();

const abnormalHighlightPlugin = {
  id: "pulseAbnormalHighlight",
  beforeDatasetsDraw(chart, _args, pluginOptions) {
    const flags = pluginOptions?.anomalyFlags || [];
    const thresholds = pluginOptions?.thresholds;
    const values = chart.data?.datasets?.[0]?.data || [];
    const { ctx, chartArea, scales } = chart;
    if (!chartArea || !scales.x || !scales.y) return;

    const { top, bottom, left, right } = chartArea;
    ctx.save();

    // Shade abnormal time buckets
    if (values.length > 1) {
      const step = (right - left) / Math.max(1, values.length - 1);
      for (let i = 0; i < values.length; i++) {
        const val = Number(values[i]);
        const isWarn = thresholds && val >= thresholds.warn;
        const isCrit = thresholds && val >= thresholds.crit;
        if (flags[i] || isWarn || isCrit) {
          const xCenter = scales.x.getPixelForValue(i);
          const xStart = Math.max(left, xCenter - step * 0.5);
          const xEnd = Math.min(right, xCenter + step * 0.5);
          ctx.fillStyle = isCrit
            ? "rgba(239, 68, 68, 0.14)"
            : "rgba(245, 158, 11, 0.10)";
          ctx.fillRect(xStart, top, Math.max(2, xEnd - xStart), bottom - top);
        }
      }
    }

    // Draw warning & critical threshold dashed lines if within visible axis
    if (thresholds) {
      const drawLine = (val, color, label) => {
        if (val < scales.y.min || val > scales.y.max) return;
        const y = scales.y.getPixelForValue(val);
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(right, y);
        ctx.stroke();
        ctx.setLineDash([]);
        if (pluginOptions?.showThresholdLabels) {
          ctx.fillStyle = color;
          ctx.font = '10px "JetBrains Mono", monospace';
          ctx.fillText(label, left + 6, y - 4);
        }
      };
      drawLine(thresholds.warn, "rgba(245, 158, 11, 0.55)", `WARN ${thresholds.warn}`);
      drawLine(thresholds.crit, "rgba(239, 68, 68, 0.65)", `CRIT ${thresholds.crit}`);
    }

    ctx.restore();
  },
};

if (window.Chart) {
  Chart.register(abnormalHighlightPlugin);
}

export function destroyAllCharts() {
  for (const chart of chartRegistry.values()) {
    chart.destroy();
  }
  chartRegistry.clear();
}

export function destroyChart(canvasId) {
  const existing = chartRegistry.get(canvasId);
  if (existing) {
    existing.destroy();
    chartRegistry.delete(canvasId);
  }
}

export function renderTelemetryChart(canvasId, {
  label,
  unit,
  timestamps,
  values,
  anomalyFlags = [],
  warnThreshold = null,
  critThreshold = null,
  color = "#22d3ee",
  showThresholdLabels = false,
  suggestedMax = null,
}) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return;
  destroyChart(canvasId);

  const labels = timestamps.map((ts) => {
    const d = new Date(ts);
    return Number.isNaN(d.getTime())
      ? ts
      : d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  });

  const maxObserved = values.length ? Math.max(...values) : 10;
  const yMax = suggestedMax
    ? Math.max(suggestedMax, maxObserved * 1.12)
    : undefined;

  const chart = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: `${label} (${unit})`,
          data: values,
          borderColor: color,
          backgroundColor: color === "#22d3ee" ? "rgba(34, 211, 238, 0.08)" : "rgba(245, 158, 11, 0.08)",
          borderWidth: 1.8,
          pointRadius: (ctx) => (anomalyFlags[ctx.dataIndex] ? 2.8 : 0),
          pointBackgroundColor: "#ef4444",
          pointHoverRadius: 4,
          tension: 0.22,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: {
        mode: "index",
        intersect: false,
      },
      plugins: {
        legend: { display: false },
        pulseAbnormalHighlight: {
          anomalyFlags,
          showThresholdLabels,
          thresholds:
            warnThreshold !== null && critThreshold !== null
              ? { warn: warnThreshold, crit: critThreshold }
              : null,
        },
        tooltip: {
          backgroundColor: "#131720",
          borderColor: "#323c4d",
          borderWidth: 1,
          titleColor: "#94a0b4",
          bodyColor: "#e6ebf2",
          titleFont: { family: '"JetBrains Mono", monospace', size: 11 },
          bodyFont: { family: '"JetBrains Mono", monospace', size: 12 },
          callbacks: {
            label: (ctx) => `${label}: ${ctx.parsed.y} ${unit}`,
            afterLabel: (ctx) => (anomalyFlags[ctx.dataIndex] ? "Status: Anomalous window" : ""),
          },
        },
      },
      scales: {
        x: {
          ticks: {
            color: "#616d80",
            font: { family: '"JetBrains Mono", monospace', size: 10 },
            maxTicksLimit: 5,
            maxRotation: 0,
          },
          grid: {
            color: "rgba(255, 255, 255, 0.035)",
          },
          border: { color: "#222936" },
        },
        y: {
          min: 0,
          suggestedMax: yMax,
          ticks: {
            color: "#616d80",
            font: { family: '"JetBrains Mono", monospace', size: 10 },
            maxTicksLimit: 4,
            callback: (val) => `${val}${unit === "%" ? "%" : ""}`,
          },
          grid: {
            color: "rgba(255, 255, 255, 0.045)",
          },
          border: { color: "#222936" },
        },
      },
    },
  });

  chartRegistry.set(canvasId, chart);
}

export function renderAnomalyScoreChart(canvasId, timestamps, scores, anomalyFlags) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return;
  destroyChart(canvasId);

  const labels = timestamps.map((ts) => {
    const d = new Date(ts);
    return Number.isNaN(d.getTime())
      ? ts
      : d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" });
  });

  const chart = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Isolation Forest Anomaly Index (0-1)",
          data: scores,
          borderColor: "#f59e0b",
          backgroundColor: "rgba(245, 158, 11, 0.10)",
          borderWidth: 1.8,
          pointRadius: (ctx) => (anomalyFlags[ctx.dataIndex] ? 3.2 : 0),
          pointBackgroundColor: "#ef4444",
          tension: 0.2,
          fill: true,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: false },
        pulseAbnormalHighlight: {
          anomalyFlags,
          thresholds: { warn: 0.5, crit: 0.78 },
          showThresholdLabels: true,
        },
        tooltip: {
          backgroundColor: "#131720",
          borderColor: "#323c4d",
          borderWidth: 1,
          titleFont: { family: '"JetBrains Mono", monospace', size: 11 },
          bodyFont: { family: '"JetBrains Mono", monospace', size: 12 },
        },
      },
      scales: {
        x: {
          ticks: { color: "#616d80", font: { family: '"JetBrains Mono", monospace', size: 10 }, maxTicksLimit: 6 },
          grid: { color: "rgba(255,255,255,0.035)" },
        },
        y: {
          min: 0,
          max: 1,
          ticks: { color: "#616d80", font: { family: '"JetBrains Mono", monospace', size: 10 }, stepSize: 0.25 },
          grid: { color: "rgba(255,255,255,0.045)" },
        },
      },
    },
  });

  chartRegistry.set(canvasId, chart);
}
