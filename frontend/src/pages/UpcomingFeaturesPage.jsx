import React, { useState } from "react";

const SIMULATOR_OPTIONS = [
  {
    id: "video",
    change: "Add a short SQL revision video",
    learningImpact: "Low",
    learningBadge: "badge-neutral",
    skillImpact: "Low",
    skillBadge: "badge-neutral",
    effort: "Low",
    effortBadge: "badge-low",
    expectedResult:
      "Provides quick refresher syntax for SQL Joins, but does not address underlying Relational Data Model misconceptions.",
  },
  {
    id: "lab",
    change: "Add a relational-model practice lab before SQL",
    learningImpact: "High",
    learningBadge: "badge-low",
    skillImpact: "Medium",
    skillBadge: "badge-medium",
    effort: "Medium",
    effortBadge: "badge-medium",
    expectedResult:
      "Fixes the prerequisite gap in Relational Data Models before students encounter SQL Joins, lifting both course pass rates and Cloud Database readiness.",
  },
  {
    id: "project",
    change: "Redesign the module around a cloud-database project",
    learningImpact: "Very high",
    learningBadge: "badge-low",
    skillImpact: "High",
    skillBadge: "badge-low",
    effort: "High",
    effortBadge: "badge-high",
    expectedResult:
      "Delivers maximum learning mastery and industry-ready cloud database skills, recommended when multi-cohort failure rates justify higher redesign effort.",
  },
];

