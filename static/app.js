/**
 * EduPulse School Management Dashboard — Frontend Controller
 * Talks to Flask JSON REST API endpoints (/api/auth/*, /api/dashboard, /api/students, /api/courses, /api/enrollments, /api/departments)
 */

(function () {
  const $ = (id) => document.getElementById(id);

  const state = {
    user: null,
    view: "overview",
    students: [],
    courses: [],
    enrollments: [],
    departments: [],
    stats: null,
    db: null,
    search: "",
    deptFilter: "all",
    levelFilter: "all",
  };

  const VIEW_META = {
    overview: ["Academic Overview", "Relational records powered by Flask & SQL JOINs"],
    students: ["Student Directory", "Manage students joined with departments & course loads"],
    courses: ["Course Catalog", "Create, update, and track department courses"],
    enrollments: ["Enrollments & Grades", "4-table relational JOIN across students, courses & departments"],
    departments: ["Academic Departments", "Department codes, HODs, and enrollment summaries"],
  };

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  let toastTimer = null;
  function showToast(message) {
    const el = $("toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function applyDbBadge(db) {
    if (!db) return;
    state.db = db;
    const isMysql = db.engine === "mysql";
    $("auth-db-chip").textContent = isMysql
      ? `MySQL Active · ${db.database}`
      : `SQLite Dev Fallback · Start MySQL to switch`;

    const pill = $("db-status-pill");
    pill.classList.toggle("fallback", !isMysql);
    $("db-engine-label").textContent = isMysql ? "MySQL Connected" : "SQLite Fallback";
    $("db-name-label").textContent = db.database;
  }

  function applyDashboardData(payload) {
    state.students = payload.students || [];
    state.courses = payload.courses || [];
    state.enrollments = payload.enrollments || [];
    state.departments = payload.departments || [];
    state.stats = payload.stats || null;
    if (payload.db) applyDbBadge(payload.db);
    renderAll();
  }

  async function loadDashboard() {
    try {
      const data = await api("/api/dashboard");
      applyDashboardData(data);
    } catch (err) {
      showToast(err.message);
    }
  }

  // ---------- Auth Flow ----------
  async function checkSession() {
    try {
      const res = await api("/api/auth/me");
      applyDbBadge(res.db);
      if (res.authenticated && res.user) {
        enterDashboard(res.user);
      } else {
        showAuthScreen();
      }
    } catch (err) {
      showToast("Make sure Flask is running: python app.py");
    }
  }

  function showAuthScreen() {
    state.user = null;
    $("app-shell").classList.add("hidden");
    $("auth-screen").classList.remove("hidden");
  }

  function enterDashboard(user) {
    state.user = user;
    $("staff-name").textContent = user.full_name;
    $("staff-role").textContent = user.role;
    $("auth-screen").classList.add("hidden");
    $("app-shell").classList.remove("hidden");
    loadDashboard();
  }

  // ---------- Rendering ----------
  function matchesSearch(values) {
    if (!state.search) return true;
    const q = state.search.toLowerCase();
    return values.some((v) => String(v ?? "").toLowerCase().includes(q));
  }

  function renderKPIs() {
    const s = state.stats;
    if (!s) return;
    $("nav-students-count").textContent = s.total_students;
    $("nav-courses-count").textContent = s.total_courses;
    $("nav-enrollments-count").textContent = s.total_enrollments;
    $("nav-depts-count").textContent = s.total_departments;

    $("kpi-students").textContent = s.total_students;
    $("kpi-active-students").textContent = `${s.active_students} active standing`;
    $("kpi-gpa").textContent = Number(s.avg_gpa).toFixed(2);
    $("kpi-courses").textContent = s.total_courses;
    $("kpi-depts-sub").textContent = `Across ${s.total_departments} departments`;
    $("kpi-enrollments").textContent = s.total_enrollments;
    $("kpi-avg-score").textContent = `Avg score: ${s.avg_score}%`;
  }

  function renderOverview() {
    const maxStudents = Math.max(1, ...state.departments.map((d) => d.student_count));
    $("overview-dept-bars").innerHTML = state.departments.length
      ? state.departments
          .map((d) => {
            const pct = Math.round((d.student_count / maxStudents) * 100);
            return `
              <div>
                <div class="dept-bar-head">
                  <strong>${esc(d.code)} &middot; ${esc(d.name)}</strong>
                  <span>${d.student_count} students &middot; ${d.course_count} courses</span>
                </div>
                <div class="bar-track">
                  <div class="bar-fill" style="width: ${Math.max(8, pct)}%"></div>
                </div>
              </div>
            `;
          })
          .join("")
      : `<div class="empty-state">No departments yet.</div>`;

    const recent = state.enrollments.slice(0, 5);
    $("overview-enrollments").innerHTML = recent.length
      ? recent
          .map(
            (e) => `
            <div class="recent-row">
              <div>
                <strong>${esc(e.student_name)} &rarr; ${esc(e.course_code)}</strong>
                <span>${esc(e.course_title)} &middot; ${esc(e.semester)}</span>
              </div>
              <div class="row-actions">
                <span class="mono">${e.score}%</span>
                <span class="badge grade-${esc(e.grade)}">Grade ${esc(e.grade)}</span>
              </div>
            </div>
          `
          )
          .join("")
      : `<div class="empty-state">No enrollments recorded yet.</div>`;
  }

  function populateDepartmentSelects() {
    const filterEl = $("student-dept-filter");
    const prev = state.deptFilter;
    filterEl.innerHTML =
      `<option value="all">All Departments</option>` +
      state.departments
        .map((d) => `<option value="${d.id}">${esc(d.code)} — ${esc(d.name)}</option>`)
        .join("");
    filterEl.value = prev;

    const opts = state.departments
      .map((d) => `<option value="${d.id}">${esc(d.code)} — ${esc(d.name)}</option>`)
      .join("");
    $("student-dept").innerHTML = opts;
    $("course-dept").innerHTML = opts;
  }

  function renderStudents() {
    const list = state.students.filter((s) => {
      if (state.deptFilter !== "all" && String(s.department_id) !== state.deptFilter) return false;
      if (state.levelFilter !== "all" && String(s.level) !== state.levelFilter) return false;
      return matchesSearch([s.matric_no, s.full_name, s.email, s.dept_code, s.dept_name]);
    });

    const tbody = $("students-tbody");
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No students match the current filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = list
      .map(
        (s) => `
        <tr>
          <td class="cell-main">
            <strong>${esc(s.full_name)}</strong>
            <span class="cell-sub">${esc(s.matric_no)} &middot; ${esc(s.email)}</span>
          </td>
          <td><span class="badge dept">${esc(s.dept_code)}</span> ${esc(s.dept_name)}</td>
          <td class="mono">${s.level}L</td>
          <td class="mono"><strong>${Number(s.gpa).toFixed(2)}</strong></td>
          <td class="mono">${s.enrolled_courses}</td>
          <td><span class="badge ${esc(s.status)}">${esc(s.status)}</span></td>
          <td class="align-right">
            <div class="row-actions">
              <button type="button" class="mini-btn" data-action="edit-student" data-id="${s.id}">Edit</button>
              <button type="button" class="mini-btn danger" data-action="delete-student" data-id="${s.id}">Delete</button>
            </div>
          </td>
        </tr>
      `
      )
      .join("");
  }

  function renderCourses() {
    const list = state.courses.filter((c) =>
      matchesSearch([c.course_code, c.title, c.instructor, c.dept_code, c.dept_name])
    );

    const tbody = $("courses-tbody");
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No courses found.</td></tr>`;
      return;
    }

    tbody.innerHTML = list
      .map(
        (c) => `
        <tr>
          <td class="mono"><strong>${esc(c.course_code)}</strong></td>
          <td>${esc(c.title)}</td>
          <td><span class="badge dept">${esc(c.dept_code)}</span> ${esc(c.dept_name)}</td>
          <td class="mono">${c.credits} cr</td>
          <td>${esc(c.instructor)}</td>
          <td class="mono">${c.student_count}</td>
          <td class="align-right">
            <div class="row-actions">
              <button type="button" class="mini-btn" data-action="edit-course" data-id="${c.id}">Edit</button>
              <button type="button" class="mini-btn danger" data-action="delete-course" data-id="${c.id}">Delete</button>
            </div>
          </td>
        </tr>
      `
      )
      .join("");
  }

  function renderEnrollments() {
    const list = state.enrollments.filter((e) =>
      matchesSearch([e.student_name, e.matric_no, e.course_code, e.course_title, e.semester])
    );

    const tbody = $("enrollments-tbody");
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No enrollments found.</td></tr>`;
      return;
    }

    tbody.innerHTML = list
      .map(
        (e) => `
        <tr>
          <td class="cell-main">
            <strong>${esc(e.student_name)}</strong>
            <span class="cell-sub">${esc(e.matric_no)}</span>
          </td>
          <td class="cell-main">
            <strong>${esc(e.course_code)} &mdash; ${esc(e.course_title)}</strong>
            <span class="cell-sub">${esc(e.dept_code)} &middot; ${e.credits} credits</span>
          </td>
          <td>${esc(e.semester)}</td>
          <td class="mono"><strong>${e.score}%</strong></td>
          <td><span class="badge grade-${esc(e.grade)}">${esc(e.grade)}</span></td>
          <td class="align-right">
            <div class="row-actions">
              <button type="button" class="mini-btn" data-action="edit-enrollment" data-id="${e.id}">Edit Score</button>
              <button type="button" class="mini-btn danger" data-action="delete-enrollment" data-id="${e.id}">Remove</button>
            </div>
          </td>
        </tr>
      `
      )
      .join("");
  }

  function renderDepartments() {
    $("departments-grid").innerHTML = state.departments.length
      ? state.departments
          .map(
            (d) => `
            <article class="dept-card">
              <div class="dept-card-top">
                <span class="badge dept">${esc(d.code)}</span>
              </div>
              <h4>${esc(d.name)}</h4>
              <p>HOD: ${esc(d.hod)}</p>
              <div class="dept-metrics">
                <span>${d.student_count} Students</span>
                <span>&middot;</span>
                <span>${d.course_count} Courses</span>
              </div>
            </article>
          `
          )
          .join("")
      : `<div class="empty-state">No departments found.</div>`;
  }

  function renderAll() {
    renderKPIs();
    populateDepartmentSelects();
    renderOverview();
    renderStudents();
    renderCourses();
    renderEnrollments();
    renderDepartments();
  }

  // ---------- Navigation & Modals ----------
  function switchView(view) {
    state.view = view;
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    document.querySelectorAll(".view-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `view-${view}`));
    const [title, sub] = VIEW_META[view] || VIEW_META.overview;
    $("view-title").textContent = title;
    $("view-subtitle").textContent = sub;
    $("sidebar").classList.remove("open");
    $("sidebar-overlay").classList.add("hidden");
  }

  function openModal(id) { $(id).classList.remove("hidden"); }
  function closeModal(id) { $(id).classList.add("hidden"); }

  function openStudentModal(student = null) {
    $("student-id").value = student ? student.id : "";
    $("student-matric").value = student ? student.matric_no : "";
    $("student-name").value = student ? student.full_name : "";
    $("student-email").value = student ? student.email : "";
    if (student) $("student-dept").value = student.department_id;
    $("student-level").value = student ? student.level : "100";
    $("student-gpa").value = student ? Number(student.gpa).toFixed(2) : "3.50";
    $("student-status").value = student ? student.status : "active";
    $("student-modal-title").textContent = student ? "Edit Student Record" : "Add New Student";
    openModal("student-modal");
  }

  function openCourseModal(course = null) {
    $("course-id").value = course ? course.id : "";
    $("course-code").value = course ? course.course_code : "";
    $("course-title").value = course ? course.title : "";
    $("course-credits").value = course ? course.credits : 3;
    $("course-instructor").value = course ? course.instructor : "";
    if (course) $("course-dept").value = course.department_id;
    $("course-modal-title").textContent = course ? "Edit Course" : "Add New Course";
    openModal("course-modal");
  }

  function openEnrollmentModal(enrollment = null) {
    $("enroll-student").innerHTML = state.students
      .map((s) => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.matric_no)})</option>`)
      .join("");
    $("enroll-course").innerHTML = state.courses
      .map((c) => `<option value="${c.id}">${esc(c.course_code)} — ${esc(c.title)}</option>`)
      .join("");

    $("enrollment-id").value = enrollment ? enrollment.id : "";
    $("enroll-student").disabled = Boolean(enrollment);
    $("enroll-course").disabled = Boolean(enrollment);
    if (enrollment) {
      $("enroll-student").value = enrollment.student_id;
      $("enroll-course").value = enrollment.course_id;
      $("enroll-semester").value = enrollment.semester;
      $("enroll-score").value = enrollment.score;
      $("enrollment-modal-title").textContent = "Update Grade Score";
    } else {
      $("enroll-semester").value = "2026 First Semester";
      $("enroll-score").value = 75;
      $("enrollment-modal-title").textContent = "Enroll Student in Course";
    }
    openModal("enrollment-modal");
  }

  // ---------- Event Wiring ----------
  function bindEvents() {
    // Auth tabs
    document.querySelectorAll(".auth-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        const mode = tab.dataset.authMode;
        document.querySelectorAll(".auth-tab").forEach((t) => t.classList.toggle("active", t === tab));
        $("login-form").classList.toggle("hidden", mode !== "login");
        $("register-form").classList.toggle("hidden", mode !== "register");
      });
    });

    $("fill-demo-btn").addEventListener("click", () => {
      $("login-email").value = "admin@edupulse.edu";
      $("login-password").value = "admin123";
    });

    $("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("login-error").classList.add("hidden");
      try {
        const res = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: $("login-email").value.trim(),
            password: $("login-password").value,
          }),
        });
        enterDashboard(res.user);
        showToast(`Welcome back, ${res.user.full_name}`);
      } catch (err) {
        $("login-error").textContent = err.message;
        $("login-error").classList.remove("hidden");
      }
    });

    $("register-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("register-error").classList.add("hidden");
      try {
        const res = await api("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: $("reg-name").value.trim(),
            email: $("reg-email").value.trim(),
            password: $("reg-password").value,
            role: $("reg-role").value,
          }),
        });
        enterDashboard(res.user);
        showToast("Account created & signed in!");
      } catch (err) {
        $("register-error").textContent = err.message;
        $("register-error").classList.remove("hidden");
      }
    });

    $("logout-btn").addEventListener("click", async () => {
      await api("/api/auth/logout", { method: "POST" }).catch(() => {});
      showAuthScreen();
      showToast("Signed out");
    });

    // Navigation
    document.querySelectorAll(".nav-item").forEach((b) =>
      b.addEventListener("click", () => switchView(b.dataset.view))
    );
    document.querySelectorAll("[data-jump]").forEach((b) =>
      b.addEventListener("click", () => switchView(b.dataset.jump))
    );
    $("menu-btn").addEventListener("click", () => {
      $("sidebar").classList.toggle("open");
      $("sidebar-overlay").classList.toggle("hidden");
    });
    $("sidebar-overlay").addEventListener("click", () => {
      $("sidebar").classList.remove("open");
      $("sidebar-overlay").classList.add("hidden");
    });

    // Search & Filters
    $("global-search").addEventListener("input", (e) => {
      state.search = e.target.value.trim();
      renderStudents();
      renderCourses();
      renderEnrollments();
    });
    $("student-dept-filter").addEventListener("change", (e) => {
      state.deptFilter = e.target.value;
      renderStudents();
    });
    $("student-level-filter").addEventListener("change", (e) => {
      state.levelFilter = e.target.value;
      renderStudents();
    });

    // Modal Openers
    $("quick-student-btn").addEventListener("click", () => openStudentModal());
    $("add-student-btn").addEventListener("click", () => openStudentModal());
    $("add-course-btn").addEventListener("click", () => openCourseModal());
    $("quick-enroll-btn").addEventListener("click", () => openEnrollmentModal());
    $("add-enrollment-btn").addEventListener("click", () => openEnrollmentModal());
    $("add-dept-btn").addEventListener("click", () => {
      $("dept-form").reset();
      openModal("dept-modal");
    });

    document.querySelectorAll("[data-close]").forEach((b) =>
      b.addEventListener("click", () => closeModal(b.dataset.close))
    );
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        ["student-modal", "course-modal", "enrollment-modal", "dept-modal"].forEach(closeModal);
      }
    });

    // Forms (CRUD)
    $("student-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = $("student-id").value;
      const payload = {
        matric_no: $("student-matric").value.trim(),
        full_name: $("student-name").value.trim(),
        email: $("student-email").value.trim(),
        department_id: Number($("student-dept").value),
        level: Number($("student-level").value),
        gpa: Number($("student-gpa").value),
        status: $("student-status").value,
      };
      try {
        const res = await api(id ? `/api/students/${id}` : "/api/students", {
          method: id ? "PUT" : "POST",
          body: JSON.stringify(payload),
        });
        applyDashboardData(res.dashboard);
        closeModal("student-modal");
        showToast(id ? "Student updated" : "Student added");
      } catch (err) {
        showToast(err.message);
      }
    });

    $("course-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = $("course-id").value;
      const payload = {
        course_code: $("course-code").value.trim(),
        title: $("course-title").value.trim(),
        credits: Number($("course-credits").value),
        instructor: $("course-instructor").value.trim(),
        department_id: Number($("course-dept").value),
      };
      try {
        const res = await api(id ? `/api/courses/${id}` : "/api/courses", {
          method: id ? "PUT" : "POST",
          body: JSON.stringify(payload),
        });
        applyDashboardData(res.dashboard);
        closeModal("course-modal");
        showToast(id ? "Course updated" : "Course added");
      } catch (err) {
        showToast(err.message);
      }
    });

    $("enrollment-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = $("enrollment-id").value;
      const payload = {
        student_id: Number($("enroll-student").value),
        course_id: Number($("enroll-course").value),
        semester: $("enroll-semester").value.trim(),
        score: Number($("enroll-score").value),
      };
      try {
        const res = await api(id ? `/api/enrollments/${id}` : "/api/enrollments", {
          method: id ? "PUT" : "POST",
          body: JSON.stringify(payload),
        });
        applyDashboardData(res.dashboard);
        closeModal("enrollment-modal");
        showToast(id ? "Grade updated" : "Student enrolled");
      } catch (err) {
        showToast(err.message);
      }
    });

    $("dept-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await api("/api/departments", {
          method: "POST",
          body: JSON.stringify({
            code: $("dept-code").value.trim(),
            name: $("dept-name").value.trim(),
            hod: $("dept-hod").value.trim(),
          }),
        });
        applyDashboardData(res.dashboard);
        closeModal("dept-modal");
        showToast("Department created");
      } catch (err) {
        showToast(err.message);
      }
    });

    // Delegated table row actions
    document.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-action]");
      if (!btn) return;
      const { action } = btn.dataset;
      const id = Number(btn.dataset.id);

      try {
        if (action === "edit-student") {
          const item = state.students.find((s) => s.id === id);
          if (item) openStudentModal(item);
        } else if (action === "delete-student") {
          const res = await api(`/api/students/${id}`, { method: "DELETE" });
          applyDashboardData(res.dashboard);
          showToast("Student deleted");
        } else if (action === "edit-course") {
          const item = state.courses.find((c) => c.id === id);
          if (item) openCourseModal(item);
        } else if (action === "delete-course") {
          const res = await api(`/api/courses/${id}`, { method: "DELETE" });
          applyDashboardData(res.dashboard);
          showToast("Course deleted");
        } else if (action === "edit-enrollment") {
          const item = state.enrollments.find((x) => x.id === id);
          if (item) openEnrollmentModal(item);
        } else if (action === "delete-enrollment") {
          const res = await api(`/api/enrollments/${id}`, { method: "DELETE" });
          applyDashboardData(res.dashboard);
          showToast("Enrollment removed");
        }
      } catch (err) {
        showToast(err.message);
      }
    });
  }

  bindEvents();
  checkSession();
})();
