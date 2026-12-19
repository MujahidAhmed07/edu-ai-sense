"""Generate a 1,000-record historical student marks CSV with clear weak topics."""

from __future__ import annotations

import csv
import random
from pathlib import Path

OUT_PATH = Path(__file__).resolve().parent / "historical_1000_marks.csv"

SEMESTERS = ["2024-S1", "2024-S2", "2025-S1", "2025-S2"]

COURSES = [
    {
        "code": "NET305",
        "name": "Computer Networks",
        "base_mean": 76.0,
        "semester_deltas": {"2024-S1": 4.0, "2024-S2": 1.0, "2025-S1": -2.0, "2025-S2": -5.0},
        "weak_topics": {
            "Subnetting & CIDR": 36.0,
            "TCP Congestion Control": 41.0,
        },
        "topics": [
            "OSI & TCP/IP Layers",
            "Subnetting & CIDR",
            "Routing Protocols (OSPF/BGP)",
            "TCP Congestion Control",
            "HTTP, DNS & TLS",
        ],
    },
    {
        "code": "SEC210",
        "name": "Applied Cybersecurity",
        "base_mean": 78.0,
        "semester_deltas": {"2024-S1": -2.0, "2024-S2": 0.0, "2025-S1": 2.0, "2025-S2": 3.0},
        "weak_topics": {
            "SQL Injection & XSS Defense": 38.0,
            "Public Key Infrastructure (PKI)": 43.0,
        },
        "topics": [
            "Threat Modeling & Risk",
            "Authentication & Password Hashing",
            "SQL Injection & XSS Defense",
            "Public Key Infrastructure (PKI)",
            "Security Auditing & Logging",
        ],
    },
]


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, value)), 1)


def main() -> None:
    rng = random.Random(2026)
    fieldnames = [
        "student_id",
        "course_code",
        "course_name",
        "semester",
        "topic",
        "assessment",
        "score",
        "max_score",
        "attendance_percent",
    ]
    rows: list[dict[str, object]] = []
    stu_num = 5000

    # 2 courses * 4 semesters * 25 students * 5 topics = 1,000 exact rows
    for course in COURSES:
        for sem in SEMESTERS:
            sem_delta = course["semester_deltas"][sem]
            for _ in range(25):
                stu_num += 1
                raw_id = f"OLD-STU-{stu_num}"
                aptitude = rng.gauss(0.0, 8.5)
                attendance = _clamp(76.0 + aptitude * 0.6 + rng.gauss(0.0, 6.0), 40.0, 100.0)
                for idx, topic in enumerate(course["topics"], start=1):
                    mean = course["weak_topics"].get(topic, course["base_mean"])
                    score = _clamp(mean + sem_delta + aptitude + rng.gauss(0.0, 7.5))
                    rows.append(
                        {
                            "student_id": raw_id,
                            "course_code": course["code"],
                            "course_name": course["name"],
                            "semester": sem,
                            "topic": topic,
                            "assessment": f"Historical Exam {idx}",
                            "score": score,
                            "max_score": 100.0,
                            "attendance_percent": attendance,
                        }
                    )

    with OUT_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Generated {len(rows)} rows at {OUT_PATH}")


if __name__ == "__main__":
    main()
