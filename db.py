"""
Database Adapter for EduPulse School Management System.
- Primary database: MySQL (via PyMySQL) using parameterized %s SQL queries.
- Optional dev fallback: SQLite (if MySQL isn't running yet & ALLOW_SQLITE_FALLBACK=true),
  preserving identical relational tables, foreign keys, JOINs, and parameterized queries.
"""

import os
import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash

try:
    import pymysql
    from pymysql.cursors import DictCursor
except ImportError:
    pymysql = None
    DictCursor = None

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SQLITE_PATH = DATA_DIR / "school_fallback.db"


def load_env(env_file: Path) -> None:
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


load_env(BASE_DIR / ".env")

MYSQL_CONFIG = {
    "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.environ.get("MYSQL_PORT", "3306")),
    "user": os.environ.get("MYSQL_USER", "root"),
    "password": os.environ.get("MYSQL_PASSWORD", ""),
    "database": os.environ.get("MYSQL_DATABASE", "school_portal_db"),
}
ALLOW_SQLITE_FALLBACK = os.environ.get("ALLOW_SQLITE_FALLBACK", "true").lower() == "true"

ACTIVE_ENGINE = "mysql"


def _connect_mysql(with_db: bool = True):
    if pymysql is None:
        raise RuntimeError("PyMySQL is not installed. Run: pip install -r requirements.txt")
    cfg = {
        "host": MYSQL_CONFIG["host"],
        "port": MYSQL_CONFIG["port"],
        "user": MYSQL_CONFIG["user"],
        "password": MYSQL_CONFIG["password"],
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "connect_timeout": 3,
        "autocommit": False,
    }
    if with_db:
        cfg["database"] = MYSQL_CONFIG["database"]
    return pymysql.connect(**cfg)


def _connect_sqlite():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_connection():
    """Return (conn, engine_name) where engine_name is 'mysql' or 'sqlite'."""
    global ACTIVE_ENGINE
    if ACTIVE_ENGINE == "mysql":
        try:
            conn = _connect_mysql(with_db=True)
            return conn, "mysql"
        except Exception:
            if not ALLOW_SQLITE_FALLBACK:
                raise
            ACTIVE_ENGINE = "sqlite"
    return _connect_sqlite(), "sqlite"


def _adapt_sql(sql: str, engine: str) -> str:
    if engine == "sqlite":
        return sql.replace("%s", "?")
    return sql


