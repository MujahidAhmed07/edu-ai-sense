import React from "react";
import { DEMO_LESSON_URL, EXTENSION_DOWNLOAD_URL } from "../api/client";

export default function Navbar({ user, activeTab, onChangeTab, onLogout }) {
  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-badge">EI</div>
        <span>EduInsight AI</span>
      </div>

      <nav className="nav-tabs" aria-label="Staff navigation">
        <button
          type="button"
          className={`nav-tab ${activeTab === "dashboard" ? "active" : ""}`}
          onClick={() => onChangeTab("dashboard")}
        >
          Risk Ranking &amp; Topics
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "lessons" ? "active" : ""}`}
          onClick={() => onChangeTab("lessons")}
        >
          Lessons &amp; Topics
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "upload" ? "active" : ""}`}
          onClick={() => onChangeTab("upload")}
        >
          Upload Marks CSV
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "settings" ? "active" : ""}`}
          onClick={() => onChangeTab("settings")}
        >
          AI Settings
        </button>
        <button
          type="button"
          className={`nav-tab ${activeTab === "upcoming" ? "active" : ""}`}
          onClick={() => onChangeTab("upcoming")}
        >
          Upcoming Features
        </button>
      </nav>

      <div className="user-area">
        <a
          href={DEMO_LESSON_URL}
          target="_blank"
          rel="noreferrer"
          className="btn"
          style={{ textDecoration: "none", padding: "6px 11px", fontSize: "0.82rem" }}
        >
          Demo Page ↗
        </a>
        <a
          href={EXTENSION_DOWNLOAD_URL}
          download="edu-ai-sense-extension.zip"
          className="btn"
          style={{ textDecoration: "none", padding: "6px 11px", fontSize: "0.82rem" }}
        >
          ↓ Extension (.zip)
        </a>
        <span className="role-pill">{user.role}</span>
        <span style={{ color: "var(--text-muted)" }}>{user.email}</span>
        <button type="button" className="btn" onClick={onLogout}>
          Sign out
        </button>
      </div>
    </header>
  );
}
