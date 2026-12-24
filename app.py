"""
EduPulse — School Management System (Python + Flask + MySQL)
- Session-based authentication with salted password hashing
- Full REST CRUD API (GET, POST, PUT/PATCH, DELETE) with JSON responses
- Relational SQL JOINs & strictly parameterized queries across:
  users, departments, courses, students, enrollments
"""

import os
from functools import wraps
from flask import Flask, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, get_engine_info, init_database, query_all, query_one

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "edupulse-dev-secret-change-me")

# Initialize database schema & starter records on boot
init_database(seed_demo=True)


# ---------- Helpers ----------
def compute_grade(score: int) -> str:
    if score >= 70:
        return "A"
    if score >= 60:
        return "B"
    if score >= 50:
        return "C"
    if score >= 45:
        return "D"
    if score >= 40:
        return "E"
    return "F"


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required. Please sign in."}), 401
        return fn(*args, **kwargs)
    return wrapper


def serialize_student(row: dict) -> dict:
    return {
        "id": row["id"],
        "matric_no": row["matric_no"],
        "full_name": row["full_name"],
        "email": row["email"],
        "level": int(row["level"]),
        "gpa": round(float(row["gpa"]), 2),
        "status": row["status"],
        "department_id": row["department_id"],
        "dept_code": row.get("dept_code", ""),
        "dept_name": row.get("dept_name", ""),
        "enrolled_courses": int(row.get("enrolled_courses", 0)),
    }


def fetch_students_joined():
    rows = query_all(
        """
        SELECT
          s.id, s.matric_no, s.full_name, s.email, s.level, s.gpa, s.status,
          s.department_id,
          d.code AS dept_code,
          d.name AS dept_name,
          COUNT(e.id) AS enrolled_courses
        FROM students s
        INNER JOIN departments d ON s.department_id = d.id
        LEFT JOIN enrollments e ON e.student_id = s.id
        GROUP BY s.id, d.id, d.code, d.name
        ORDER BY s.id DESC
        """
    )
    return [serialize_student(r) for r in rows]


def fetch_courses_joined():
    rows = query_all(
        """
        SELECT
          c.id, c.course_code, c.title, c.credits, c.instructor, c.department_id,
          d.code AS dept_code,
          d.name AS dept_name,
          COUNT(e.id) AS student_count
        FROM courses c
        INNER JOIN departments d ON c.department_id = d.id
        LEFT JOIN enrollments e ON e.course_id = c.id
        GROUP BY c.id, d.id, d.code, d.name
        ORDER BY c.course_code ASC
        """
    )
    return [
        {
            "id": r["id"],
            "course_code": r["course_code"],
            "title": r["title"],
            "credits": int(r["credits"]),
            "instructor": r["instructor"],
            "department_id": r["department_id"],
            "dept_code": r["dept_code"],
            "dept_name": r["dept_name"],
            "student_count": int(r["student_count"]),
        }
        for r in rows
    ]


def fetch_enrollments_joined():
    rows = query_all(
        """
        SELECT
          e.id, e.student_id, e.course_id, e.semester, e.score, e.grade,
          s.matric_no, s.full_name AS student_name,
          c.course_code, c.title AS course_title, c.credits,
          d.code AS dept_code
        FROM enrollments e
        INNER JOIN students s ON e.student_id = s.id
        INNER JOIN courses c ON e.course_id = c.id
        INNER JOIN departments d ON c.department_id = d.id
        ORDER BY e.id DESC
        """
    )
    return [
        {
            "id": r["id"],
            "student_id": r["student_id"],
            "course_id": r["course_id"],
            "semester": r["semester"],
            "score": int(r["score"]),
            "grade": r["grade"],
            "matric_no": r["matric_no"],
            "student_name": r["student_name"],
            "course_code": r["course_code"],
            "course_title": r["course_title"],
            "credits": int(r["credits"]),
            "dept_code": r["dept_code"],
        }
        for r in rows
    ]


