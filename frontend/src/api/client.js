/**
 * API client for the EduInsight AI FastAPI backend.
 */

const API_BASE = (
  import.meta.env.VITE_API_URL ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "")
).replace(/\/+$/, "");

function authHeaders(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function handleResponse(res) {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    if (detail && typeof detail === "object" && Array.isArray(detail.errors)) {
      const err = new Error(detail.message || "Request failed");
      err.errors = detail.errors;
      throw err;
    }
    throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
  return data;
}

export async function login(email, password) {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  return handleResponse(res);
}

export async function fetchMe(token) {
  const res = await fetch(`${API_BASE}/auth/me`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function fetchCourses(token) {
  const res = await fetch(`${API_BASE}/courses`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function fetchCourseRisk(token, courseId) {
  const res = await fetch(`${API_BASE}/courses/${courseId}/risk`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function fetchWeakTopics(token, courseId) {
  const res = await fetch(`${API_BASE}/courses/${courseId}/topics/weak`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function uploadMarksCsv(token, file, mapping) {
  const formData = new FormData();
  formData.append("file", file);
  if (mapping && Object.keys(mapping).length > 0) {
    formData.append("mapping", JSON.stringify(mapping));
  }
  const res = await fetch(`${API_BASE}/upload/marks`, {
    method: "POST",
    headers: authHeaders(token),
    body: formData,
  });
  return handleResponse(res);
}

export async function fetchAISettings(token) {
  const res = await fetch(`${API_BASE}/settings/ai`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function saveAISettings(token, payload) {
  const res = await fetch(`${API_BASE}/settings/ai`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchNebiusSettings(token) {
  const res = await fetch(`${API_BASE}/settings/nebius`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function saveNebiusSettings(token, payload) {
  const res = await fetch(`${API_BASE}/settings/nebius`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchRecommendations(token, courseId) {
  const res = await fetch(`${API_BASE}/courses/${courseId}/recommendations`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function generateRecommendations(token, courseId) {
  const res = await fetch(`${API_BASE}/courses/${courseId}/recommendations/generate`, {
    method: "POST",
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function fetchLessons(courseId) {
  const qs = courseId ? `?course_id=${courseId}` : "";
  const res = await fetch(`${API_BASE}/lesson/list${qs}`);
  return handleResponse(res);
}

export async function fetchLessonAnalytics() {
  const res = await fetch(`${API_BASE}/lesson/analytics`);
  return handleResponse(res);
}

export async function fetchSupabaseSettings(token) {
  const res = await fetch(`${API_BASE}/settings/supabase`, {
    headers: authHeaders(token),
  });
  return handleResponse(res);
}

export async function saveSupabaseSettings(token, payload) {
  const res = await fetch(`${API_BASE}/settings/supabase`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...authHeaders(token) },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export const EXTENSION_DOWNLOAD_URL = `${API_BASE}/extension/download`;
export const DEMO_LESSON_URL = `${API_BASE}/demo-lesson`;

export async function analyzeLessonText(payload) {
  const res = await fetch(`${API_BASE}/lesson/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source: "web", ...payload }),
  });
  return handleResponse(res);
}
