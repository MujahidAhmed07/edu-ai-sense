import React, { useEffect, useState } from "react";
import {
  fetchCourseRisk,
  fetchCourses,
  fetchLessonAnalytics,
  fetchRecommendations,
  fetchWeakTopics,
  generateRecommendations,
} from "../api/client";
import SemesterTrendChart from "../components/SemesterTrendChart";
import WeakTopicsChart from "../components/WeakTopicsChart";

function riskBadgeClass(level) {
  if (level === "high") return "badge badge-high";
  if (level === "medium") return "badge badge-medium";
  return "badge badge-low";
}

function qualityBadgeClass(status) {
  if (status === "outdated") return "badge badge-high";
  if (status === "needs_update") return "badge badge-medium";
  return "badge badge-low";
}

function trendBadge(direction, slope) {
  const arrow = direction === "declining" ? "↓" : direction === "improving" ? "↑" : "→";
  const cls =
    direction === "declining"
      ? "badge badge-high"
      : direction === "improving"
      ? "badge badge-low"
      : "badge badge-neutral";
  return (
    <span className={cls}>
      {arrow} {direction} ({slope > 0 ? `+${slope}` : slope})
    </span>
  );
}

export default function RiskDashboardPage({ token, onGoToUpload }) {
  const [courses, setCourses] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [riskDetail, setRiskDetail] = useState(null);
  const [weakData, setWeakData] = useState(null);
  const [lessonAnalytics, setLessonAnalytics] = useState(null);
  const [recs, setRecs] = useState([]);
  const [recMode, setRecMode] = useState("");
  const [generatingRecs, setGeneratingRecs] = useState(false);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");

  async function loadCourses() {
    setLoading(true);
    setError("");
    try {
      const [res, analyticsRes] = await Promise.all([
        fetchCourses(token),
        fetchLessonAnalytics().catch(() => null),
      ]);
      const list = res.courses || [];
      setCourses(list);
      if (analyticsRes) setLessonAnalytics(analyticsRes);
      if (list.length > 0) {
        setSelectedId((prev) =>
          prev && list.some((c) => c.course_id === prev) ? prev : list[0].course_id
        );
      } else {
        setSelectedId(null);
        setRiskDetail(null);
        setWeakData(null);
      }
    } catch (err) {
      setError(err.message || "Failed to load courses.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadCourses();
  }, [token]);

  useEffect(() => {
    if (!selectedId) return;
    let active = true;
    async function loadDetail() {
      setDetailLoading(true);
      try {
        const [riskRes, weakRes, recsRes] = await Promise.all([
          fetchCourseRisk(token, selectedId),
          fetchWeakTopics(token, selectedId),
          fetchRecommendations(token, selectedId),
        ]);
        if (active) {
          setRiskDetail(riskRes);
          setWeakData(weakRes);
          setRecs(recsRes.recommendations || []);
          setRecMode("");
        }
      } catch (err) {
        if (active) setError(err.message || "Failed to load course details.");
      } finally {
        if (active) setDetailLoading(false);
      }
    }
    loadDetail();
    return () => {
      active = false;
    };
  }, [token, selectedId]);

  async function handleGenerateRecs() {
    if (!selectedId) return;
    setGeneratingRecs(true);
    setError("");
    try {
      const res = await generateRecommendations(token, selectedId);
      setRecs(res.recommendations || []);
      setRecMode(res.mode || "");
    } catch (err) {
      setError(err.message || "Failed to generate recommendations.");
    } finally {
      setGeneratingRecs(false);
    }
  }

  const totalStudents = courses.reduce((sum, c) => sum + (c.student_count || 0), 0);
  const avgFailRate =
    courses.length > 0
      ? (courses.reduce((sum, c) => sum + (c.failure_rate || 0), 0) / courses.length).toFixed(1)
      : "0.0";
  const topRiskCourse = courses[0];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Curriculum Overview</h1>
          <p className="page-subtitle">
            Subject risk, weak topics, and syllabus currency with anonymised student records.
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button type="button" className="btn" onClick={loadCourses} disabled={loading}>
            Refresh
          </button>
          <button type="button" className="btn btn-primary" onClick={onGoToUpload}>
            + Upload Marks CSV
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="card">Loading courses and analytics...</div>
      ) : courses.length === 0 ? (
        <div className="card">
          <h2 className="section-title">No courses uploaded yet</h2>
          <p className="page-subtitle" style={{ marginBottom: 16 }}>
            Upload a student marks CSV (such as <code>data/demo_marks.csv</code>) to view subject risk rankings and weak topics.
          </p>
          <button type="button" className="btn btn-primary" onClick={onGoToUpload}>
            Upload Marks CSV
          </button>
        </div>
      ) : (
        <>
          <div className="kpi-grid">
            <div className="card">
              <div className="kpi-label">Courses Monitored</div>
              <div className="kpi-value">{courses.length}</div>
              <div className="kpi-meta">Scoped to your staff account</div>
            </div>
            <div className="card">
              <div className="kpi-label">Highest Risk Subject</div>
              <div className="kpi-value" style={{ color: "var(--danger)" }}>
                {topRiskCourse ? topRiskCourse.code : "-"}
              </div>
              <div className="kpi-meta">
                {topRiskCourse
                  ? `${topRiskCourse.name} (${topRiskCourse.failure_rate}% fail)`
                  : ""}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Mean Failure Rate</div>
              <div className="kpi-value">{avgFailRate}%</div>
              <div className="kpi-meta">Across all monitored courses</div>
            </div>
            <div className="card">
              <div className="kpi-label">Anonymised Enrolments</div>
              <div className="kpi-value">{totalStudents}</div>
              <div className="kpi-meta">Original student IDs never stored</div>
            </div>
          </div>

          <div className="card">
            <h2 className="section-title">
              <span>Subject Risk Ranking</span>
              <span className="kpi-meta">Click any row to inspect weak topics and semester trends</span>
            </h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Course</th>
                    <th>Students / Records</th>
                    <th>Avg Mark</th>
                    <th>Failure Rate</th>
                    <th>Semester Trend</th>
                    <th>ML At-Risk</th>
                    <th>Content Quality</th>
                    <th>Risk Score</th>
                  </tr>
                </thead>
                <tbody>
                  {courses.map((course) => (
                    <tr
                      key={course.course_id}
                      className={`clickable-row ${
                        course.course_id === selectedId ? "selected-row" : ""
                      }`}
                      onClick={() => setSelectedId(course.course_id)}
                    >
                      <td>
                        <strong>#{course.risk_rank}</strong>
                      </td>
                      <td>
                        <strong>{course.code}</strong> — {course.name}
                        <div className="kpi-meta">{course.semester}</div>
                      </td>
                      <td>
                        {course.student_count} / {course.record_count}
                      </td>
                      <td>{course.average_mark}%</td>
                      <td>
                        <strong>{course.failure_rate}%</strong>
                      </td>
                      <td>{trendBadge(course.trend_direction, course.trend_slope)}</td>
                      <td>
                        {course.small_data_mode ? (
                          <span className="badge badge-neutral">Stats only (&lt;30)</span>
                        ) : (
                          `${course.ml_predicted_at_risk_rate}%`
                        )}
                      </td>
                      <td>
                        {course.content_quality ? (
                          <span className={qualityBadgeClass(course.content_quality.status)}>
                            {course.content_quality.label} ({course.content_quality.quality_score}%)
                          </span>
                        ) : (
                          "-"
                        )}
                      </td>
                      <td>
                        <span className={riskBadgeClass(course.risk_level)}>
                          {course.risk_score} ({course.risk_level})
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card" style={{ marginTop: 22 }}>
            <h2 className="section-title">
              <span>Content Quality &amp; Syllabus Currency by Course</span>
              <span className="kpi-meta">Evaluates modern topic coverage, weak topics, and semester trend</span>
            </h2>
            <div className="kpi-grid" style={{ marginBottom: 0 }}>
              {courses.map((course) => {
                const cq = course.content_quality;
                if (!cq) return null;
                return (
                  <div
                    key={`cq-${course.course_id}`}
                    className="card"
                    style={{
                      cursor: "pointer",
                      borderColor:
                        course.course_id === selectedId
                          ? "rgba(55, 48, 163, 0.25)"
                          : "var(--border)",
                      background:
                        course.course_id === selectedId
                          ? "var(--primary-soft)"
                          : "rgba(244, 242, 237, 0.5)",
                      boxShadow: "none",
                    }}
                    onClick={() => setSelectedId(course.course_id)}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: 8,
                        marginBottom: 8,
                      }}
                    >
                      <strong>
                        {course.code} — {course.name}
                      </strong>
                      <span className={qualityBadgeClass(cq.status)}>{cq.label}</span>
                    </div>
                    <div style={{ fontSize: "0.86rem", color: "var(--text-muted)", marginBottom: 8 }}>
                      Quality Score: <strong>{cq.quality_score}/100</strong> •{" "}
                      {cq.is_up_to_date ? "Syllabus is up to date" : "Action recommended"}
                    </div>
                    <p style={{ margin: 0, fontSize: "0.88rem" }}>{cq.summary}</p>
                    {cq.missing_topics?.length > 0 && (
                      <div style={{ marginTop: 10, fontSize: "0.83rem", color: "var(--danger)" }}>
                        <strong>Missing modern topics:</strong>{" "}
                        {cq.missing_topics.map((m) => m.topic).join(", ")}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {lessonAnalytics && (
            <div className="card" style={{ marginTop: 22 }}>
              <h2 className="section-title">
                <span>Live Content &amp; Lesson Analysis Tracking</span>
                <span
                  className={`badge ${
                    lessonAnalytics.supabase?.configured ? "badge-low" : "badge-neutral"
                  }`}
                >
                  {lessonAnalytics.supabase?.configured
                    ? `Supabase: ${lessonAnalytics.supabase.last_sync_status}`
                    : "Local DB Tracking (Configure Supabase in AI Settings)"}
                </span>
              </h2>
              <div className="kpi-grid" style={{ marginBottom: 18 }}>
                <div className="card" style={{ background: "rgba(244, 242, 237, 0.55)", boxShadow: "none" }}>
                  <div className="kpi-label">Total Analyses</div>
                  <div className="kpi-value">{lessonAnalytics.total_analyses}</div>
                  <div className="kpi-meta">
                    Extension {lessonAnalytics.by_source?.extension || 0} • Web{" "}
                    {lessonAnalytics.by_source?.web || 0}
                  </div>
                </div>
                <div className="card" style={{ background: "var(--danger-soft)", borderColor: "rgba(185, 28, 28, 0.1)", boxShadow: "none" }}>
                  <div className="kpi-label" style={{ color: "var(--danger)" }}>
                    Fake / Placeholder
                  </div>
                  <div className="kpi-value" style={{ color: "var(--danger)" }}>
                    {lessonAnalytics.fake_count}
                  </div>
                  <div className="kpi-meta">Filler &amp; gibberish</div>
                </div>
                <div className="card" style={{ background: "var(--warning-soft)", borderColor: "rgba(180, 83, 9, 0.1)", boxShadow: "none" }}>
                  <div className="kpi-label" style={{ color: "var(--warning)" }}>
                    Outdated / Abandoned
                  </div>
                  <div className="kpi-value" style={{ color: "var(--warning)" }}>
                    {lessonAnalytics.abandoned_count}
                  </div>
                  <div className="kpi-meta">Needs syllabus update</div>
                </div>
                <div className="card" style={{ background: "rgba(244, 242, 237, 0.55)", boxShadow: "none" }}>
                  <div className="kpi-label">Unmatched Content</div>
                  <div className="kpi-value">{lessonAnalytics.useless_count}</div>
                  <div className="kpi-meta">Off-topic (&lt;60% match)</div>
                </div>
              </div>

              {lessonAnalytics.recent_events?.length > 0 && (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Page / Lesson</th>
                        <th>Source</th>
                        <th>Course / Topic</th>
                        <th>Status</th>
                        <th>Note</th>
                        <th>Sync</th>
                      </tr>
                    </thead>
                    <tbody>
                      {lessonAnalytics.recent_events.slice(0, 6).map((ev) => (
                        <tr key={ev.id}>
                          <td>
                            <strong>{ev.title}</strong>
                          </td>
                          <td>{ev.source}</td>
                          <td>
                            {ev.course_code ? `${ev.course_code} — ` : ""}
                            {ev.matched_topic} ({Math.round(ev.confidence * 100)}%)
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                ev.classification === "fake"
                                  ? "badge-high"
                                  : ev.classification === "abandoned" || ev.classification === "useless"
                                  ? "badge-medium"
                                  : "badge-low"
                              }`}
                              style={{ textTransform: "uppercase" }}
                            >
                              {ev.classification}
                            </span>
                          </td>
                          <td style={{ fontSize: "0.84rem" }}>{ev.reason}</td>
                          <td>
                            <span
                              className={`badge ${
                                ev.supabase_synced ? "badge-low" : "badge-neutral"
                              }`}
                            >
                              {ev.supabase_synced ? "Synced" : "Local"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {riskDetail && (
            <div style={{ marginTop: 22 }}>
              {riskDetail.small_data_mode && (
                <div className="alert alert-warning">
                  <strong>Small Data Rule Active:</strong> {riskDetail.ml_note}
                </div>
              )}

              <div className="grid-2">
                <div className="card">
                  <h2 className="section-title">
                    <span>{riskDetail.code}: Weak Topics Breakdown</span>
                    {weakData?.weak_topics?.length > 0 && (
                      <span className="badge badge-high">
                        {weakData.weak_topics.length} weak topics
                      </span>
                    )}
                  </h2>
                  {detailLoading ? (
                    <p className="page-subtitle">Loading topic analytics...</p>
                  ) : (
                    <WeakTopicsChart weakData={weakData} />
                  )}
                </div>

                <div className="card">
                  <h2 className="section-title">
                    <span>{riskDetail.code}: Semester Performance Trend</span>
                    {trendBadge(riskDetail.trend_direction, riskDetail.trend_slope)}
                  </h2>
                  {detailLoading ? (
                    <p className="page-subtitle">Loading trend...</p>
                  ) : (
                    <SemesterTrendChart semesterStats={riskDetail.semester_stats} />
                  )}
                </div>
              </div>

              {riskDetail.content_quality && (
                <div className="card" style={{ marginTop: 20 }}>
                  <h2 className="section-title">
                    <span>Content Quality Checks — {riskDetail.code}</span>
                    <span className={qualityBadgeClass(riskDetail.content_quality.status)}>
                      {riskDetail.content_quality.label} ({riskDetail.content_quality.quality_score}/100)
                    </span>
                  </h2>
                  <p style={{ marginTop: 0, marginBottom: 14, color: "var(--text-muted)" }}>
                    {riskDetail.content_quality.summary}
                  </p>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Quality Check</th>
                          <th>Status</th>
                          <th>Evidence / Detail</th>
                        </tr>
                      </thead>
                      <tbody>
                        {riskDetail.content_quality.checks.map((chk, idx) => (
                          <tr key={idx}>
                            <td>
                              <strong>{chk.check}</strong>
                            </td>
                            <td>
                              {chk.passed ? (
                                <span className="badge badge-low">Up to Date</span>
                              ) : (
                                <span className="badge badge-high">Needs Attention</span>
                              )}
                            </td>
                            <td>{chk.detail}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="card" style={{ marginTop: 20 }}>
                <h2 className="section-title">
                  <span>
                    AI Curriculum Recommendations — {riskDetail.code}
                    {recMode && (
                      <span
                        className={`badge ${
                          recMode === "nebius" || recMode === "openrouter"
                            ? "badge-low"
                            : "badge-neutral"
                        }`}
                        style={{ marginLeft: 10 }}
                      >
                        {recMode === "openrouter"
                          ? "OpenRouter AI + Research"
                          : recMode === "nebius"
                          ? "Nebius AI + Research"
                          : "Rule-based fallback"}
                      </span>
                    )}
                  </span>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={handleGenerateRecs}
                    disabled={generatingRecs}
                  >
                    {generatingRecs ? "Researching & Generating..." : "Generate Recommendations"}
                  </button>
                </h2>
                {recs.length === 0 ? (
                  <p className="page-subtitle">
                    Click <strong>Generate Recommendations</strong> to run syllabus research and generate evidence-backed curriculum actions (fix, add, update, retire).
                  </p>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Type</th>
                          <th>Topic</th>
                          <th>Recommendation</th>
                          <th>Evidence &amp; Source</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {recs.map((rec) => (
                          <tr key={rec.id}>
                            <td>
                              <span className="badge badge-neutral" style={{ textTransform: "uppercase" }}>
                                {rec.type}
                              </span>
                            </td>
                            <td>{rec.topic_name || "Course-wide / New"}</td>
                            <td>{rec.text}</td>
                            <td>
                              <div>{rec.evidence}</div>
                              {rec.source_url && (
                                <a
                                  href={rec.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  style={{ fontSize: "0.82rem", color: "var(--primary)" }}
                                >
                                  Verified reference ↗
                                </a>
                              )}
                            </td>
                            <td>
                              <span
                                className={`badge ${
                                  rec.status === "approved"
                                    ? "badge-low"
                                    : rec.status === "rejected"
                                    ? "badge-high"
                                    : "badge-medium"
                                }`}
                              >
                                {rec.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {weakData?.has_topic_data && (
                <div className="card" style={{ marginTop: 20 }}>
                  <h2 className="section-title">
                    <span>Topic Performance Detail — {riskDetail.code}</span>
                  </h2>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Topic</th>
                          <th>Records</th>
                          <th>Average Mark</th>
                          <th>Failure Rate</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {weakData.topics.map((topic) => (
                          <tr key={topic.topic_id}>
                            <td>
                              <strong>{topic.name}</strong>
                            </td>
                            <td>{topic.record_count}</td>
                            <td>{topic.average_mark}%</td>
                            <td>{topic.failure_rate}%</td>
                            <td>
                              {topic.is_weak ? (
                                <span className="badge badge-high">Weak area</span>
                              ) : (
                                <span className="badge badge-low">On track</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
