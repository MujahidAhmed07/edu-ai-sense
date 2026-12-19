import React, { useState } from "react";
import { login } from "../api/client";

export default function LoginPage({ onAuthenticated }) {
  const [email, setEmail] = useState("staff@eduinsight.edu");
  const [password, setPassword] = useState("staff1234");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const data = await login(email, password);
      onAuthenticated(data.access_token, data.user);
    } catch (err) {
      setError(err.message || "Sign in failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrapper">
      <div className="card login-card">
        <div className="brand" style={{ marginBottom: 8 }}>
          <div className="brand-badge">EI</div>
          <span>EduInsight AI</span>
        </div>
        <p className="page-subtitle" style={{ marginBottom: 20 }}>
          Staff Portal for Subject Risk Ranking &amp; Curriculum Insights
        </p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label" htmlFor="email">
              Email
            </label>
            <input
              id="email"
              className="input"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              className="input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: "100%", marginTop: 6 }}
            disabled={loading}
          >
            {loading ? "Signing in..." : "Sign in to Staff Portal"}
          </button>
        </form>

        <div className="alert alert-info" style={{ marginTop: 18, marginBottom: 0 }}>
          <strong>Demo Staff Account:</strong>
          <div>
            <code>staff@eduinsight.edu</code> / <code>staff1234</code>
          </div>
        </div>
      </div>
    </div>
  );
}