export default function UpcomingFeaturesPage() {
  const [selectedSimId, setSelectedSimId] = useState("lab");
  const selectedSim =
    SIMULATOR_OPTIONS.find((item) => item.id === selectedSimId) || SIMULATOR_OPTIONS[1];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Upcoming Features — Curriculum GPS</h1>
          <p className="page-subtitle">
            Planned roadmap transforming student struggle signals into root-cause curriculum decisions and employability impact simulations.
          </p>
        </div>
        <span className="badge badge-medium" style={{ fontSize: "0.82rem", padding: "6px 12px" }}>
          Upcoming Roadmap Preview
        </span>
      </div>

      {/* Big Idea Hero */}
      <div className="card" style={{ marginBottom: 20, borderColor: "#bfdbfe", background: "var(--primary-soft)" }}>
        <h2 className="section-title" style={{ color: "var(--primary)" }}>
          <span>The Big Idea: EduInsight AI as a Curriculum GPS</span>
        </h2>
        <p style={{ marginTop: 0, marginBottom: 14 }}>
          Just as a GPS does more than show a map, EduInsight AI does more than display marks. It identifies where students are getting stuck, traces the likely root cause, measures the impact on job-ready skills, and recommends the best route to improve the curriculum.
        </p>
        <div className="kpi-grid" style={{ marginBottom: 0 }}>
          <div className="card">
            <div className="kpi-label">Step 1</div>
            <div style={{ fontWeight: 700, marginTop: 4 }}>Student struggles with a topic</div>
          </div>
          <div className="card">
            <div className="kpi-label">Step 2</div>
            <div style={{ fontWeight: 700, marginTop: 4 }}>AI finds the likely root cause</div>
          </div>
          <div className="card">
            <div className="kpi-label">Step 3</div>
            <div style={{ fontWeight: 700, marginTop: 4 }}>AI checks impact on job skills</div>
          </div>
          <div className="card">
            <div className="kpi-label">Step 4</div>
            <div style={{ fontWeight: 700, marginTop: 4 }}>University receives prioritised action</div>
          </div>
        </div>
      </div>

      {/* Normal System vs EduInsight AI */}
      <div className="grid-2" style={{ marginTop: 0, marginBottom: 20 }}>
        <div className="card">
          <h2 className="section-title">
            <span>What a Normal System Says</span>
            <span className="badge badge-neutral">Static Symptom</span>
          </h2>
          <p style={{ margin: 0, fontSize: "1rem", color: "var(--text-muted)" }}>
            &ldquo;Students are weak in SQL Joins.&rdquo;
          </p>
        </div>
        <div className="card" style={{ borderColor: "#a7f3d0", background: "var(--success-soft)" }}>
          <h2 className="section-title">
            <span>What EduInsight AI Will Say</span>
            <span className="badge badge-low">Connected Evidence</span>
          </h2>
          <p style={{ margin: 0, fontSize: "0.96rem", color: "#065f46" }}>
            &ldquo;Students are weak in SQL Joins because an earlier foundation,{" "}
            <strong>Relational Data Models</strong>, was not mastered. This also makes{" "}
            <strong>Cloud Database</strong> skills harder to learn. The highest-priority improvement is a practical relational-model lab before SQL, followed by a cloud-database project.&rdquo;
          </p>
        </div>
      </div>

      {/* Interactive Curriculum Impact Simulator Preview */}
      <div className="card" style={{ marginBottom: 20 }}>
        <h2 className="section-title">
          <span>Curriculum Impact Simulator (Interactive Preview)</span>
          <span className="badge badge-neutral">Click any row to simulate trade-offs</span>
        </h2>
        <p className="page-subtitle" style={{ marginBottom: 14 }}>
          Before changing a programme, universities can explore candidate interventions and weigh learning impact, industry skill impact, and implementation effort.
        </p>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Possible Change</th>
                <th>Expected Learning Impact</th>
                <th>Industry Skill Impact</th>
                <th>Effort</th>
              </tr>
            </thead>
            <tbody>
              {SIMULATOR_OPTIONS.map((opt) => (
                <tr
                  key={opt.id}
                  className={`clickable-row ${selectedSimId === opt.id ? "selected-row" : ""}`}
                  onClick={() => setSelectedSimId(opt.id)}
                >
                  <td>
                    <strong>{opt.change}</strong>
                  </td>
                  <td>
                    <span className={`badge ${opt.learningBadge}`}>{opt.learningImpact}</span>
                  </td>
                  <td>
                    <span className={`badge ${opt.skillBadge}`}>{opt.skillImpact}</span>
                  </td>
                  <td>
                    <span className={`badge ${opt.effortBadge}`}>{opt.effort}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="alert alert-info" style={{ marginTop: 14, marginBottom: 0 }}>
          <strong>Simulated Outcome — {selectedSim.change}:</strong> {selectedSim.expectedResult}
        </div>
      </div>

      {/* Why This Is Different & Stakeholders */}
      <div className="grid-2" style={{ marginTop: 0 }}>
        <div className="card">
          <h2 className="section-title">
            <span>Why Connected Evidence Matters</span>
          </h2>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            <li style={{ marginBottom: 8 }}>
              <strong>Explains the likely cause:</strong> Looks beyond low marks to prerequisite topics, attendance, assessment patterns, and syllabus coverage.
            </li>
            <li style={{ marginBottom: 8 }}>
              <strong>Connects education to employability:</strong> Shows whether a learning gap affects an in-demand industry skill.
            </li>
            <li style={{ marginBottom: 8 }}>
              <strong>Recommends realistic changes:</strong> Suggests labs, module updates, prerequisite adjustments, assessment redesigns, or industry projects.
            </li>
            <li style={{ marginBottom: 8 }}>
              <strong>Helps leaders choose:</strong> Ranks options by expected student impact, employability benefit, cost, and effort.
            </li>
            <li>
              <strong>Learns whether the change worked:</strong> Tracks the next cohort to validate whether the intervention improved results.
            </li>
          </ul>
        </div>

        <div className="card">
          <h2 className="section-title">
            <span>Who Benefits Across the University</span>
          </h2>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            <li style={{ marginBottom: 8 }}>
              <strong>Lecturers:</strong> Receive evidence-based explanations of topics needing attention.
            </li>
            <li style={{ marginBottom: 8 }}>
              <strong>Programme Leaders:</strong> Receive a ranked list of curriculum improvements instead of disconnected reports.
            </li>
            <li style={{ marginBottom: 8 }}>
              <strong>Students:</strong> Benefit from learning experiences that fix real prerequisite gaps and build career-relevant skills.
            </li>
            <li>
              <strong>University Leaders:</strong> Justify curriculum investment with connected evidence and monitor cohort outcomes over time.
            </li>
          </ul>
          <div className="alert alert-success" style={{ marginTop: 16, marginBottom: 0 }}>
            <strong>Key Takeaway:</strong> EduInsight AI turns student struggles into clear curriculum decisions by finding the root cause, measuring industry-skill impact, and recommending the improvement most likely to work.
          </div>
        </div>
      </div>
    </div>
  );
}
