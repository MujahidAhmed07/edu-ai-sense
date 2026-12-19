import React, { useState } from "react";
import { uploadMarksCsv } from "../api/client";

const LOGICAL_FIELDS = [
  { key: "student", label: "Student ID (hashed on upload)", required: true },
  { key: "course", label: "Course Code", required: true },
  { key: "score", label: "Score", required: true },
  { key: "topic", label: "Topic (required unless Assessment mapped)", required: false },
  { key: "assessment", label: "Assessment (required unless Topic mapped)", required: false },
  { key: "max_score", label: "Max Score (optional, defaults to 100)", required: false },
  { key: "course_name", label: "Course Name (optional)", required: false },
  { key: "semester", label: "Semester (optional)", required: false },
  { key: "attendance", label: "Attendance % (optional)", required: false },
];

const AUTO_ALIASES = {
  student: ["student", "student_id", "anon_id"],
  course: ["course", "course_code", "subject"],
  course_name: ["course_name", "subject_name", "title"],
  semester: ["semester", "term"],
  topic: ["topic", "topic_name", "module"],
  assessment: ["assessment", "assessment_name", "exam"],
  score: ["score", "mark", "marks"],
  max_score: ["max_score", "max_marks", "out_of"],
  attendance: ["attendance", "attendance_percent", "attendance_pct"],
};

function parseCsvLine(line) {
  const result = [];
  let current = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      result.push(current.trim());
      current = "";
    } else {
      current += ch;
    }
  }
  result.push(current.trim());
  return result;
}

export default function UploadMarksPage({ token, onUploadSuccess }) {
  const [file, setFile] = useState(null);
  const [headers, setHeaders] = useState([]);
  const [previewRows, setPreviewRows] = useState([]);
  const [mapping, setMapping] = useState({});
  const [uploading, setUploading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [errorList, setErrorList] = useState([]);
  const [result, setResult] = useState(null);

  function handleFileSelected(selected) {
    if (!selected) return;
    setFile(selected);
    setErrorMsg("");
    setErrorList([]);
    setResult(null);

    const reader = new FileReader();
    reader.onload = () => {
      const text = String(reader.result || "");
      const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
      if (lines.length === 0) {
        setHeaders([]);
        setPreviewRows([]);
        setMapping({});
        return;
      }
      const cols = parseCsvLine(lines[0]);
      setHeaders(cols);
      setPreviewRows(lines.slice(1, 6).map(parseCsvLine));

      const lowerMap = {};
      cols.forEach((c) => {
        lowerMap[c.toLowerCase()] = c;
      });
      const initialMapping = {};
      Object.entries(AUTO_ALIASES).forEach(([logical, aliases]) => {
        const match = aliases.find((a) => lowerMap[a]);
        if (match) {
          initialMapping[logical] = lowerMap[match];
        }
      });
      setMapping(initialMapping);
    };
    reader.readAsText(selected.slice(0, 64 * 1024));
  }

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) {
      setErrorMsg("Please choose a CSV file first.");
      return;
    }
    setUploading(true);
    setErrorMsg("");
    setErrorList([]);
    setResult(null);

    try {
      const cleanMapping = {};
      Object.entries(mapping).forEach(([k, v]) => {
        if (v) cleanMapping[k] = v;
      });
      const res = await uploadMarksCsv(token, file, cleanMapping);
      setResult(res);
    } catch (err) {
      setErrorMsg(err.message || "Upload failed.");
      setErrorList(err.errors || []);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Upload Historical Marks CSV</h1>
          <p className="page-subtitle">
            Map CSV columns to EduInsight fields. Student IDs are hashed immediately before storage.
          </p>
        </div>
      </div>

      <div className="alert alert-info">
        <strong>Privacy Guarantee:</strong> Original student IDs are cryptographically hashed before storage and are never saved in the database, logs, or sent to any AI service.
      </div>

      {errorMsg && (
        <div className="alert alert-error">
          <strong>{errorMsg}</strong>
          {errorList.length > 0 && (
            <ul style={{ margin: "8px 0 0 18px", padding: 0 }}>
              {errorList.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {result && (
        <div className="alert alert-success">
          <strong>Upload succeeded!</strong> Processed{" "}
          <strong>{result.courses_processed}</strong> course(s) ({result.course_codes.join(", ")}),{" "}
          <strong>{result.students_anonymised}</strong> anonymised students, and{" "}
          <strong>{result.marks_inserted}</strong> marks.
          <div style={{ marginTop: 10 }}>
            <button type="button" className="btn btn-primary" onClick={onUploadSuccess}>
              View Risk Ranking Dashboard
            </button>
          </div>
        </div>
      )}

      <form className="card" onSubmit={handleUpload}>
        <label className="dropzone" style={{ display: "block" }}>
          <input
            type="file"
            accept=".csv,text/csv"
            style={{ display: "none" }}
            onChange={(e) => handleFileSelected(e.target.files?.[0])}
          />
          <div style={{ fontWeight: 700, marginBottom: 4 }}>
            {file ? `Selected: ${file.name}` : "Click to select a student marks CSV file"}
          </div>
          <div className="kpi-meta">
            Required columns: student, course, topic or assessment, and score. (Try{" "}
            <code>data/demo_marks.csv</code>)
          </div>
        </label>

        {headers.length > 0 && (
          <>
            <h2 className="section-title" style={{ marginTop: 22 }}>
              <span>Column Mapping</span>
              <span className="kpi-meta">{headers.length} CSV columns detected</span>
            </h2>
            <div className="mapping-grid">
              {LOGICAL_FIELDS.map((field) => (
                <div key={field.key}>
                  <label className="form-label" htmlFor={`map-${field.key}`}>
                    {field.label} {field.required && <span style={{ color: "var(--danger)" }}>*</span>}
                  </label>
                  <select
                    id={`map-${field.key}`}
                    className="select"
                    value={mapping[field.key] || ""}
                    onChange={(e) =>
                      setMapping((prev) => ({ ...prev, [field.key]: e.target.value }))
                    }
                  >
                    <option value="">-- Not mapped --</option>
                    {headers.map((h) => (
                      <option key={h} value={h}>
                        {h}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>

            {previewRows.length > 0 && (
              <div style={{ marginTop: 18 }}>
                <div className="form-label">First {previewRows.length} rows preview (local browser only)</div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        {headers.map((h) => (
                          <th key={h}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {previewRows.map((row, idx) => (
                        <tr key={idx}>
                          {headers.map((h, cIdx) => (
                            <td key={`${idx}-${h}`}>{row[cIdx] ?? ""}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}

        <div style={{ marginTop: 20, display: "flex", justifyContent: "flex-end" }}>
          <button type="submit" className="btn btn-primary" disabled={!file || uploading}>
            {uploading ? "Validating & Anonymising..." : "Validate, Anonymise & Upload"}
          </button>
        </div>
      </form>
    </div>
  );
}
