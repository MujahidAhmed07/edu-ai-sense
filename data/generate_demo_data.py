"""Generate synthetic demo CSV datasets and optionally seed the SQLite database.

Usage (from backend/ or project root):
    python ../data/generate_demo_data.py
    python ../data/generate_demo_data.py --seed-db
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
BACKEND_DIR = DATA_DIR.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

SEMESTERS = ["2025-S1", "2025-S2", "2026-S1"]

# 3 courses, 8 to 12 topics each.
# DB202 intentionally omits NoSQL/document databases to represent an outdated syllabus.
COURSES_SPEC = [
    {
        "code": "DB202",
        "name": "Database Systems",
        "current_semester": "2026-S1",
        "base_mean": 62.0,
        "semester_deltas": {"2025-S1": 4.0, "2025-S2": 0.0, "2026-S1": -5.0},
        "weak_topics": {
            "Query Optimization & Indexing": 39.0,
            "Transactions & Concurrency Control": 42.0,
        },
        "topics": [
            "Relational Data Model",
            "Entity-Relationship Modeling",
            "SQL Fundamentals & Joins",
            "Subqueries & Views",
            "Normalization (1NF to BCNF)",
            "File Organization & Storage",
            "Query Optimization & Indexing",
            "Transactions & Concurrency Control",
            "Database Recovery & Security",
        ],
    },
    {
        "code": "CS101",
        "name": "Data Structures & Algorithms",
        "current_semester": "2026-S1",
        "base_mean": 67.0,
        "semester_deltas": {"2025-S1": 2.0, "2025-S2": 0.0, "2026-S1": -2.0},
        "weak_topics": {
            "Graph Traversal (BFS & DFS)": 44.0,
            "Dynamic Programming": 40.0,
        },
        "topics": [
            "Asymptotic Complexity (Big-O)",
            "Arrays & Linked Lists",
            "Stacks & Queues",
            "Recursion & Divide and Conquer",
            "Hash Tables",
            "Binary Search Trees",
            "Heaps & Priority Queues",
            "Sorting Algorithms",
            "Graph Traversal (BFS & DFS)",
            "Dynamic Programming",
        ],
    },
    {
        "code": "SE301",
        "name": "Software Engineering",
        "current_semester": "2026-S1",
        "base_mean": 75.0,
        "semester_deltas": {"2025-S1": -3.0, "2025-S2": 0.0, "2026-S1": 4.0},
        "weak_topics": {
            "Integration & System Testing": 46.0,
            "CI/CD & Release Automation": 48.0,
        },
        "topics": [
            "Software Development Lifecycles",
            "Requirements Engineering",
            "System Architecture & Design Patterns",
            "Version Control & Code Review",
            "Unit Testing & Mocking",
            "Integration & System Testing",
            "CI/CD & Release Automation",
            "Maintenance & Technical Debt",
        ],
    },
]


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, value)), 1)


def generate_csv_files(output_dir: Path = DATA_DIR, seed: int = 42) -> dict[str, Path]:
    """Generate synthetic marks CSV files with 150 students per course across 3 semesters."""
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    marks_csv_path = output_dir / "demo_marks.csv"
    small_csv_path = output_dir / "demo_small_course.csv"
    syllabus_json_path = output_dir / "demo_syllabus.json"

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
    student_counter = 1000

    for course in COURSES_SPEC:
        # 50 students per semester * 3 semesters = 150 students per course
        for semester in SEMESTERS:
            sem_delta = course["semester_deltas"][semester]
            for _ in range(50):
                student_counter += 1
                raw_student_id = f"STU{student_counter}"
                student_aptitude = rng.gauss(0.0, 9.5)
                attendance_pct = _clamp(78.0 + student_aptitude * 0.7 + rng.gauss(0, 6), 35.0, 100.0)

                for idx, topic_name in enumerate(course["topics"], start=1):
                    if topic_name in course["weak_topics"]:
                        topic_mean = course["weak_topics"][topic_name]
                    else:
                        topic_mean = course["base_mean"] + 6.0

                    score = _clamp(topic_mean + sem_delta + student_aptitude + rng.gauss(0, 8.5))
                    rows.append(
                        {
                            "student_id": raw_student_id,
                            "course_code": course["code"],
                            "course_name": course["name"],
                            "semester": semester,
                            "topic": topic_name,
                            "assessment": f"Module {idx} Quiz",
                            "score": score,
                            "max_score": 100.0,
                            "attendance_percent": attendance_pct,
                        }
                    )

    with marks_csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Small course sample (< 30 records) to exercise the small-data rule.
    small_rows = []
    for i in range(1, 16):
        small_rows.append(
            {
                "student_id": f"STU9{i:03d}",
                "course_code": "ML105",
                "course_name": "Applied Machine Learning",
                "semester": "2026-S1",
                "topic": "Linear Regression" if i <= 8 else "Model Evaluation",
                "assessment": "Lab 1",
                "score": _clamp(68.0 - (i * 1.5)),
                "max_score": 100.0,
                "attendance_percent": 85.0,
            }
        )

    with small_csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(small_rows)

    syllabus_payload = [
        {
            "code": c["code"],
            "name": c["name"],
            "semester": c["current_semester"],
            "topics": c["topics"],
        }
        for c in COURSES_SPEC
    ]
    syllabus_json_path.write_text(json.dumps(syllabus_payload, indent=2), encoding="utf-8")

    return {
        "demo_marks": marks_csv_path,
        "demo_small_course": small_csv_path,
        "demo_syllabus": syllabus_json_path,
    }


def seed_database(marks_csv_path: Path = DATA_DIR / "demo_marks.csv") -> dict[str, int]:
    """Seed SQLite database with demo users, courses, topics, anonymised students, marks, and attendance."""
    from app.database import SessionLocal, init_db
    from app.models import Attendance, Course, Mark, Student, Topic, User
    from app.services.security import hash_password, hash_student_id

    if not marks_csv_path.exists():
        generate_csv_files(marks_csv_path.parent)

    init_db()
    db = SessionLocal()
    try:
        # Ensure demo staff user exists
        staff = db.query(User).filter(User.email == "staff@eduinsight.edu").first()
        if not staff:
            staff = User(
                role="staff",
                email="staff@eduinsight.edu",
                password_hash=hash_password("staff1234"),
                anon_id=None,
            )
            db.add(staff)
            db.flush()

        # Skip seeding courses/marks if courses already populated
        if db.query(Course).count() > 0:
            db.commit()
            return {
                "courses": db.query(Course).count(),
                "topics": db.query(Topic).count(),
                "students": db.query(Student).count(),
                "marks": db.query(Mark).count(),
            }

        course_map: dict[str, Course] = {}
        topic_map: dict[tuple[int, str], Topic] = {}
        for c_spec in COURSES_SPEC:
            course = Course(
                code=c_spec["code"],
                name=c_spec["name"],
                semester=c_spec["current_semester"],
                staff_id=staff.id,
            )
            db.add(course)
            db.flush()
            course_map[c_spec["code"]] = course
            for order_idx, t_name in enumerate(c_spec["topics"], start=1):
                topic = Topic(course_id=course.id, name=t_name, order=order_idx)
                db.add(topic)
                db.flush()
                topic_map[(course.id, t_name)] = topic

        student_cache: dict[tuple[str, int], Student] = {}
        attendance_seen: set[tuple[int, int]] = set()
        first_anon_id: str | None = None

        with marks_csv_path.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                course = course_map[row["course_code"]]
                # Anonymise student ID immediately; raw student_id is never stored.
                anon_id = hash_student_id(row["student_id"])
                if first_anon_id is None:
                    first_anon_id = anon_id

                key = (anon_id, course.id)
                student = student_cache.get(key)
                if student is None:
                    student = Student(anon_id=anon_id, course_id=course.id)
                    db.add(student)
                    db.flush()
                    student_cache[key] = student

                if (student.id, course.id) not in attendance_seen:
                    db.add(
                        Attendance(
                            student_id=student.id,
                            course_id=course.id,
                            percent=float(row["attendance_percent"]),
                        )
                    )
                    attendance_seen.add((student.id, course.id))

                topic = topic_map.get((course.id, row["topic"]))
                db.add(
                    Mark(
                        student_id=student.id,
                        course_id=course.id,
                        topic_id=topic.id if topic else None,
                        assessment=row["assessment"],
                        semester=row["semester"],
                        score=float(row["score"]),
                        max_score=float(row["max_score"]),
                    )
                )

        # Ensure demo student user exists, linked only via hashed anon_id
        student_user = db.query(User).filter(User.email == "student@eduinsight.edu").first()
        if not student_user and first_anon_id:
            student_user = User(
                role="student",
                email="student@eduinsight.edu",
                password_hash=hash_password("student1234"),
                anon_id=first_anon_id,
            )
            db.add(student_user)

        db.commit()
        return {
            "courses": db.query(Course).count(),
            "topics": db.query(Topic).count(),
            "students": db.query(Student).count(),
            "marks": db.query(Mark).count(),
        }
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate demo CSVs and optionally seed DB.")
    parser.add_argument(
        "--seed-db",
        action="store_true",
        help="Also populate the SQLite database with anonymised demo data and demo users.",
    )
    args = parser.parse_args()

    paths = generate_csv_files()
    for label, path in paths.items():
        print(f"Generated {label}: {path}")

    if args.seed_db:
        counts = seed_database(paths["demo_marks"])
        print(f"Seeded database: {counts}")


if __name__ == "__main__":
    main()