def fetch_departments_summary():
    rows = query_all(
        """
        SELECT
          d.id, d.code, d.name, d.hod,
          COUNT(DISTINCT s.id) AS student_count,
          COUNT(DISTINCT c.id) AS course_count
        FROM departments d
        LEFT JOIN students s ON s.department_id = d.id
        LEFT JOIN courses c ON c.department_id = d.id
        GROUP BY d.id, d.code, d.name, d.hod
        ORDER BY d.code ASC
        """
    )
    return [
        {
            "id": r["id"],
            "code": r["code"],
            "name": r["name"],
            "hod": r["hod"],
            "student_count": int(r["student_count"]),
            "course_count": int(r["course_count"]),
        }
        for r in rows
    ]


def build_dashboard_payload():
    students = fetch_students_joined()
    courses = fetch_courses_joined()
    enrollments = fetch_enrollments_joined()
    departments = fetch_departments_summary()

    total_students = len(students)
    active_students = sum(1 for s in students if s["status"] == "active")
    avg_gpa = round(sum(s["gpa"] for s in students) / total_students, 2) if total_students else 0.0
    avg_score = round(sum(e["score"] for e in enrollments) / len(enrollments), 1) if enrollments else 0.0

    return {
        "students": students,
        "courses": courses,
        "enrollments": enrollments,
        "departments": departments,
        "stats": {
            "total_students": total_students,
            "active_students": active_students,
            "avg_gpa": avg_gpa,
            "total_courses": len(courses),
            "total_enrollments": len(enrollments),
            "avg_score": avg_score,
            "total_departments": len(departments),
        },
        "db": get_engine_info(),
    }


# ---------- Frontend Entry Route ----------
@app.route("/")
def index():
    return render_template("index.html")


