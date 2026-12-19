import React, { useEffect, useState } from "react";
import { fetchNebiusSettings, saveNebiusSettings } from "../api/client";

export default function SettingsPage({ token }) {
  const [statusInfo, setStatusInfo] = useState(null);
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("https://api.tokenfactory.eu-south1.nebius.com/v1/");
  const [model, setModel] = useState("zai-org/GLM-5.4");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function loadSettings() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchNebiusSettings(token);
      setStatusInfo(data);
      if (data.base_url) setBaseUrl(data.base_url);
      if (data.model) setModel(data.model);
    } catch (err) {
      setError(err.message || "Failed to load Nebius settings.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSettings();
  }, [token]);

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    setMessage("");
    setError("");
    try {
      const payload = {
        nebius_base_url: baseUrl.trim(),
        nebius_model: model.trim(),
      };
      if (apiKey.trim()) {
        payload.nebius_api_key = apiKey.trim();
      }
      const res = await saveNebiusSettings(token, payload);
      setStatusInfo(res);
      setApiKey("");
      setMessage(
        res.configured
          ? "Nebius API settings saved. AI recommendations and lesson research will use Nebius."
          : "Settings saved. No API key configured, so rule-based fallback remains active."
      );
    } catch (err) {
      setError(err.message || "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleClearKey() {
    setSaving(true);
    setMessage("");
    setError("");
    try {
      const res = await saveNebiusSettings(token, { clear_api_key: true });
      setStatusInfo(res);
      setApiKey("");
      setMessage("Nebius API key cleared. Rule-based fallback is now active.");
    } catch (err) {
      setError(err.message || "Failed to clear API key.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI &amp; Nebius Settings</h1>
          <p className="page-subtitle">
            Configure your Nebius Token Factory API key, endpoint, and model. Stored in backend environment config and never exposed in responses.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {message && <div className="alert alert-success">{message}</div>}

      <div className="card" style={{ maxWidth: 680 }}>
        <h2 className="section-title">
          <span>Nebius Token Factory Configuration</span>
          {statusInfo && (
            <span className={`badge ${statusInfo.configured ? "badge-low" : "badge-medium"}`}>
              {statusInfo.configured
                ? `Configured (${statusInfo.api_key_masked})`
                : "Not Configured (Fallback Mode)"}
            </span>
          )}
        </h2>

        {loading ? (
          <p className="page-subtitle">Loading current configuration...</p>
        ) : (
          <form onSubmit={handleSave}>
            <div className="form-group">
              <label className="form-label" htmlFor="nebius-key">
                Nebius API Key (<code>NEBIUS_API_KEY</code>)
              </label>
              <input
                id="nebius-key"
                type="password"
                className="input"
                placeholder={
                  statusInfo?.configured
                    ? `Current key: ${statusInfo.api_key_masked} (enter new key to replace)`
                    : "Paste your Nebius API key here"
                }
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                autoComplete="off"
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="nebius-url">
                Nebius Base URL
              </label>
              <input
                id="nebius-url"
                type="url"
                className="input"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label" htmlFor="nebius-model">
                Model ID
              </label>
              <input
                id="nebius-model"
                type="text"
                className="input"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                required
              />
            </div>

            <div style={{ display: "flex", gap: 10, justifyContent: "space-between", marginTop: 18 }}>
              <div>
                {statusInfo?.configured && (
                  <button
                    type="button"
                    className="btn"
                    onClick={handleClearKey}
                    disabled={saving}
                  >
                    Clear API Key
                  </button>
                )}
              </div>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Saving..." : "Save Nebius Settings"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

