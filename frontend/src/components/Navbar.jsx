import React, { useEffect, useState } from "react";
import { DEMO_LESSON_URL, EXTENSION_DOWNLOAD_URL } from "../api/client";

const NAV_ITEMS = [
  { id: "dashboard", label: "Overview" },
  { id: "lessons", label: "Lessons & Topics" },
  { id: "upload", label: "Upload CSV" },
  { id: "settings", label: "Settings" },
  { id: "upcoming", label: "Roadmap" },
];

export default function Navbar({ user, activeTab, onChangeTab, onLogout }) {
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    function onScroll() {
      setScrolled(window.scrollY > 12);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function selectTab(id) {
    onChangeTab(id);
    setMenuOpen(false);
  }

  return (
    <header className={`topbar ${scrolled ? "scrolled" : ""}`}>
      <div className="topbar-inner">
        <div
          className="brand"
          role="button"
          tabIndex={0}
          onClick={() => selectTab("dashboard")}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") selectTab("dashboard");
          }}
        >
          <div className="brand-badge">EI</div>
          <span>EduInsight</span>
        </div>

        <nav className="nav-tabs" aria-label="Staff navigation">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-tab ${activeTab === item.id ? "active" : ""}`}
              onClick={() => selectTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="user-area">
          <a
            href={DEMO_LESSON_URL}
            target="_blank"
            rel="noreferrer"
            className="ghost-link desktop-only"
          >
            Demo ↗
          </a>
          <a
            href={EXTENSION_DOWNLOAD_URL}
            download="edu-ai-sense-extension.zip"
            className="ghost-link desktop-only"
          >
            Extension ↓
          </a>
          <span className="role-pill desktop-only">{user.role}</span>
          <button
            type="button"
            className="btn btn-quiet desktop-only"
            style={{ padding: "6px 13px", fontSize: "0.82rem", borderRadius: 999 }}
            onClick={onLogout}
          >
            Sign out
          </button>

          <button
            type="button"
            className="mobile-menu-btn"
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((prev) => !prev)}
          >
            {menuOpen ? "✕" : "☰"}
          </button>
        </div>
      </div>

      {menuOpen && (
        <div className="mobile-drawer" role="region" aria-label="Mobile navigation">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-tab ${activeTab === item.id ? "active" : ""}`}
              onClick={() => selectTab(item.id)}
            >
              {item.label}
            </button>
          ))}
          <div className="mobile-drawer-footer">
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="role-pill">{user.role}</span>
              <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>{user.email}</span>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <a href={DEMO_LESSON_URL} target="_blank" rel="noreferrer" className="ghost-link">
                Demo ↗
              </a>
              <a
                href={EXTENSION_DOWNLOAD_URL}
                download="edu-ai-sense-extension.zip"
                className="ghost-link"
              >
                Extension ↓
              </a>
              <button
                type="button"
                className="btn btn-quiet"
                style={{ padding: "6px 12px", fontSize: "0.82rem", borderRadius: 999 }}
                onClick={onLogout}
              >
                Sign out
              </button>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
