import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export default function WeakTopicsChart({ weakData }) {
  if (!weakData) return null;

  if (!weakData.has_topic_data) {
    return (
      <div className="alert alert-info" style={{ marginBottom: 0 }}>
        <strong>Subject-level results only:</strong> {weakData.note}
        <div style={{ marginTop: 8 }}>
          Average Mark: <strong>{weakData.subject_summary.average_mark}%</strong> | Failure Rate:{" "}
          <strong>{weakData.subject_summary.failure_rate}%</strong> ({weakData.subject_summary.record_count} records)
        </div>
      </div>
    );
  }

  const chartData = weakData.topics.map((t) => ({
    name: t.name.length > 22 ? `${t.name.slice(0, 20)}…` : t.name,
    fullName: t.name,
    failure_rate: t.failure_rate,
    average_mark: t.average_mark,
    is_weak: t.is_weak,
  }));

  return (
    <div>
      <div style={{ width: "100%", height: 320 }}>
        <ResponsiveContainer>
          <BarChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 55 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis
              dataKey="name"
              angle={-25}
              textAnchor="end"
              interval={0}
              height={70}
              tick={{ fontSize: 11 }}
            />
            <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
            <Tooltip
              formatter={(value, key) => [
                `${value}%`,
                key === "failure_rate" ? "Failure Rate" : "Average Mark",
              ]}
              labelFormatter={(_label, payload) => payload?.[0]?.payload?.fullName || _label}
            />
            <Legend verticalAlign="top" height={32} />
            <Bar dataKey="failure_rate" name="Failure Rate (%)" radius={[4, 4, 0, 0]}>
              {chartData.map((entry, idx) => (
                <Cell key={idx} fill={entry.is_weak ? "#dc2626" : "#3b82f6"} />
              ))}
            </Bar>
            <Bar dataKey="average_mark" name="Average Mark (%)" fill="#10b981" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="kpi-meta" style={{ marginTop: 8 }}>
        Red bars highlight weak topics (failure rate &ge; 40% or average mark &lt; 55%).
      </div>
    </div>
  );
}
