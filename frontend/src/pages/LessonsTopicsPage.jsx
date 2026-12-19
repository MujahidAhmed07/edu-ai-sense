import React, { useEffect, useState } from "react";
import {
  DEMO_LESSON_URL,
  EXTENSION_DOWNLOAD_URL,
  analyzeLessonText,
  fetchCourseRisk,
  fetchCourses,
  fetchLessons,
  fetchWeakTopics,
} from "../api/client";

function qualityBadgeClass(status) {
  if (status === "outdated") return "badge badge-high";
  if (status === "needs_update") return "badge badge-medium";
  return "badge badge-low";
}

export default function LessonsTopicsPage({ token }) {
  const [courses, setCourses] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [riskDetail, setRiskDetail] = useState(null);
  const [weakData, setWeakData] = useState(null);
  const [lessons, setLessons] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Quick lesson analyzer form
  const [showAnalyzer, setShowAnalyzer] = useState(false);
  const [lessonTitle, setLessonTitle] = useState("");
  const [lessonUrl, setLessonUrl] = useState("");
  const [lessonText, setLessonText] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeMsg, setAnalyzeMsg] = useState("");

  async function loadCourseList() {
    setLoading(true);
    setError("");
    try {
      const res = await fetchCourses(token);
      const list = res.courses || [];
      setCourses(list);
      if (list.length > 0) {
        setSelectedId((prev) =>
          prev && list.some((c) => c.course_id === prev) ? prev : list[0].course_id
        );
      }
    } catch (err) {
      setError(err.message || "Failed to load courses.");
    } finally {
      setLoading(false);
    }
  }

  async function loadCourseWorkspace(courseId) {
    if (!courseId) return;
    try {
      const [riskRes, weakRes, lessonsRes] = await Promise.all([
        fetchCourseRisk(token, courseId),
        fetchWeakTopics(token, courseId),
        fetchLessons(courseId),
      ]);
      setRiskDetail(riskRes);
      setWeakData(weakRes);
      setLessons(lessonsRes.lessons || []);
    } catch (err) {
      setError(err.message || "Failed to load topics and lessons.");
    }
  }

  useEffect(() => {
    loadCourseList();
  }, [token]);

  useEffect(() => {
    if (selectedId) {
      loadCourseWorkspace(selectedId);
    }
  }, [token, selectedId]);

  async function handleAnalyzeSubmit(e) {
    e.preventDefault();
    if (!selectedId) return;
    setAnalyzing(true);
    setError("");
    setAnalyzeMsg("");
    try {
      const res = await analyzeLessonText({
        course_id: selectedId,
        title: lessonTitle.trim() || "Lesson Excerpt",
        url: lessonUrl.trim() || `https://eduinsight.local/course-${selectedId}/${Date.now()}`,
        text: lessonText.trim(),
      });
      setAnalyzeMsg(
        res.cached
          ? `Loaded from cache — Matched: ${res.matched_topic} (${Math.round(res.confidence * 100)}%)`
          : `Analyzed (${
              res.mode === "openrouter"
                ? "OpenRouter AI"
                : res.mode === "nebius"
                ? "Nebius AI"
                : "Rule-based"
            }) — Matched: ${res.matched_topic} (${Math.round(res.confidence * 100)}%)`
      );
      setLessonTitle("");
      setLessonUrl("");
      setLessonText("");
      await loadCourseWorkspace(selectedId);
    } catch (err) {
      setError(err.message || "Failed to analyze lesson.");
    } finally {
      setAnalyzing(false);
    }
  }

  const syllabusTopics = weakData?.syllabus_topics || weakData?.topics || [];
  const coveredCount = syllabusTopics.filter((t) => (t.lesson_count || 0) > 0).length;
  const weakCount = syllabusTopics.filter((t) => t.is_weak).length;
  const cq = riskDetail?.content_quality;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Lessons &amp; Syllabus Topics</h1>
          <p className="page-subtitle">
            Inspect syllabus topics, mastery vs. lesson coverage, and AI-researched lessons sent from the EDU AI Sense extension.
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button
            type="button"
            className="btn"
            onClick={() => selectedId && loadCourseWorkspace(selectedId)}
          >
            Refresh Lessons
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowAnalyzer((prev) => !prev)}
          >
            {showAnalyzer ? "Close Analyzer" : "+ Analyze Lesson Text"}
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {analyzeMsg && <div className="alert alert-success">{analyzeMsg}</div>}

      <div className="card" style={{ marginBottom: 20, display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 14 }}>
        <div>
          <strong>EDU AI Sense Chrome Extension</strong>
          <div className="kpi-meta" style={{ marginTop: 2 }}>
            Download the extension <code>.zip</code>, unzip it, and load unpacked in{" "}
            <code>chrome://extensions</code> (Developer mode) to analyze any lesson page with OpenRouter AI.
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <a
            href={DEMO_LESSON_URL}
            target="_blank"
            rel="noreferrer"
            className="btn"
            style={{ textDecoration: "none" }}
          >
            Open Live Demo Lesson ↗
          </a>
          <a
            href={EXTENSION_DOWNLOAD_URL}
            download="edu-ai-sense-extension.zip"
            className="btn btn-primary"
            style={{ textDecoration: "none" }}
          >
            ↓ Download Extension (.zip)
          </a>
        </div>
      </div>

      {loading ? (
        <div className="card">Loading courses...</div>
      ) : courses.length === 0 ? (
        <div className="card">No courses found. Upload a marks CSV first.</div>
      ) : (
        <>
          {/* Course Switcher */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginBottom: 20 }}>
            {courses.map((course) => {
              const active = course.course_id === selectedId;
              return (
                <button
                  key={course.course_id}
                  type="button"
                  onClick={() => setSelectedId(course.course_id)}
                  className="btn"
                  style={{
                    borderColor: active ? "var(--primary)" : "var(--border)",
                    background: active ? "var(--primary-soft)" : "var(--surface)",
                    color: active ? "var(--primary)" : "var(--text)",
                  }}
                >
                  <span>
                    <strong>{course.code}</strong> — {course.name}
                  </span>
                  {course.content_quality && (
                    <span className={qualityBadgeClass(course.content_quality.status)}>
                      {course.content_quality.label}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {showAnalyzer && (
            <form className="card" style={{ marginBottom: 20 }} onSubmit={handleAnalyzeSubmit}>
              <h2 className="section-title">
                <span>Analyze Lesson Content ({riskDetail?.code})</span>
                <span className="kpi-meta">Runs Nebius AI + live research &amp; saves to Lessons feed</span>
              </h2>
              <div className="grid-2" style={{ marginTop: 0 }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="lt-title">
                    Lesson Title
                  </label>
                  <input
                    id="lt-title"
                    className="input"
                    placeholder="e.g. Query Optimization & B-Tree Indexing"
                    value={lessonTitle}
                    onChange={(e) => setLessonTitle(e.target.value)}
                    required
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="lt-url">
                    Source URL (optional, used for deduplication cache)
                  </label>
                  <input
                    id="lt-url"
                    className="input"
                    placeholder="https://example.edu/lecture-7"
                    value={lessonUrl}
                    onChange={(e) => setLessonUrl(e.target.value)}
                  />
                </div>
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="lt-text">
                  Lesson Content (minimum 30 characters)
                </label>
                <textarea
                  id="lt-text"
                  className="input"
                  rows={4}
                  placeholder="Paste visible lecture notes or article content..."
                  value={lessonText}
                  onChange={(e) => setLessonText(e.target.value)}
                  minLength={30}
                  required
                />
              </div>
              <button type="submit" className="btn btn-primary" disabled={analyzing}>
                {analyzing ? "Researching & Analyzing..." : "Analyze & Match Topic"}
              </button>
            </form>
          )}

          {/* KPI Strip */}
          <div className="kpi-grid">
            <div className="card">
              <div className="kpi-label">Syllabus Topics</div>
              <div className="kpi-value">{syllabusTopics.length}</div>
              <div className="kpi-meta">{riskDetail?.code} ordered curriculum</div>
            </div>
            <div className="card">
              <div className="kpi-label">Topics Covered by Lessons</div>
              <div className="kpi-value">
                {coveredCount} / {syllabusTopics.length}
              </div>
              <div className="kpi-meta">Matched via EDU AI Sense</div>
            </div>
            <div className="card">
              <div className="kpi-label">Weak Topics Flagged</div>
              <div className="kpi-value" style={{ color: weakCount > 0 ? "var(--danger)" : "var(--success)" }}>
                {weakCount}
              </div>
              <div className="kpi-meta">Failure rate &ge; 40% or avg &lt; 55%</div>
            </div>
            <div className="card">
              <div className="kpi-label">Analyzed Lessons</div>
              <div className="kpi-value">{lessons.length}</div>
              <div className="kpi-meta">Cached by URL hash</div>
            </div>
          </div>

          {cq?.missing_topics?.length > 0 && (
            <div className="alert alert-warning">
              <strong>Outdated Syllabus Alert ({riskDetail?.code}):</strong> Missing modern topic(s):{" "}
              {cq.missing_topics.map((m) => `${m.topic} (${m.reason})`).join(" • ")}
            </div>
          )}

          {/* Teacher Content Audit: Un-Used, Needs Improvement, Outdated */}
          {(() => {
            const unusedItems = syllabusTopics
              .filter((t) => (t.lesson_count || 0) === 0)
              .map((t) => `${t.name} (0 linked lessons yet)`);
            const improveItems = [
              ...syllabusTopics
                .filter((t) => t.is_weak)
                .map(
                  (t) =>
                    `${t.name} — ${t.failure_rate ?? 0}% failure rate (${t.average_mark ?? "-"}% avg)`
                ),
              ...lessons
                .filter((l) => !l.topic_confirmed || l.content_check?.status === "needs_update")
                .map((l) => `"${l.title}" — ${l.content_check?.verdict || "Topic match unconfirmed (<60%)"}`),
            ];
            const outdatedItems = [
              ...(cq?.missing_topics || []).map((m) => `${m.topic} — ${m.reason}`),
              ...lessons
                .filter((l) => l.junk_alert?.detected || l.content_check?.status === "outdated")
                .map((l) => `"${l.title}" — ${l.junk_alert?.message || l.content_check?.verdict || "Outdated material"}`),
            ];

            return (
              <div className="card" style={{ marginBottom: 22 }}>
                <h2 className="section-title">
                  <span>Teacher Content Audit — {riskDetail?.code}</span>
                  <span className="kpi-meta">Verify un-used, weak, and outdated material at a glance</span>
                </h2>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                    gap: 14,
                  }}
                >
                  <div
                    style={{
                      background: "#f8fafc",
                      border: "1px solid #cbd5e1",
                      borderLeft: "4px solid #64748b",
                      borderRadius: 10,
                      padding: 14,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                      <strong>Un-Used Content</strong>
                      <span className="badge badge-neutral">{unusedItems.length}</span>
                    </div>
                    {unusedItems.length === 0 ? (
                      <div className="kpi-meta">All syllabus topics have lesson coverage.</div>
                    ) : (
                      <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem" }}>
                        {unusedItems.slice(0, 6).map((item, idx) => (
                          <li key={idx} style={{ marginBottom: 4 }}>{item}</li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div
                    style={{
                      background: "#fffbeb",
                      border: "1px solid #fde68a",
                      borderLeft: "4px solid #d97706",
                      borderRadius: 10,
                      padding: 14,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                      <strong style={{ color: "#92400e" }}>Needs Improvement Content</strong>
                      <span className="badge badge-medium">{improveItems.length}</span>
                    </div>
                    {improveItems.length === 0 ? (
                      <div className="kpi-meta">No weak topics or unclear lessons flagged.</div>
                    ) : (
                      <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem", color: "#78350f" }}>
                        {improveItems.slice(0, 6).map((item, idx) => (
                          <li key={idx} style={{ marginBottom: 4 }}>{item}</li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div
                    style={{
                      background: "#fef2f2",
                      border: "1px solid #fecaca",
                      borderLeft: "4px solid #dc2626",
                      borderRadius: 10,
                      padding: 14,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
                      <strong style={{ color: "#991b1b" }}>Outdated Content</strong>
                      <span className="badge badge-high">{outdatedItems.length}</span>
                    </div>
                    {outdatedItems.length === 0 ? (
                      <div className="kpi-meta">No outdated topics or placeholder junk detected.</div>
                    ) : (
                      <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem", color: "#991b1b" }}>
                        {outdatedItems.slice(0, 6).map((item, idx) => (
                          <li key={idx} style={{ marginBottom: 4 }}>{item}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              </div>
            );
          })()}

          {/* Ordered Syllabus Topics */}
          <div className="card" style={{ marginBottom: 22 }}>
            <h2 className="section-title">
              <span>Syllabus Topics &amp; Coverage — {riskDetail?.code}</span>
              {cq && (
                <span className={qualityBadgeClass(cq.status)}>
                  Content Quality: {cq.label} ({cq.quality_score}/100)
                </span>
              )}
            </h2>
            {syllabusTopics.length === 0 ? (
              <p className="page-subtitle">No topic-level syllabus data recorded for this course.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Topic Name</th>
                      <th>Average Mark</th>
                      <th>Failure Rate</th>
                      <th>Extension Lessons</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {syllabusTopics.map((topic, idx) => (
                      <tr key={topic.topic_id}>
                        <td>{topic.order || idx + 1}</td>
                        <td>
                          <strong>{topic.name}</strong>
                        </td>
                        <td>
                          {topic.average_mark !== null && topic.average_mark !== undefined ? (
                            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                              <div
                                style={{
                                  width: 84,
                                  height: 8,
                                  borderRadius: 999,
                                  background: "#e2e8f0",
                                  overflow: "hidden",
                                }}
                              >
                                <div
                                  style={{
                                    width: `${Math.min(100, topic.average_mark)}%`,
                                    height: "100%",
                                    background: topic.is_weak ? "var(--danger)" : "var(--success)",
                                  }}
                                />
                              </div>
                              <span>{topic.average_mark}%</span>
                            </div>
                          ) : (
                            "-"
                          )}
                        </td>
                        <td>
                          {topic.failure_rate !== null && topic.failure_rate !== undefined
                            ? `${topic.failure_rate}%`
                            : "-"}
                        </td>
                        <td>
                          <span
                            className={`badge ${
                              (topic.lesson_count || 0) > 0 ? "badge-low" : "badge-neutral"
                            }`}
                          >
                            {topic.lesson_count || 0} lesson{(topic.lesson_count || 0) === 1 ? "" : "s"}
                          </span>
                        </td>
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
            )}
          </div>

          {/* Analyzed Lessons Feed */}
          <div className="card">
            <h2 className="section-title">
              <span>Analyzed Lessons Feed — {riskDetail?.code}</span>
              <span className="kpi-meta">Populated automatically when EDU AI Sense reads a browser page</span>
            </h2>

            {lessons.length === 0 ? (
              <div className="alert alert-info" style={{ marginBottom: 0 }}>
                No lessons analyzed for <strong>{riskDetail?.code}</strong> yet. Open a lesson page in Chrome with the{" "}
                <strong>EDU AI Sense</strong> extension (or click <strong>+ Analyze Lesson Text</strong> above) to see summaries, matched topics, and AI research insights here.
              </div>
            ) : (
              <div className="grid-2" style={{ marginTop: 8 }}>
                {lessons.map((lesson) => {
                  const confPct = Math.round((lesson.confidence || 0) * 100);
                  return (
                    <div
                      key={lesson.id}
                      className="card"
                      style={{ background: "var(--surface-muted)" }}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "flex-start",
                          gap: 10,
                          marginBottom: 8,
                        }}
                      >
                        <strong style={{ fontSize: "1rem" }}>{lesson.title}</strong>
                        <span
                          className={`badge ${
                            lesson.topic_confirmed ? "badge-low" : "badge-medium"
                          }`}
                        >
                          {lesson.matched_topic} ({confPct}%)
                        </span>
                      </div>

                      <div className="kpi-meta" style={{ marginBottom: 10 }}>
                        Engine:{" "}
                        <strong>
                          {lesson.mode === "openrouter"
                            ? "OpenRouter AI + Research"
                            : lesson.mode === "nebius"
                            ? "Nebius AI + Research"
                            : "Rule-based + Research"}
                        </strong>
                      </div>

                      {lesson.junk_alert?.detected && (
                        <div className="alert alert-error" style={{ padding: "8px 12px", marginBottom: 10 }}>
                          <strong>⚠ {lesson.junk_alert.title}</strong>
                          <div>{lesson.junk_alert.message}</div>
                          {lesson.junk_alert.snippets?.length > 0 && (
                            <div style={{ marginTop: 4, fontSize: "0.82rem" }}>
                              Flagged: {lesson.junk_alert.snippets.map((s) => `"${s}"`).join(", ")}
                            </div>
                          )}
                        </div>
                      )}

                      {Array.isArray(lesson.summary) && lesson.summary.length > 0 && (
                        <div style={{ marginBottom: 10 }}>
                          <div className="form-label" style={{ marginBottom: 4 }}>
                            Lesson Summary
                          </div>
                          <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.88rem" }}>
                            {lesson.summary.map((pt, idx) => (
                              <li key={idx}>{pt}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {Array.isArray(lesson.research_notes) && lesson.research_notes.length > 0 && (
                        <div style={{ marginBottom: 10 }}>
                          <div className="form-label" style={{ marginBottom: 4 }}>
                            AI Research Insights
                          </div>
                          <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.86rem", color: "var(--text-muted)" }}>
                            {lesson.research_notes.map((note, idx) => (
                              <li key={idx}>{note}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {Array.isArray(lesson.sources) && lesson.sources.length > 0 && (
                        <div style={{ fontSize: "0.84rem" }}>
                          <strong>Verified References: </strong>
                          {lesson.sources.map((src, idx) => (
                            <span key={idx}>
                              {idx > 0 && " • "}
                              <a
                                href={src.url}
                                target="_blank"
                                rel="noreferrer"
                                style={{ color: "var(--primary)" }}
                              >
                                {src.title || src.url} ↗
                              </a>
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
