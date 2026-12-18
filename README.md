# EduPulse — School Management System (Python Flask + MySQL)

A full-stack dark-mode School Management Dashboard powered by **Python Flask**, **MySQL** (with relational JOINs & parameterized SQL queries), and a modern HTML/CSS/JavaScript frontend.

## Architecture
- **Frontend**: `templates/index.html`, `static/styles.css`, `static/app.js` — dark-mode dashboard with staff sign-in/registration, live KPIs, search, filters, and CRUD modals.
- **Backend**: `app.py` — Flask route decorators, session authentication (`werkzeug.security`), REST CRUD endpoints (`GET`, `POST`, `PUT`/`PATCH`, `DELETE`), and JSON serialization.
- **Database**: `schema.sql` & `db.py` — Relational MySQL schema (`users`, `departments`, `courses`, `students`, `enrollments`) with foreign keys, `INNER JOIN` / `LEFT JOIN` queries, and strictly parameterized SQL placeholders (`%s`).

## Quick Start

1. Install Python dependencies (already installed if you built with Antigravity):
   ```powershell
   pip install -r requirements.txt
   ```
2. Configure MySQL:
   - Copy `.env.example` to `.env` and enter your MySQL host, user, and password.
   - Start your MySQL server (e.g., MySQL Service or XAMPP).
   - *(Optional)* Import `schema.sql` directly or let `python app.py` / `python init_db.py` create the tables automatically.
   - If MySQL is not running yet, the app automatically falls back to a local relational SQLite database (`data/school_fallback.db`) so you can preview immediately, and switches seamlessly to MySQL as soon as MySQL is running!
3. Run Flask:
   ```powershell
   python app.py
   ```
4. Open **http://localhost:5000** in your browser.
   - **Default Demo Admin**: `admin@edupulse.edu` / `admin123`
