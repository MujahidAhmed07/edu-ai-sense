import React, { useEffect, useState } from "react";
import {
  fetchAISettings,
  fetchSupabaseSettings,
  saveAISettings,
  saveSupabaseSettings,
} from "../api/client";

const OPENROUTER_MODELS = [
  "openrouter/free",
  "openai/gpt-4o-mini",
  "anthropic/claude-3.5-sonnet",
  "google/gemini-2.0-flash-001",
  "deepseek/deepseek-chat-v3-0324",
  "meta-llama/llama-3.3-70b-instruct:free",
];

export default function SettingsPage({ token }) {
  const [info, setInfo] = useState(null);
  const [provider, setProvider] = useState("openrouter");

  const [openrouterKey, setOpenrouterKey] = useState("");
  const [openrouterUrl, setOpenrouterUrl] = useState("https://openrouter.ai/api/v1");
  const [openrouterModel, setOpenrouterModel] = useState("openrouter/free");

  const [nebiusKey, setNebiusKey] = useState("");
  const [nebiusUrl, setNebiusUrl] = useState("https://api.tokenfactory.eu-south1.nebius.com/v1/");
  const [nebiusModel, setNebiusModel] = useState("zai-org/GLM-5.4");

  const [supabaseInfo, setSupabaseInfo] = useState(null);
  const [supabaseUrl, setSupabaseUrl] = useState("https://mluzsldwktyyfyeaxhrt.supabase.co");
  const [supabaseKey, setSupabaseKey] = useState("");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function loadSettings() {
    setLoading(true);
    setError("");
    try {
      const [data, supaData] = await Promise.all([
        fetchAISettings(token),
        fetchSupabaseSettings(token).catch(() => null),
      ]);
      setInfo(data);
      if (supaData) {
        setSupabaseInfo(supaData);
        if (supaData.url) setSupabaseUrl(supaData.url);
      }
      setProvider(data.active_provider || data.ai_provider || "openrouter");
      if (data.openrouter) {
        setOpenrouterUrl(data.openrouter.base_url || "https://openrouter.ai/api/v1");
        setOpenrouterModel(data.openrouter.model || "openrouter/free");
      }
      if (data.nebius) {
        setNebiusUrl(
          data.nebius.base_url || "https://api.tokenfactory.eu-south1.nebius.com/v1/"
        );
        setNebiusModel(data.nebius.model || "zai-org/GLM-5.4");
      }
    } catch (err) {
      setError(err.message || "Failed to load AI settings.");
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
        ai_provider: provider,
        openrouter_base_url: openrouterUrl.trim(),
        openrouter_model: openrouterModel.trim(),
        nebius_base_url: nebiusUrl.trim(),
        nebius_model: nebiusModel.trim(),
      };
      if (openrouterKey.trim()) payload.openrouter_api_key = openrouterKey.trim();
      if (nebiusKey.trim()) payload.nebius_api_key = nebiusKey.trim();

      const res = await saveAISettings(token, payload);
      if (supabaseUrl.trim() || supabaseKey.trim()) {
        const supaPayload = { supabase_url: supabaseUrl.trim() };
        if (supabaseKey.trim()) supaPayload.supabase_key = supabaseKey.trim();
        const supaRes = await saveSupabaseSettings(token, supaPayload);
        setSupabaseInfo(supaRes);
        setSupabaseKey("");
      }
      setInfo(res);
      setOpenrouterKey("");
      setNebiusKey("");
      setMessage(
        res.active_configured
          ? `Saved! Active provider is ${res.active_provider.toUpperCase()}. Recommendations and lesson research will use it.`
          : "Settings saved. Active provider has no key set yet, so rule-based fallback remains active."
      );
    } catch (err) {
      setError(err.message || "Failed to save AI settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleClearKey(target) {
    setSaving(true);
    setMessage("");
    setError("");
    try {
      const payload =
        target === "openrouter"
          ? { clear_openrouter_key: true }
          : { clear_nebius_key: true };
      const res = await saveAISettings(token, payload);
      setInfo(res);
      setMessage(`Cleared ${target} API key.`);
    } catch (err) {
      setError(err.message || "Failed to clear key.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Provider Settings (OpenRouter &amp; Nebius)</h1>
          <p className="page-subtitle">
            Choose between OpenRouter or Nebius Token Factory for AI recommendations and browser lesson research. Keys are masked and never returned in responses.
          </p>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {message && <div className="alert alert-success">{message}</div>}

      {loading ? (
        <div className="card">Loading AI settings...</div>
      ) : (
        <form onSubmit={handleSave}>
          <div className="card" style={{ marginBottom: 20 }}>
            <h2 className="section-title">
              <span>Active AI Provider</span>
              {info && (
                <span className={`badge ${info.active_configured ? "badge-low" : "badge-medium"}`}>
                  {info.active_configured
                    ? `Active: ${info.active_provider.toUpperCase()}`
                    : "No Active Key (Fallback Mode)"}
                </span>
              )}
            </h2>

            <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
              <button
                type="button"
                className={`btn ${provider === "openrouter" ? "btn-primary" : ""}`}
                onClick={() => setProvider("openrouter")}
              >
                OpenRouter API
              </button>
              <button
                type="button"
                className={`btn ${provider === "nebius" ? "btn-primary" : ""}`}
                onClick={() => setProvider("nebius")}
              >
                Nebius Token Factory
              </button>
            </div>
          </div>

          <div className="grid-2" style={{ marginTop: 0 }}>
            {/* OpenRouter Card */}
            <div
              className="card"
              style={{
                borderColor:
                  provider === "openrouter" ? "rgba(55, 48, 163, 0.24)" : "var(--border)",
                background:
                  provider === "openrouter" ? "rgba(255, 255, 255, 0.96)" : "var(--surface)",
              }}
            >
              <h2 className="section-title">
                <span>OpenRouter Configuration</span>
                <span
                  className={`badge ${
                    info?.openrouter?.configured ? "badge-low" : "badge-neutral"
                  }`}
                >
                  {info?.openrouter?.configured
                    ? `Key: ${info.openrouter.api_key_masked}`
                    : "Not configured"}
                </span>
              </h2>

              <div className="form-group">
                <label className="form-label" htmlFor="or-key">
                  OpenRouter API Key (<code>OPENROUTER_API_KEY</code>)
                </label>
                <input
                  id="or-key"
                  type="password"
                  className="input"
                  placeholder={
                    info?.openrouter?.configured
                      ? `Saved (${info.openrouter.api_key_masked}) — paste to replace`
                      : "sk-or-v1-..."
                  }
                  value={openrouterKey}
                  onChange={(e) => setOpenrouterKey(e.target.value)}
                  autoComplete="off"
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="or-url">
                  OpenRouter Base URL
                </label>
                <input
                  id="or-url"
                  type="url"
                  className="input"
                  value={openrouterUrl}
                  onChange={(e) => setOpenrouterUrl(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="or-model">
                  OpenRouter Model ID
                </label>
                <input
                  id="or-model"
                  type="text"
                  className="input"
                  value={openrouterModel}
                  onChange={(e) => setOpenrouterModel(e.target.value)}
                  required
                />
                <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 8 }}>
                  {OPENROUTER_MODELS.map((m) => (
                    <button
                      key={m}
                      type="button"
                      className="badge badge-neutral"
                      style={{ cursor: "pointer", border: "none", padding: "4px 8px" }}
                      onClick={() => setOpenrouterModel(m)}
                    >
                      {m}
                    </button>
                  ))}
                </div>
              </div>

              {info?.openrouter?.configured && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => handleClearKey("openrouter")}
                  disabled={saving}
                >
                  Clear OpenRouter Key
                </button>
              )}
            </div>

            {/* Nebius Card */}
            <div
              className="card"
              style={{
                borderColor:
                  provider === "nebius" ? "rgba(55, 48, 163, 0.24)" : "var(--border)",
                background:
                  provider === "nebius" ? "rgba(255, 255, 255, 0.96)" : "var(--surface)",
              }}
            >
              <h2 className="section-title">
                <span>Nebius Configuration</span>
                <span
                  className={`badge ${
                    info?.nebius?.configured ? "badge-low" : "badge-neutral"
                  }`}
                >
                  {info?.nebius?.configured
                    ? `Key: ${info.nebius.api_key_masked}`
                    : "Not configured"}
                </span>
              </h2>

              <div className="form-group">
                <label className="form-label" htmlFor="nb-key">
                  Nebius API Key (<code>NEBIUS_API_KEY</code>)
                </label>
                <input
                  id="nb-key"
                  type="password"
                  className="input"
                  placeholder={
                    info?.nebius?.configured
                      ? `Saved (${info.nebius.api_key_masked}) — paste to replace`
                      : "Paste your Nebius API key"
                  }
                  value={nebiusKey}
                  onChange={(e) => setNebiusKey(e.target.value)}
                  autoComplete="off"
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="nb-url">
                  Nebius Base URL
                </label>
                <input
                  id="nb-url"
                  type="url"
                  className="input"
                  value={nebiusUrl}
                  onChange={(e) => setNebiusUrl(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="nb-model">
                  Nebius Model ID
                </label>
                <input
                  id="nb-model"
                  type="text"
                  className="input"
                  value={nebiusModel}
                  onChange={(e) => setNebiusModel(e.target.value)}
                  required
                />
              </div>

              {info?.nebius?.configured && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => handleClearKey("nebius")}
                  disabled={saving}
                >
                  Clear Nebius Key
                </button>
              )}
            </div>
          </div>

          <div className="card" style={{ marginTop: 20 }}>
            <h2 className="section-title">
              <span>Supabase Tracking Sync (<code>lesson_analysis_events</code>)</span>
              <span
                className={`badge ${
                  supabaseInfo?.configured ? "badge-low" : "badge-neutral"
                }`}
              >
                {supabaseInfo?.configured
                  ? `Connected (${supabaseInfo.key_masked || "key saved"})`
                  : "Not configured"}
              </span>
            </h2>
            <p className="page-subtitle" style={{ marginBottom: 14 }}>
              Syncs every lesson analysis event (valid, fake/Lorem ipsum, abandoned/outdated, useless) to your Supabase table. Run <code>backend/supabase_schema.sql</code> in Supabase SQL Editor and use your <code>sb_secret_...</code> / <code>service_role</code> key for server inserts.
            </p>
            <div className="grid-2" style={{ marginTop: 0 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="supa-url">
                  Supabase Project URL (<code>SUPABASE_URL</code>)
                </label>
                <input
                  id="supa-url"
                  type="url"
                  className="input"
                  value={supabaseUrl}
                  onChange={(e) => setSupabaseUrl(e.target.value)}
                />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="supa-key">
                  Supabase Key (<code>SUPABASE_KEY</code>)
                </label>
                <input
                  id="supa-key"
                  type="password"
                  className="input"
                  placeholder={
                    supabaseInfo?.configured
                      ? `Saved (${supabaseInfo.key_masked}) — paste to replace`
                      : "sb_secret_... or service_role key"
                  }
                  value={supabaseKey}
                  onChange={(e) => setSupabaseKey(e.target.value)}
                  autoComplete="off"
                />
              </div>
            </div>
          </div>

          <div style={{ marginTop: 18, display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : `Save Settings (Use ${provider === "openrouter" ? "OpenRouter" : "Nebius"})`}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