# ---------- Authentication Routes ----------
@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False, "user": None, "db": get_engine_info()})

    user = query_one(
        "SELECT id, full_name, email, role FROM users WHERE id = %s",
        (user_id,),
    )
    if not user:
        session.clear()
        return jsonify({"authenticated": False, "user": None, "db": get_engine_info()})

    return jsonify({"authenticated": True, "user": user, "db": get_engine_info()})


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    user = query_one(
        "SELECT id, full_name, email, password_hash, role FROM users WHERE LOWER(email) = %s",
        (email,),
    )
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session["user_id"] = user["id"]
    return jsonify({
        "authenticated": True,
        "user": {
            "id": user["id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
        },
        "db": get_engine_info(),
    })


@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    role = str(data.get("role", "registrar")).strip().lower()
    if role not in ("admin", "registrar", "lecturer"):
        role = "registrar"

    if not full_name or not email or len(password) < 6:
        return jsonify({"error": "Full name, valid email, and password (6+ chars) are required."}), 400

    existing = query_one("SELECT id FROM users WHERE LOWER(email) = %s", (email,))
    if existing:
        return jsonify({"error": "An account with this email already exists."}), 409

    user_id, _ = execute(
        "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
        (full_name, email, generate_password_hash(password), role),
    )
    session["user_id"] = user_id
    return jsonify({
        "authenticated": True,
        "user": {"id": user_id, "full_name": full_name, "email": email, "role": role},
        "db": get_engine_info(),
    }), 201


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    session.clear()
    return jsonify({"ok": True})


# ---------- Dashboard Aggregate ----------
@app.route("/api/dashboard", methods=["GET"])
@login_required
def api_dashboard():
    return jsonify(build_dashboard_payload())


# ---------- Students CRUD ----------
@app.route("/api/students", methods=["GET"])
@login_required
def get_students():
    return jsonify({"students": fetch_students_joined()})


@app.route("/api/students", methods=["POST"])
@login_required
def create_student():
    data = request.get_json(silent=True) or {}
    matric_no = str(data.get("matric_no", "")).strip().upper()
    full_name = str(data.get("full_name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    level = int(data.get("level", 100) or 100)
    gpa = max(0.0, min(5.0, float(data.get("gpa", 0.0) or 0.0)))
    status = str(data.get("status", "active")).strip().lower()
    department_id = data.get("department_id")

    if not matric_no or not full_name or not email or not department_id:
        return jsonify({"error": "Matric No, Full Name, Email, and Department are required."}), 400
    if status not in ("active", "probation", "graduated", "deferred"):
        status = "active"

    try:
        new_id, _ = execute(
            """
            INSERT INTO students (matric_no, full_name, email, level, gpa, status, department_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (matric_no, full_name, email, level, round(gpa, 2), status, int(department_id)),
        )
    except Exception as exc:
        return jsonify({"error": f"Could not create student (duplicate matric/email or invalid department): {exc}"}), 400

    return jsonify({"id": new_id, "dashboard": build_dashboard_payload()}), 201


@app.route("/api/students/<int:student_id>", methods=["PUT", "PATCH"])
@login_required
def update_student(student_id: int):
    existing = query_one("SELECT * FROM students WHERE id = %s", (student_id,))
    if not existing:
        return jsonify({"error": "Student not found."}), 404

    data = request.get_json(silent=True) or {}
    matric_no = str(data.get("matric_no", existing["matric_no"])).strip().upper()
    full_name = str(data.get("full_name", existing["full_name"])).strip()
    email = str(data.get("email", existing["email"])).strip().lower()
    level = int(data.get("level", existing["level"]))
    gpa = max(0.0, min(5.0, float(data.get("gpa", existing["gpa"]))))
    status = str(data.get("status", existing["status"])).strip().lower()
    department_id = int(data.get("department_id", existing["department_id"]))

    if status not in ("active", "probation", "graduated", "deferred"):
        status = existing["status"]

    try:
        execute(
            """
            UPDATE students
            SET matric_no = %s, full_name = %s, email = %s, level = %s,
                gpa = %s, status = %s, department_id = %s
            WHERE id = %s
            """,
            (matric_no, full_name, email, level, round(gpa, 2), status, department_id, student_id),
        )
    except Exception as exc:
        return jsonify({"error": f"Could not update student: {exc}"}), 400

    return jsonify({"updated": True, "dashboard": build_dashboard_payload()})


@app.route("/api/students/<int:student_id>", methods=["DELETE"])
@login_required
def delete_student(student_id: int):
    _, affected = execute("DELETE FROM students WHERE id = %s", (student_id,))
    if not affected:
        return jsonify({"error": "Student not found."}), 404
    return jsonify({"deleted": True, "dashboard": build_dashboard_payload()})


# ---------- Courses CRUD ----------
@app.route("/api/courses", methods=["GET"])
@login_required
def get_courses():
    return jsonify({"courses": fetch_courses_joined()})


@app.route("/api/courses", methods=["POST"])
@login_required
def create_course():
    data = request.get_json(silent=True) or {}
    course_code = str(data.get("course_code", "")).strip().upper()
    title = str(data.get("title", "")).strip()
    credits = max(1, min(6, int(data.get("credits", 3) or 3)))
    instructor = str(data.get("instructor", "TBA")).strip() or "TBA"
    department_id = data.get("department_id")

    if not course_code or not title or not department_id:
        return jsonify({"error": "Course Code, Title, and Department are required."}), 400

    try:
        new_id, _ = execute(
            """
            INSERT INTO courses (course_code, title, credits, instructor, department_id)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (course_code, title, credits, instructor, int(department_id)),
        )
    except Exception as exc:
        return jsonify({"error": f"Could not create course: {exc}"}), 400

    return jsonify({"id": new_id, "dashboard": build_dashboard_payload()}), 201


@app.route("/api/courses/<int:course_id>", methods=["PUT", "PATCH"])
@login_required
def update_course(course_id: int):
    existing = query_one("SELECT * FROM courses WHERE id = %s", (course_id,))
    if not existing:
        return jsonify({"error": "Course not found."}), 404

    data = request.get_json(silent=True) or {}
    course_code = str(data.get("course_code", existing["course_code"])).strip().upper()
    title = str(data.get("title", existing["title"])).strip()
    credits = max(1, min(6, int(data.get("credits", existing["credits"]))))
    instructor = str(data.get("instructor", existing["instructor"])).strip() or "TBA"
    department_id = int(data.get("department_id", existing["department_id"]))

    try:
        execute(
            """
            UPDATE courses
            SET course_code = %s, title = %s, credits = %s, instructor = %s, department_id = %s
            WHERE id = %s
            """,
            (course_code, title, credits, instructor, department_id, course_id),
        )
    except Exception as exc:
        return jsonify({"error": f"Could not update course: {exc}"}), 400

    return jsonify({"updated": True, "dashboard": build_dashboard_payload()})


@app.route("/api/courses/<int:course_id>", methods=["DELETE"])
@login_required
def delete_course(course_id: int):
    _, affected = execute("DELETE FROM courses WHERE id = %s", (course_id,))
    if not affected:
        return jsonify({"error": "Course not found."}), 404
    return jsonify({"deleted": True, "dashboard": build_dashboard_payload()})


# ---------- Enrollments CRUD (Relational JOIN records) ----------
@app.route("/api/enrollments", methods=["GET"])
@login_required
def get_enrollments():
    return jsonify({"enrollments": fetch_enrollments_joined()})


@app.route("/api/enrollments", methods=["POST"])
@login_required
def create_enrollment():
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id")
    course_id = data.get("course_id")
    semester = str(data.get("semester", "2026 First Semester")).strip() or "2026 First Semester"
    score = max(0, min(100, int(data.get("score", 0) or 0)))
    grade = compute_grade(score)

    if not student_id or not course_id:
        return jsonify({"error": "Student and Course are required."}), 400

    try:
        new_id, _ = execute(
            """
            INSERT INTO enrollments (student_id, course_id, semester, score, grade)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (int(student_id), int(course_id), semester, score, grade),
        )
    except Exception as exc:
        return jsonify({"error": f"Could not enroll student (already enrolled for this semester?): {exc}"}), 400

    return jsonify({"id": new_id, "dashboard": build_dashboard_payload()}), 201


@app.route("/api/enrollments/<int:enrollment_id>", methods=["PUT", "PATCH"])
@login_required
def update_enrollment(enrollment_id: int):
    existing = query_one("SELECT * FROM enrollments WHERE id = %s", (enrollment_id,))
    if not existing:
        return jsonify({"error": "Enrollment not found."}), 404

    data = request.get_json(silent=True) or {}
    score = max(0, min(100, int(data.get("score", existing["score"]))))
    semester = str(data.get("semester", existing["semester"])).strip() or existing["semester"]
    grade = compute_grade(score)

    execute(
        "UPDATE enrollments SET semester = %s, score = %s, grade = %s WHERE id = %s",
        (semester, score, grade, enrollment_id),
    )
    return jsonify({"updated": True, "dashboard": build_dashboard_payload()})


@app.route("/api/enrollments/<int:enrollment_id>", methods=["DELETE"])
@login_required
def delete_enrollment(enrollment_id: int):
    _, affected = execute("DELETE FROM enrollments WHERE id = %s", (enrollment_id,))
    if not affected:
        return jsonify({"error": "Enrollment not found."}), 404
    return jsonify({"deleted": True, "dashboard": build_dashboard_payload()})


# ---------- Departments ----------
@app.route("/api/departments", methods=["GET"])
@login_required
def get_departments():
    return jsonify({"departments": fetch_departments_summary()})


@app.route("/api/departments", methods=["POST"])
@login_required
def create_department():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    name = str(data.get("name", "")).strip()
    hod = str(data.get("hod", "TBD")).strip() or "TBD"

    if not code or not name:
        return jsonify({"error": "Department code and name are required."}), 400

    try:
        new_id, _ = execute(
            "INSERT INTO departments (code, name, hod) VALUES (%s, %s, %s)",
            (code, name, hod),
        )
    except Exception as exc:
        return jsonify({"error": f"Could not create department: {exc}"}), 400

    return jsonify({"id": new_id, "dashboard": build_dashboard_payload()}), 201


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    info = get_engine_info()
    print(f"EduPulse School Management System running at http://localhost:{port}")
    print(f"Active DB Engine: {info['engine'].upper()} ({info['database']})")
    app.run(host="0.0.0.0", port=port, debug=False)
