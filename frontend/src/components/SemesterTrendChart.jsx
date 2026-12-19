import React from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export default function SemesterTrendChart({ semesterStats }) {
  if (!semesterStats || semesterStats.length === 0) {
    return <p className="page-subtitle">No semester history available yet.</p>;
  }

  return (
    <div style={{ width: "100%", height: 320 }}>
      <ResponsiveContainer>
        <LineChart data={semesterStats} margin={{ top: 10, right: 16, left: 0, bottom: 16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.14)" />
          <XAxis
            dataKey="semester"
            tick={{ fontSize: 12, fill: "#94a3b8" }}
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
            formatter={(value) => `${value}%`}
          />
          <Legend verticalAlign="top" height={32} wrapperStyle={{ color: "#cbd5e1" }} />
          <Line
            type="monotone"
            dataKey="average_mark"
            name="Average Mark (%)"
            stroke="#22d3ee"
            strokeWidth={2.5}
            dot={{ r: 4 }}
          />
          <Line
            type="monotone"
            dataKey="failure_rate"
            name="Failure Rate (%)"
            stroke="#f87171"
            strokeWidth={2.5}
            dot={{ r: 4 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
