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
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.14)" />
            <XAxis
              dataKey="name"
              angle={-25}
              textAnchor="end"
              interval={0}
              height={70}
              tick={{ fontSize: 11, fill: "#94a3b8" }}
              stroke="rgba(148, 163, 184, 0.2)"
            />
            <YAxis
              domain={[0, 100]}
              unit="%"
              tick={{ fontSize: 12, fill: "#94a3b8" }}
              stroke="rgba(148, 163, 184, 0.2)"
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#0f172a",
                border: "1px solid rgba(148, 163, 184, 0.2)",
                borderRadius: "10px",
                color: "#f1f5f9",
              }}
              formatter={(value, key) => [
                `${value}%`,
                key === "failure_rate" ? "Failure Rate" : "Average Mark",
              ]}
              labelFormatter={(_label, payload) => payload?.[0]?.payload?.fullName || _label}
            />
            <Legend verticalAlign="top" height={32} wrapperStyle={{ color: "#cbd5e1" }} />
            <Bar dataKey="failure_rate" name="Failure Rate (%)" radius={[5, 5, 0, 0]}>
              {chartData.map((entry, idx) => (
                <Cell key={idx} fill={entry.is_weak ? "#f87171" : "#6366f1"} />
              ))}
            </Bar>
            <Bar dataKey="average_mark" name="Average Mark (%)" fill="#22d3ee" radius={[5, 5, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="kpi-meta" style={{ marginTop: 8 }}>
        Red bars highlight weak topics (failure rate &ge; 40% or average mark &lt; 55%).
      </div>
    </div>
  );
}