def query_all(sql: str, params=()):
    conn, engine = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(_adapt_sql(sql, engine), params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_one(sql: str, params=()):
    conn, engine = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(_adapt_sql(sql, engine), params)
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def execute(sql: str, params=()):
    """Execute INSERT/UPDATE/DELETE safely with parameterized SQL. Returns (lastrowid, rowcount)."""
    conn, engine = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(_adapt_sql(sql, engine), params)
        conn.commit()
        return cur.lastrowid, cur.rowcount
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_engine_info():
    return {
        "engine": ACTIVE_ENGINE,
        "database": MYSQL_CONFIG["database"] if ACTIVE_ENGINE == "mysql" else SQLITE_PATH.name,
        "host": MYSQL_CONFIG["host"] if ACTIVE_ENGINE == "mysql" else "local-fallback",
    }


def init_database(seed_demo: bool = True):
    """Initialize relational tables in MySQL (or SQLite fallback) and seed starter records."""
    global ACTIVE_ENGINE

    # Try MySQL first
    mysql_ok = False
    if pymysql is not None:
        try:
            root_conn = _connect_mysql(with_db=False)
            with root_conn.cursor() as cur:
                db_name = MYSQL_CONFIG["database"].replace("`", "")
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            root_conn.commit()
            root_conn.close()

            conn = _connect_mysql(with_db=True)
            with conn.cursor() as cur:
                for stmt in _mysql_ddl():
                    cur.execute(stmt)
            conn.commit()
            conn.close()
            ACTIVE_ENGINE = "mysql"
            mysql_ok = True
        except Exception as exc:
            if not ALLOW_SQLITE_FALLBACK:
                raise
            print(f"[DB] MySQL unavailable ({exc}). Using local SQLite relational fallback.")
            ACTIVE_ENGINE = "sqlite"
    else:
        if not ALLOW_SQLITE_FALLBACK:
            raise RuntimeError("PyMySQL not installed.")
        ACTIVE_ENGINE = "sqlite"

    if not mysql_ok:
        conn = _connect_sqlite()
        try:
            for stmt in _sqlite_ddl():
                conn.execute(stmt)
            conn.commit()
        finally:
            conn.close()

    if seed_demo:
        _seed_if_empty()

    return get_engine_info()


def _mysql_ddl():
    return [
        """
        CREATE TABLE IF NOT EXISTS users (
          id INT AUTO_INCREMENT PRIMARY KEY,
          full_name VARCHAR(120) NOT NULL,
          email VARCHAR(150) NOT NULL UNIQUE,
          password_hash VARCHAR(255) NOT NULL,
          role VARCHAR(30) NOT NULL DEFAULT 'admin',
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS departments (
          id INT AUTO_INCREMENT PRIMARY KEY,
          code VARCHAR(16) NOT NULL UNIQUE,
          name VARCHAR(120) NOT NULL,
          hod VARCHAR(120) NOT NULL DEFAULT 'TBD'
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS courses (
          id INT AUTO_INCREMENT PRIMARY KEY,
          course_code VARCHAR(20) NOT NULL UNIQUE,
          title VARCHAR(150) NOT NULL,
          credits INT NOT NULL DEFAULT 3,
          instructor VARCHAR(120) NOT NULL DEFAULT 'TBA',
          department_id INT NOT NULL,
          CONSTRAINT fk_courses_dept
            FOREIGN KEY (department_id) REFERENCES departments(id)
            ON DELETE CASCADE ON UPDATE CASCADE
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS students (
          id INT AUTO_INCREMENT PRIMARY KEY,
          matric_no VARCHAR(36) NOT NULL UNIQUE,
          full_name VARCHAR(140) NOT NULL,
          email VARCHAR(150) NOT NULL UNIQUE,
          level INT NOT NULL DEFAULT 100,
          gpa DECIMAL(3, 2) NOT NULL DEFAULT 0.00,
          status VARCHAR(24) NOT NULL DEFAULT 'active',
          department_id INT NOT NULL,
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          CONSTRAINT fk_students_dept
            FOREIGN KEY (department_id) REFERENCES departments(id)
            ON DELETE RESTRICT ON UPDATE CASCADE
        ) ENGINE=InnoDB
        """,
        """
        CREATE TABLE IF NOT EXISTS enrollments (
          id INT AUTO_INCREMENT PRIMARY KEY,
          student_id INT NOT NULL,
          course_id INT NOT NULL,
          semester VARCHAR(40) NOT NULL DEFAULT '2026 First Semester',
          score INT NOT NULL DEFAULT 0,
          grade VARCHAR(4) NOT NULL DEFAULT 'F',
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          UNIQUE KEY uq_enroll (student_id, course_id, semester),
          CONSTRAINT fk_enroll_student
            FOREIGN KEY (student_id) REFERENCES students(id)
            ON DELETE CASCADE ON UPDATE CASCADE,
          CONSTRAINT fk_enroll_course
            FOREIGN KEY (course_id) REFERENCES courses(id)
            ON DELETE CASCADE ON UPDATE CASCADE
        ) ENGINE=InnoDB
        """,
    ]


def _sqlite_ddl():
    return [
        """
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          full_name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL,
          role TEXT NOT NULL DEFAULT 'admin',
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS departments (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          code TEXT NOT NULL UNIQUE,
          name TEXT NOT NULL,
          hod TEXT NOT NULL DEFAULT 'TBD'
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS courses (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          course_code TEXT NOT NULL UNIQUE,
          title TEXT NOT NULL,
          credits INTEGER NOT NULL DEFAULT 3,
          instructor TEXT NOT NULL DEFAULT 'TBA',
          department_id INTEGER NOT NULL,
          FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS students (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          matric_no TEXT NOT NULL UNIQUE,
          full_name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE,
          level INTEGER NOT NULL DEFAULT 100,
          gpa REAL NOT NULL DEFAULT 0.00,
          status TEXT NOT NULL DEFAULT 'active',
          department_id INTEGER NOT NULL,
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE RESTRICT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS enrollments (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          student_id INTEGER NOT NULL,
          course_id INTEGER NOT NULL,
          semester TEXT NOT NULL DEFAULT '2026 First Semester',
          score INTEGER NOT NULL DEFAULT 0,
          grade TEXT NOT NULL DEFAULT 'F',
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(student_id, course_id, semester),
          FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
          FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
        )
        """,
    ]


def _seed_if_empty():
    # Default Admin account (admin@edupulse.edu / admin123)
    existing_user = query_one("SELECT id FROM users WHERE email = %s", ("admin@edupulse.edu",))
    if not existing_user:
        execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
            ("Usama Hassan", "admin@edupulse.edu", generate_password_hash("admin123"), "admin"),
        )

    existing_depts = query_one("SELECT COUNT(*) AS cnt FROM departments")
    if existing_depts and existing_depts["cnt"] > 0:
        return

    depts = [
        ("CSC", "Computer Science", "Dr. Ibrahim Musa"),
        ("SEN", "Software Engineering", "Dr. Grace Adeyemi"),
        ("DTS", "Data Science", "Prof. Chidi Okeke"),
        ("MTH", "Mathematics", "Dr. Halima Yusuf"),
    ]
    dept_ids = {}
    for code, name, hod in depts:
        did, _ = execute(
            "INSERT INTO departments (code, name, hod) VALUES (%s, %s, %s)",
            (code, name, hod),
        )
        dept_ids[code] = did

    courses = [
        ("CSC 301", "Database Management Systems", 3, "Dr. Ibrahim Musa", dept_ids["CSC"]),
        ("CSC 305", "Algorithms & Data Structures", 3, "Mr. Sani Danjuma", dept_ids["CSC"]),
        ("SEN 304", "Full-Stack Web Engineering", 3, "Dr. Grace Adeyemi", dept_ids["SEN"]),
        ("DTS 202", "Applied Statistical Modeling", 2, "Prof. Chidi Okeke", dept_ids["DTS"]),
        ("MTH 201", "Discrete Mathematics", 3, "Dr. Halima Yusuf", dept_ids["MTH"]),
    ]
    course_ids = {}
    for code, title, credits, inst, did in courses:
        cid, _ = execute(
            "INSERT INTO courses (course_code, title, credits, instructor, department_id) "
            "VALUES (%s, %s, %s, %s, %s)",
            (code, title, credits, inst, did),
        )
        course_ids[code] = cid

    students = [
        ("TSU/FSC/CS/22/1001", "Usama Hassan", "usama.hassan@edupulse.edu", 400, 4.65, "active", dept_ids["CSC"]),
        ("TSU/FSC/SE/23/1042", "Amina Bello", "amina.bello@edupulse.edu", 300, 4.42, "active", dept_ids["SEN"]),
        ("TSU/FSC/CS/23/1088", "Daniel Okafor", "daniel.okafor@edupulse.edu", 300, 3.85, "active", dept_ids["CSC"]),
        ("TSU/FSC/DS/24/1104", "Fatima Suleiman", "fatima.suleiman@edupulse.edu", 200, 4.18, "active", dept_ids["DTS"]),
        ("TSU/FSC/MT/24/1129", "Samuel Audu", "samuel.audu@edupulse.edu", 200, 2.35, "probation", dept_ids["MTH"]),
    ]
    student_ids = {}
    for matric, name, email, level, gpa, status, did in students:
        sid, _ = execute(
            "INSERT INTO students (matric_no, full_name, email, level, gpa, status, department_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (matric, name, email, level, gpa, status, did),
        )
        student_ids[matric] = sid

    enrollments = [
        (student_ids["TSU/FSC/CS/22/1001"], course_ids["CSC 301"], "2026 First Semester", 86, "A"),
        (student_ids["TSU/FSC/CS/22/1001"], course_ids["SEN 304"], "2026 First Semester", 91, "A"),
        (student_ids["TSU/FSC/SE/23/1042"], course_ids["SEN 304"], "2026 First Semester", 78, "A"),
        (student_ids["TSU/FSC/CS/23/1088"], course_ids["CSC 305"], "2026 First Semester", 68, "B"),
        (student_ids["TSU/FSC/DS/24/1104"], course_ids["DTS 202"], "2026 First Semester", 74, "A"),
        (student_ids["TSU/FSC/MT/24/1129"], course_ids["MTH 201"], "2026 First Semester", 47, "D"),
    ]
    for sid, cid, sem, score, grade in enrollments:
        execute(
            "INSERT INTO enrollments (student_id, course_id, semester, score, grade) "
            "VALUES (%s, %s, %s, %s, %s)",
            (sid, cid, sem, score, grade),
        )
