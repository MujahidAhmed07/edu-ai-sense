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
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis
            dataKey="semester"
            tick={{ fontSize: 12, fill: "#64748b" }}
            stroke="#cbd5e1"
          />
          <YAxis
            domain={[0, 100]}
            unit="%"
            tick={{ fontSize: 12, fill: "#64748b" }}
            stroke="#cbd5e1"
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#ffffff",
              border: "1px solid #e2e8f0",
              borderRadius: "10px",
              color: "#0f172a",
            }}
            formatter={(value) => `${value}%`}
          />
          <Legend verticalAlign="top" height={32} />
          <Line
            type="monotone"
            dataKey="average_mark"
            name="Average Mark (%)"
            stroke="#2563eb"
            strokeWidth={2.5}
            dot={{ r: 4 }}
          />
          <Line
            type="monotone"
            dataKey="failure_rate"
            name="Failure Rate (%)"
            stroke="#dc2626"
            strokeWidth={2.5}
            dot={{ r: 4 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
