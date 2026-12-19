import React, { useEffect, useState } from "react";
import { fetchMe } from "./api/client";
import Navbar from "./components/Navbar";
import LoginPage from "./pages/LoginPage";
import LessonsTopicsPage from "./pages/LessonsTopicsPage";
import RiskDashboardPage from "./pages/RiskDashboardPage";
import SettingsPage from "./pages/SettingsPage";
import UpcomingFeaturesPage from "./pages/UpcomingFeaturesPage";
import UploadMarksPage from "./pages/UploadMarksPage";

const TOKEN_STORAGE_KEY = "eduinsight_token";

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_STORAGE_KEY) || "");
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(Boolean(token));
  const [activeTab, setActiveTab] = useState("dashboard");

  useEffect(() => {
    if (!token) {
      setUser(null);
      setCheckingAuth(false);
      return;
    }
    let active = true;
    setCheckingAuth(true);
    fetchMe(token)
      .then((u) => {
        if (active) setUser(u);
      })
      .catch(() => {
        if (active) {
          localStorage.removeItem(TOKEN_STORAGE_KEY);
          setToken("");
          setUser(null);
        }
      })
      .finally(() => {
        if (active) setCheckingAuth(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  function handleAuthenticated(newToken, loggedInUser) {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setToken(newToken);
    setUser(loggedInUser);
    setActiveTab("dashboard");
  }

  function handleLogout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken("");
    setUser(null);
  }

  if (checkingAuth) {
    return (
      <div className="login-wrapper">
        <div className="card">Restoring session...</div>
      </div>
    );
  }

  if (!token || !user) {
    return <LoginPage onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="app-shell">
      <Navbar
        user={user}
        activeTab={activeTab}
        onChangeTab={setActiveTab}
        onLogout={handleLogout}
      />
      <main className="main-container">
        {activeTab === "upload" ? (
          <UploadMarksPage
            token={token}
            onUploadSuccess={() => setActiveTab("dashboard")}
          />
        ) : activeTab === "lessons" ? (
          <LessonsTopicsPage token={token} />
        ) : activeTab === "settings" ? (
          <SettingsPage token={token} />
        ) : activeTab === "upcoming" ? (
          <UpcomingFeaturesPage />
        ) : (
          <RiskDashboardPage
            token={token}
            onGoToUpload={() => setActiveTab("upload")}
          />
        )}
      </main>
    </div>
  );
}
