import os
import re
import secrets
import sqlite3
from datetime import date, datetime

import pandas as pd
import streamlit as st

# --- PAGE CONFIGURATION ---
st.set_page_config(
    page_title="Department Admission CRM",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DB_PATH = "department_crm.db"

STATUS_OPTIONS = [
    "Pending",
    "Interested",
    "Follow-Up Required",
    "Admission Confirmed",
    "Not Interested",
    "No Response",
]

# --- THEME & RESPONSIVE MOBILE/DESKTOP CSS ---
st.markdown(
    """
    <style>
        :root {
            --primary: #1e3a8a;
            --primary-light: #eff6ff;
            --accent: #0f766e;
            --bg-soft: #f8fafc;
            --card-bg: #ffffff;
            --border: #e2e8f0;
            --text-main: #0f172a;
            --text-muted: #475569;
        }

        .stApp {
            background-color: var(--bg-soft);
            color: var(--text-main);
        }

        /* Header / Banner Cards */
        .app-header {
            background: linear-gradient(135deg, #1e3a8a 0%, #1d4ed8 60%, #0f766e 100%);
            color: #ffffff;
            padding: 1.15rem 1.4rem;
            border-radius: 14px;
            margin-bottom: 1rem;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
        }
        .app-header h1, .app-header h2, .app-header p {
            color: #ffffff !important;
            margin: 0;
        }
        .app-header p {
            opacity: 0.9;
            font-size: 0.92rem;
            margin-top: 0.25rem;
        }

        /* Metric Cards */
        div[data-testid="stMetric"] {
            background-color: var(--card-bg);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 0.8rem 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }

        /* Student Mobile / Quick Call Cards */
        .student-card {
            background: var(--card-bg);
            border: 1px solid var(--border);
            border-left: 5px solid var(--primary);
            border-radius: 12px;
            padding: 0.9rem 1rem;
            margin-bottom: 0.75rem;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.05);
        }
        .student-card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.5rem;
            flex-wrap: wrap;
            margin-bottom: 0.4rem;
        }
        .student-name {
            font-weight: 700;
            font-size: 1.05rem;
            color: var(--text-main);
        }
        .call-link {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            background-color: #ecfdf5;
            color: #065f46 !important;
            border: 1px solid #a7f3d0;
            padding: 0.32rem 0.7rem;
            border-radius: 999px;
            text-decoration: none !important;
            font-weight: 600;
            font-size: 0.92rem;
        }
        .call-link:hover {
            background-color: #d1fae5;
        }
        .student-meta {
            font-size: 0.88rem;
            color: var(--text-muted);
            margin-bottom: 0.35rem;
        }
        .student-remark {
            font-size: 0.9rem;
            color: var(--text-main);
            background: #f8fafc;
            border-radius: 8px;
            padding: 0.45rem 0.65rem;
            border: 1px dashed #cbd5e1;
        }
        .status-badge {
            display: inline-block;
            padding: 0.2rem 0.6rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 700;
            background: #e0e7ff;
            color: #1e3a8a;
        }

        /* Touch-friendly buttons */
        .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
            min-height: 2.75rem;
            border-radius: 10px;
            font-weight: 600;
        }

        /* Mobile / Vertical Phone Adjustments */
        @media (max-width: 768px) {
            .block-container {
                padding-top: 1rem !important;
                padding-left: 0.85rem !important;
                padding-right: 0.85rem !important;
                padding-bottom: 3rem !important;
            }
            .app-header {
                padding: 0.95rem 1rem;
                border-radius: 12px;
            }
            .app-header h1 {
                font-size: 1.35rem !important;
            }
            div[data-testid="stMetric"] {
                padding: 0.65rem 0.75rem;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# --- HELPER FUNCTIONS ---
def sanitize_phone(raw_phone: str) -> str:
    """Clean phone number while preserving digits and leading + if present."""
    cleaned = re.sub(r"[^\d+]", "", str(raw_phone or "").strip())
    if cleaned.count("+") > 1:
        cleaned = cleaned.replace("+", "")
    return cleaned


def tel_href(phone: str) -> str:
    """Build a safe tel: URI for mobile/desktop dialer integration."""
    digits_or_plus = re.sub(r"[^\d+]", "", str(phone or ""))
    return f"tel:{digits_or_plus}" if digits_or_plus else "#"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15.0)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                department TEXT,
                password TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('HOD', 'Faculty')),
                is_active INTEGER DEFAULT 1,
                created_at TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT,
                FOREIGN KEY(username) REFERENCES users(username) ON DELETE CASCADE
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_name TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                caste TEXT,
                previous_college TEXT,
                course_interest TEXT,
                assigned_to TEXT,
                status TEXT DEFAULT 'Pending',
                latest_remark TEXT DEFAULT '',
                last_called_date TEXT,
                updated_at TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS call_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                student_name TEXT,
                faculty_username TEXT,
                faculty_name TEXT,
                status TEXT,
                remark TEXT,
                call_date TEXT,
                timestamp TEXT,
                FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
            )
            """
        )

        cursor.execute("SELECT COUNT(*) FROM users WHERE LOWER(username) = 'admin'")
        if cursor.fetchone()[0] == 0:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                """
                INSERT INTO users (username, full_name, department, password, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "admin",
                    "Head of Department",
                    "Commerce & Computer Science",
                    "admin",
                    "HOD",
                    now_str,
                ),
            )

        conn.commit()
    finally:
        conn.close()


def create_login_session(username: str) -> str:
    token = secrets.token_urlsafe(24)
    conn = get_connection()
    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO sessions (token, username, created_at) VALUES (?, ?, ?)",
            (token, username, now_str),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def restore_session_from_token(token: str) -> tuple[str, str, str] | None:
    if not token:
        return None
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT u.username, u.full_name, u.role, u.is_active
            FROM sessions s
            JOIN users u ON s.username = u.username
            WHERE s.token = ?
            """,
            (token,),
        )
        row = cur.fetchone()
        if row and int(row[3]) == 1:
            return str(row[0]), str(row[1]), str(row[2])
        return None
    finally:
        conn.close()


def delete_login_session(token: str) -> None:
    if not token:
        return
    conn = get_connection()
    try:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()


init_db()

# --- SESSION STATE ---
defaults = {
    "authenticated": False,
    "username": "",
    "full_name": "",
    "role": "",
    "active_student_id": None,
    "last_save_message": "",
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if not st.session_state.authenticated:
    qp_token = st.query_params.get("session", "")
    if qp_token:
        restored = restore_session_from_token(str(qp_token))
        if restored:
            st.session_state.authenticated = True
            st.session_state.username = restored[0]
            st.session_state.full_name = restored[1]
            st.session_state.role = restored[2]
        else:
            st.query_params.clear()


# --- LOGIN SCREEN ---
if not st.session_state.authenticated:
    col_left, col_center, col_right = st.columns([1, 1.4, 1])
    with col_center:
        st.markdown(
            """
            <div class="app-header">
                <h1>🎓 Department Admission CRM</h1>
                <p>Centralized Student Outreach, Calling & Daily Activity Tracker</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.form("login_form", clear_on_submit=False):
            username_input = st.text_input("Username", placeholder="Enter your username").strip().lower()
            password_input = st.text_input("Password", type="password", placeholder="Enter your password")
            login_btn = st.form_submit_button("Sign In", use_container_width=True, type="primary")

            if login_btn:
                if not username_input or not password_input:
                    st.error("Please enter both username and password.")
                else:
                    conn = get_connection()
                    try:
                        cursor = conn.cursor()
                        cursor.execute(
                            "SELECT username, full_name, role, is_active, password FROM users WHERE LOWER(username) = ?",
                            (username_input,),
                        )
                        record = cursor.fetchone()
                    finally:
                        conn.close()

                    if record and str(record[4] or "") == password_input:
                        if record[3] == 0:
                            st.error("Your account has been deactivated. Please contact the HOD.")
                        else:
                            token = create_login_session(str(record[0]))
                            st.query_params["session"] = token
                            st.session_state.authenticated = True
                            st.session_state.username = str(record[0])
                            st.session_state.full_name = str(record[1])
                            st.session_state.role = str(record[2])
                            st.session_state.active_student_id = None
                            st.rerun()
                    else:
                        st.error("Invalid username or password.")

        with st.expander("Default Admin Login Credentials"):
            st.code("Username: admin\nPassword: admin")
    st.stop()


# --- SIDEBAR NAVIGATION ---
with st.sidebar:
    st.markdown(f"### 👤 {st.session_state.full_name}")
    st.caption(f"Role: **{st.session_state.role}** | ID: `{st.session_state.username}`")
    st.divider()

    if st.session_state.role == "HOD":
        menu = st.radio(
            "HOD Control Panel",
            [
                "📊 Meeting & Daily Activity Report",
                "📤 Upload Master Student Sheet",
                "🎯 Group & Assign Students",
                "👥 Manage Faculty Profiles",
                "🗂️ Master Student Database",
            ],
        )
    else:
        menu = st.radio(
            "Faculty Workspace",
            [
                "📞 My Assigned Students & Calls",
                "🕒 My Daily Call Log",
            ],
        )

    st.divider()
    if st.button("🚪 Logout", use_container_width=True):
        active_token = str(st.query_params.get("session", ""))
        delete_login_session(active_token)
        st.query_params.clear()
        st.session_state.authenticated = False
        st.session_state.username = ""
        st.session_state.full_name = ""
        st.session_state.role = ""
        st.session_state.active_student_id = None
        st.rerun()


# ==============================================================================
# HOD / ADMIN PORTAL
# ==============================================================================
if st.session_state.role == "HOD":
    conn = get_connection()
    try:
        # ----------------------------------------------------------------------
        # 1. MEETING & DAILY ACTIVITY REPORT
        # ----------------------------------------------------------------------
        if menu == "📊 Meeting & Daily Activity Report":
            st.markdown(
                """
                <div class="app-header">
                    <h2>📊 HOD Meeting & Faculty Performance Dashboard</h2>
                    <p>Live calling status, daily remarks, and faculty-wise conversion metrics</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            df_students = pd.read_sql("SELECT * FROM students", conn)
            df_logs = pd.read_sql("SELECT * FROM call_logs", conn)
            df_users = pd.read_sql("SELECT username, full_name FROM users WHERE role = 'Faculty'", conn)

            if df_students.empty:
                st.info("No student records found. Go to **Upload Master Student Sheet** to import data.")
            else:
                today_str = date.today().strftime("%Y-%m-%d")
                calls_today = int((df_logs["call_date"] == today_str).sum()) if not df_logs.empty else 0

                m1, m2, m3, m4, m5 = st.columns(5)
                m1.metric("Total Students", len(df_students))
                m2.metric("Calls Logged Today", calls_today)
                m3.metric("Interested", int((df_students["status"] == "Interested").sum()))
                m4.metric("Admission Confirmed", int((df_students["status"] == "Admission Confirmed").sum()))
                m5.metric("Pending Calls", int((df_students["status"] == "Pending").sum()))

                st.divider()
                st.subheader("📋 Faculty-Wise Working Status Summary")

                if not df_users.empty:
                    faculty_map = dict(zip(df_users["username"], df_users["full_name"]))
                    assigned_df = df_students[
                        df_students["assigned_to"].notna() & (df_students["assigned_to"].str.strip() != "")
                    ]

                    if not assigned_df.empty:
                        pivot = pd.crosstab(assigned_df["assigned_to"], assigned_df["status"])
                        for col in STATUS_OPTIONS:
                            if col not in pivot.columns:
                                pivot[col] = 0
                        pivot["Total Assigned"] = pivot[STATUS_OPTIONS].sum(axis=1)
                        pivot["Completed Calls"] = pivot["Total Assigned"] - pivot["Pending"]
                        pivot.index = pivot.index.map(lambda x: f"{faculty_map.get(x, x)} ({x})")

                        display_cols = [
                            "Total Assigned",
                            "Completed Calls",
                            "Pending",
                            "Interested",
                            "Follow-Up Required",
                            "Admission Confirmed",
                            "Not Interested",
                            "No Response",
                        ]
                        st.dataframe(pivot[display_cols], use_container_width=True)
                    else:
                        st.warning("Students have not been assigned to faculty members yet.")
                else:
                    st.warning("No faculty profiles created yet.")

                st.divider()
                st.subheader("📅 Daily Faculty Call Activity & Remarks")

                col_f1, col_f2 = st.columns(2)
                with col_f1:
                    selected_date = st.date_input("Select Activity Date", value=date.today())
                with col_f2:
                    fac_options = ["All Faculties"] + df_users["username"].tolist()
                    selected_fac = st.selectbox("Filter by Faculty", fac_options)

                if not df_logs.empty:
                    filtered_logs = df_logs[df_logs["call_date"] == selected_date.strftime("%Y-%m-%d")]
                    if selected_fac != "All Faculties":
                        filtered_logs = filtered_logs[filtered_logs["faculty_username"] == selected_fac]

                    if not filtered_logs.empty:
                        st.dataframe(
                            filtered_logs[["timestamp", "faculty_name", "student_name", "status", "remark"]],
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.info(f"No calls logged on {selected_date.strftime('%Y-%m-%d')} for the selected filter.")
                else:
                    st.info("No call activity recorded yet.")

        # ----------------------------------------------------------------------
        # 2. UPLOAD MASTER STUDENT SHEET
        # ----------------------------------------------------------------------
        elif menu == "📤 Upload Master Student Sheet":
            st.markdown(
                """
                <div class="app-header">
                    <h2>📤 Upload Master Student Data Sheet</h2>
                    <p>Import consolidated student CSV sheets with automatic phone cleaning and duplicate checks</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            sample_df = pd.DataFrame(
                {
                    "student_name": ["Aarav Sharma", "Sneha Patil", "Rohan Deshmukh"],
                    "phone_number": ["9876543210", "9123456780", "9988776655"],
                    "caste": ["Open", "OBC", "SC"],
                    "previous_college": ["Dayanand Junior College", "Rajarshi Shahu College", "Podar International"],
                    "course_interest": ["BCA", "BBA", "BCOM"],
                }
            )
            st.download_button(
                label="📥 Download Sample CSV Template",
                data=sample_df.to_csv(index=False).encode("utf-8"),
                file_name="student_master_template.csv",
                mime="text/csv",
            )

            st.divider()
            uploaded_file = st.file_uploader("Upload Student CSV File", type=["csv"])

            if uploaded_file is not None:
                try:
                    df_up = pd.read_csv(uploaded_file, dtype=str)
                    df_up.columns = [str(c).strip().lower().replace(" ", "_") for c in df_up.columns]

                    required_cols = {"student_name", "phone_number"}
                    if not required_cols.issubset(set(df_up.columns)):
                        st.error(
                            f"CSV must contain at least `student_name` and `phone_number`. Found: {list(df_up.columns)}"
                        )
                    else:
                        skip_duplicates = st.checkbox(
                            "Skip duplicate records with matching student name and phone number",
                            value=True,
                        )
                        st.write(f"**Preview ({len(df_up)} records detected):**")
                        st.dataframe(df_up.head(10), use_container_width=True, hide_index=True)

                        if st.button("✅ Import All Students into Database", type="primary"):
                            cursor = conn.cursor()
                            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            inserted = 0
                            skipped = 0

                            existing_pairs = set()
                            if skip_duplicates:
                                cursor.execute("SELECT LOWER(TRIM(student_name)), TRIM(phone_number) FROM students")
                                existing_pairs = {(r[0], sanitize_phone(r[1])) for r in cursor.fetchall()}

                            for _, row in df_up.iterrows():
                                s_name = str(row.get("student_name", "") or "").strip()
                                s_phone = sanitize_phone(row.get("phone_number", ""))
                                if not s_name or s_name.lower() == "nan" or len(re.sub(r"\D", "", s_phone)) < 7:
                                    skipped += 1
                                    continue

                                pair_key = (s_name.lower(), s_phone)
                                if skip_duplicates and pair_key in existing_pairs:
                                    skipped += 1
                                    continue

                                raw_caste = row.get("caste", "")
                                s_caste = (
                                    str(raw_caste).strip()
                                    if pd.notna(raw_caste)
                                    and str(raw_caste).strip()
                                    and str(raw_caste).strip().lower() != "nan"
                                    else "Not Specified"
                                )

                                raw_college = row.get("previous_college", "")
                                s_college = (
                                    str(raw_college).strip()
                                    if pd.notna(raw_college)
                                    and str(raw_college).strip()
                                    and str(raw_college).strip().lower() != "nan"
                                    else "Not Specified"
                                )

                                raw_course = row.get("course_interest", "")
                                course_clean = (
                                    str(raw_course).strip().upper()
                                    if pd.notna(raw_course)
                                    and str(raw_course).strip()
                                    and str(raw_course).strip().lower() != "nan"
                                    else "OTHER"
                                )
                                if course_clean in {"BBA", "BCA", "BCOM"}:
                                    s_course = course_clean
                                elif course_clean == "OTHER":
                                    s_course = "Other"
                                else:
                                    s_course = f"Other ({course_clean})"

                                cursor.execute(
                                    """
                                    INSERT INTO students (
                                        student_name, phone_number, caste, previous_college,
                                        course_interest, assigned_to, status, latest_remark, updated_at
                                    )
                                    VALUES (?, ?, ?, ?, ?, NULL, 'Pending', '', ?)
                                    """,
                                    (s_name, s_phone, s_caste, s_college, s_course, now_str),
                                )
                                existing_pairs.add(pair_key)
                                inserted += 1

                            conn.commit()
                            st.success(
                                f"Imported **{inserted}** student records (skipped **{skipped}** invalid/duplicate rows)."
                            )
                except Exception as exc:
                    conn.rollback()
                    st.error(f"Error processing file: {exc}")

        # ----------------------------------------------------------------------
        # 3. GROUP & ASSIGN STUDENTS TO FACULTIES
        # ----------------------------------------------------------------------
        elif menu == "🎯 Group & Assign Students":
            st.markdown(
                """
                <div class="app-header">
                    <h2>🎯 Group & Assign Students to Faculties</h2>
                    <p>Filter by college, course, or caste—or balance workloads evenly across active staff</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            df_fac = pd.read_sql(
                "SELECT username, full_name FROM users WHERE role = 'Faculty' AND is_active = 1", conn
            )
            df_unassigned = pd.read_sql(
                "SELECT * FROM students WHERE assigned_to IS NULL OR TRIM(assigned_to) = ''", conn
            )

            if df_fac.empty:
                st.warning("Please create active Faculty profiles first under **Manage Faculty Profiles**.")
            else:
                st.metric("Unassigned Students Waiting", len(df_unassigned))

                tab_group, tab_auto = st.tabs(
                    ["🔍 Filter by Group (College / Course / Caste)", "⚡ Auto-Distribute Evenly Across Staff"]
                )

                with tab_group:
                    if df_unassigned.empty:
                        st.success("All students have been assigned!")
                    else:
                        col1, col2, col3 = st.columns(3)
                        with col1:
                            colleges = ["All"] + sorted(
                                df_unassigned["previous_college"].fillna("Not Specified").unique().tolist()
                            )
                            f_college = st.selectbox("Filter by Previous College", colleges)
                        with col2:
                            courses = ["All"] + sorted(
                                df_unassigned["course_interest"].fillna("Other").unique().tolist()
                            )
                            f_course = st.selectbox("Filter by Course Interest", courses)
                        with col3:
                            castes = ["All"] + sorted(
                                df_unassigned["caste"].fillna("Not Specified").unique().tolist()
                            )
                            f_caste = st.selectbox("Filter by Caste / Category", castes)

                        filtered_group = df_unassigned.copy()
                        if f_college != "All":
                            filtered_group = filtered_group[filtered_group["previous_college"] == f_college]
                        if f_course != "All":
                            filtered_group = filtered_group[filtered_group["course_interest"] == f_course]
                        if f_caste != "All":
                            filtered_group = filtered_group[filtered_group["caste"] == f_caste]

                        st.write(f"**Matching Unassigned Students: {len(filtered_group)}**")
                        st.dataframe(
                            filtered_group[["id", "student_name", "phone_number", "caste", "previous_college", "course_interest"]],
                            use_container_width=True,
                            hide_index=True,
                        )

                        if not filtered_group.empty:
                            col_a1, col_a2 = st.columns(2)
                            with col_a1:
                                fac_choices = {
                                    f"{row['full_name']} ({row['username']})": row["username"]
                                    for _, row in df_fac.iterrows()
                                }
                                target_fac_label = st.selectbox("Assign This Group To Faculty", list(fac_choices.keys()))
                                target_fac_user = fac_choices[target_fac_label]
                            with col_a2:
                                limit_count = st.number_input(
                                    "How many students from this group to assign?",
                                    min_value=1,
                                    max_value=len(filtered_group),
                                    value=len(filtered_group),
                                )

                            if st.button("✅ Assign Filtered Group", type="primary"):
                                try:
                                    ids_to_assign = filtered_group["id"].head(int(limit_count)).tolist()
                                    cursor = conn.cursor()
                                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    cursor.executemany(
                                        "UPDATE students SET assigned_to = ?, updated_at = ? WHERE id = ?",
                                        [(target_fac_user, now_str, int(sid)) for sid in ids_to_assign],
                                    )
                                    conn.commit()
                                    st.success(f"Assigned {len(ids_to_assign)} students to {target_fac_label}!")
                                    st.rerun()
                                except Exception as exc:
                                    conn.rollback()
                                    st.error(f"Failed to assign group: {exc}")

                with tab_auto:
                    st.markdown("Automatically split unassigned students evenly among selected faculty members.")
                    if df_unassigned.empty:
                        st.success("No unassigned students remaining.")
                    else:
                        fac_label_map = {
                            row["username"]: f"{row['full_name']} ({row['username']})" for _, row in df_fac.iterrows()
                        }
                        selected_facs = st.multiselect(
                            "Select Faculties for Round-Robin Distribution",
                            options=df_fac["username"].tolist(),
                            default=df_fac["username"].tolist(),
                            format_func=lambda u: fac_label_map.get(u, u),
                        )
                        if st.button("⚡ Distribute Equally Now", type="primary"):
                            if not selected_facs:
                                st.error("Select at least one faculty member.")
                            else:
                                try:
                                    cursor = conn.cursor()
                                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    student_ids = df_unassigned["id"].tolist()
                                    updates = [
                                        (selected_facs[idx % len(selected_facs)], now_str, int(sid))
                                        for idx, sid in enumerate(student_ids)
                                    ]
                                    cursor.executemany(
                                        "UPDATE students SET assigned_to = ?, updated_at = ? WHERE id = ?",
                                        updates,
                                    )
                                    conn.commit()
                                    st.success(
                                        f"Evenly distributed {len(student_ids)} students across {len(selected_facs)} faculties!"
                                    )
                                    st.rerun()
                                except Exception as exc:
                                    conn.rollback()
                                    st.error(f"Distribution failed: {exc}")

        # ----------------------------------------------------------------------
        # 4. MANAGE FACULTY PROFILES
        # ----------------------------------------------------------------------
        elif menu == "👥 Manage Faculty Profiles":
            st.markdown(
                """
                <div class="app-header">
                    <h2>👥 Create & Manage Faculty Accounts</h2>
                    <p>Add calling staff, toggle account status, or reset passwords</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            col_form, col_list = st.columns([1, 1.5])
            with col_form:
                st.subheader("➕ Create New Faculty Profile")
                with st.form("create_faculty_form", clear_on_submit=True):
                    f_fullname = st.text_input("Faculty Full Name", placeholder="e.g., Prof. R. K. Kulkarni").strip()
                    f_username = st.text_input("Login Username", placeholder="e.g., prof_kulkarni").strip().lower()
                    f_dept = st.text_input("Department", value="BBA / BCA / BCOM").strip()
                    f_password = st.text_input("Password", type="password")
                    create_btn = st.form_submit_button("Create Faculty Account", type="primary", use_container_width=True)

                    if create_btn:
                        if f_fullname and f_username and f_password:
                            try:
                                cursor = conn.cursor()
                                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                cursor.execute(
                                    """
                                    INSERT INTO users (username, full_name, department, password, role, created_at)
                                    VALUES (?, ?, ?, ?, 'Faculty', ?)
                                    """,
                                    (f_username, f_fullname, f_dept, f_password, now_str),
                                )
                                conn.commit()
                                st.success(f"Faculty profile created for **{f_username}**.")
                                st.rerun()
                            except sqlite3.IntegrityError:
                                conn.rollback()
                                st.error("Username already exists. Choose a different username.")
                            except Exception as exc:
                                conn.rollback()
                                st.error(f"Could not create user: {exc}")
                        else:
                            st.error("All fields are required.")

                st.divider()
                st.subheader("🔑 Reset User Password")
                df_all_users = pd.read_sql("SELECT username, full_name, role, is_active FROM users", conn)
                if not df_all_users.empty:
                    with st.form("reset_password_form", clear_on_submit=True):
                        u_choices = {
                            f"{r['full_name']} ({r['username']}) [{r['role']}]": r["username"]
                            for _, r in df_all_users.iterrows()
                        }
                        target_u_label = st.selectbox("Select Account", list(u_choices.keys()))
                        new_pw = st.text_input("New Password", type="password")
                        reset_btn = st.form_submit_button("Update Password", use_container_width=True)
                        if reset_btn:
                            if not new_pw:
                                st.error("Enter a new password.")
                            else:
                                try:
                                    cursor = conn.cursor()
                                    cursor.execute(
                                        "UPDATE users SET password = ? WHERE username = ?",
                                        (new_pw, u_choices[target_u_label]),
                                    )
                                    conn.commit()
                                    st.success("Password updated successfully.")
                                except Exception as exc:
                                    conn.rollback()
                                    st.error(f"Password update failed: {exc}")

            with col_list:
                st.subheader("📋 Existing Staff Accounts")
                df_staff = pd.read_sql(
                    "SELECT id, username, full_name, department, role, is_active, created_at FROM users", conn
                )
                st.dataframe(df_staff, use_container_width=True, hide_index=True)

                fac_only = df_staff[df_staff["role"] == "Faculty"]
                if not fac_only.empty:
                    st.markdown("**Activate / Deactivate Faculty Account**")
                    f_toggle_map = {
                        f"{r['full_name']} ({r['username']}) — {'Active' if r['is_active'] else 'Inactive'}": (
                            r["username"],
                            int(r["is_active"]),
                        )
                        for _, r in fac_only.iterrows()
                    }
                    sel_toggle = st.selectbox("Choose Faculty", list(f_toggle_map.keys()))
                    chosen_user, curr_active = f_toggle_map[sel_toggle]
                    btn_label = "Deactivate Account" if curr_active == 1 else "Activate Account"
                    if st.button(btn_label):
                        try:
                            cursor = conn.cursor()
                            cursor.execute(
                                "UPDATE users SET is_active = ? WHERE username = ?",
                                (0 if curr_active == 1 else 1, chosen_user),
                            )
                            conn.commit()
                            st.success(f"Updated status for `{chosen_user}`.")
                            st.rerun()
                        except Exception as exc:
                            conn.rollback()
                            st.error(f"Status update failed: {exc}")

        # ----------------------------------------------------------------------
        # 5. MASTER STUDENT DATABASE & EXPORT
        # ----------------------------------------------------------------------
        elif menu == "🗂️ Master Student Database":
            st.markdown(
                """
                <div class="app-header">
                    <h2>🗂️ Complete Department Student Database</h2>
                    <p>Search, filter, manage assignments, and export full admission reports</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            df_master = pd.read_sql("SELECT * FROM students", conn)
            if not df_master.empty:
                c_s1, c_s2, c_s3 = st.columns(3)
                with c_s1:
                    search_q = st.text_input("Search Name, Phone, or College", placeholder="Type to search...").strip()
                with c_s2:
                    st_filter = st.selectbox("Filter by Status", ["All"] + STATUS_OPTIONS)
                with c_s3:
                    fac_filter_opts = ["All", "Unassigned"] + sorted(
                        [u for u in df_master["assigned_to"].dropna().unique() if str(u).strip()]
                    )
                    fac_filter = st.selectbox("Filter by Assigned Faculty", fac_filter_opts)

                view_df = df_master.copy()
                if search_q:
                    q_low = search_q.lower()
                    view_df = view_df[
                        view_df["student_name"].fillna("").str.lower().str.contains(q_low, regex=False)
                        | view_df["phone_number"].fillna("").str.lower().str.contains(q_low, regex=False)
                        | view_df["previous_college"].fillna("").str.lower().str.contains(q_low, regex=False)
                    ]
                if st_filter != "All":
                    view_df = view_df[view_df["status"] == st_filter]
                if fac_filter == "Unassigned":
                    view_df = view_df[view_df["assigned_to"].isna() | (view_df["assigned_to"].str.strip() == "")]
                elif fac_filter != "All":
                    view_df = view_df[view_df["assigned_to"] == fac_filter]

                st.download_button(
                    label="📥 Export Filtered Report to CSV (Excel)",
                    data=view_df.to_csv(index=False).encode("utf-8"),
                    file_name=f"admission_report_{date.today()}.csv",
                    mime="text/csv",
                    type="primary",
                )
                st.dataframe(view_df, use_container_width=True, hide_index=True)

                with st.expander("🔄 Reassign or Unassign Filtered Students"):
                    df_active_fac = pd.read_sql(
                        "SELECT username, full_name FROM users WHERE role = 'Faculty' AND is_active = 1", conn
                    )
                    reassign_targets = {"Unassign (Move to Pending Pool)": None}
                    for _, fr in df_active_fac.iterrows():
                        reassign_targets[f"{fr['full_name']} ({fr['username']})"] = fr["username"]

                    chosen_target_label = st.selectbox("Target Faculty / Pool", list(reassign_targets.keys()))
                    if st.button("Apply Reassignment to Filtered Rows"):
                        if view_df.empty:
                            st.warning("No rows in current filter.")
                        else:
                            try:
                                cursor = conn.cursor()
                                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                target_u = reassign_targets[chosen_target_label]
                                sids = [int(x) for x in view_df["id"].tolist()]
                                cursor.executemany(
                                    "UPDATE students SET assigned_to = ?, updated_at = ? WHERE id = ?",
                                    [(target_u, now_str, sid) for sid in sids],
                                )
                                conn.commit()
                                st.success(f"Updated assignment for {len(sids)} students.")
                                st.rerun()
                            except Exception as exc:
                                conn.rollback()
                                st.error(f"Reassignment failed: {exc}")
            else:
                st.info("No records in database.")
    finally:
        conn.close()


# ==============================================================================
# FACULTY PORTAL
# ==============================================================================
elif st.session_state.role == "Faculty":
    conn = get_connection()
    my_username = st.session_state.username

    try:
        if menu == "📞 My Assigned Students & Calls":
            st.markdown(
                """
                <div class="app-header">
                    <h2>📞 Assigned Student Call List</h2>
                    <p>Tap any phone number to launch your calling app directly, then log status & remarks</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if st.session_state.last_save_message:
                st.success(st.session_state.last_save_message)
                st.session_state.last_save_message = ""

            df_my = pd.read_sql(
                "SELECT * FROM students WHERE assigned_to = ? ORDER BY id ASC",
                conn,
                params=(my_username,),
            )

            if df_my.empty:
                st.info("No students have been assigned to you yet. Please contact your HOD.")
            else:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("My Assigned Students", len(df_my))
                c2.metric("Pending Calls", int((df_my["status"] == "Pending").sum()))
                c3.metric("Interested", int((df_my["status"] == "Interested").sum()))
                c4.metric("Admission Confirmed", int((df_my["status"] == "Admission Confirmed").sum()))

                st.divider()

                f_col1, f_col2 = st.columns([1.2, 1])
                with f_col1:
                    status_filter = st.selectbox(
                        "Filter List by Calling Status",
                        ["All"] + STATUS_OPTIONS,
                    )
                with f_col2:
                    q_student = st.text_input("Quick Search Student or Phone", placeholder="Name or number...").strip()

                df_view = df_my.copy()
                if status_filter != "All":
                    df_view = df_view[df_view["status"] == status_filter]
                if q_student:
                    ql = q_student.lower()
                    df_view = df_view[
                        df_view["student_name"].fillna("").str.lower().str.contains(ql, regex=False)
                        | df_view["phone_number"].fillna("").str.lower().str.contains(ql, regex=False)
                    ]

                # Direct Click-to-Call Cards (Mobile & Desktop Friendly)
                st.subheader("📱 Quick Call Directory (Tap Number to Call)")
                if df_view.empty:
                    st.info("No matching students for the selected filter.")
                else:
                    for _, row in df_view.iterrows():
                        sid = int(row["id"])
                        s_name = str(row["student_name"] or "")
                        s_phone = str(row["phone_number"] or "")
                        s_course = str(row["course_interest"] or "Other")
                        s_college = str(row["previous_college"] or "Not Specified")
                        s_caste = str(row["caste"] or "Not Specified")
                        s_status = str(row["status"] or "Pending")
                        s_remark = str(row["latest_remark"] or "").strip()
                        last_dt = str(row["last_called_date"] or "Not called yet")

                        card_c1, card_c2 = st.columns([4.5, 1.2])
                        with card_c1:
                            remark_html = (
                                f"<div class='student-remark'><strong>Remark:</strong> {s_remark}</div>"
                                if s_remark
                                else "<div class='student-remark'><em>No remark logged yet</em></div>"
                            )
                            st.markdown(
                                f"""
                                <div class="student-card">
                                    <div class="student-card-header">
                                        <span class="student-name">#{sid} · {s_name}</span>
                                        <span class="status-badge">{s_status}</span>
                                        <a class="call-link" href="{tel_href(s_phone)}">📞 {s_phone}</a>
                                    </div>
                                    <div class="student-meta">
                                        Course: <strong>{s_course}</strong> · College: {s_college} · Category: {s_caste} · Last Called: {last_dt}
                                    </div>
                                    {remark_html}
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                        with card_c2:
                            if st.button("✍️ Update", key=f"select_btn_{sid}", use_container_width=True):
                                st.session_state.active_student_id = sid
                                st.rerun()

                st.divider()

                # Reliable Remark & Status Update Form
                st.subheader("✍️ Log Call & Update Student Status")

                student_ids_all = [int(x) for x in df_my["id"].tolist()]
                if st.session_state.active_student_id not in student_ids_all:
                    st.session_state.active_student_id = student_ids_all[0]

                def format_student_option(sid_val: int) -> str:
                    r = df_my[df_my["id"] == sid_val].iloc[0]
                    return f"#{int(r['id'])} — {r['student_name']} ({r['phone_number']}) | {r['course_interest']}"

                selected_sid = st.selectbox(
                    "Select Student to Update",
                    options=student_ids_all,
                    index=student_ids_all.index(st.session_state.active_student_id),
                    format_func=format_student_option,
                )
                st.session_state.active_student_id = int(selected_sid)

                current_row = df_my[df_my["id"] == selected_sid].iloc[0]
                curr_phone = str(current_row["phone_number"] or "")

                st.markdown(
                    f"**Direct Call:** <a class='call-link' href='{tel_href(curr_phone)}'>📞 Call {current_row['student_name']} ({curr_phone})</a>",
                    unsafe_allow_html=True,
                )

                with st.form(key=f"faculty_call_update_{selected_sid}", clear_on_submit=False):
                    col_u1, col_u2 = st.columns(2)
                    with col_u1:
                        curr_status = current_row["status"] if current_row["status"] in STATUS_OPTIONS else "Pending"
                        new_status = st.selectbox(
                            "Call Outcome / Status",
                            STATUS_OPTIONS,
                            index=STATUS_OPTIONS.index(curr_status),
                        )
                    with col_u2:
                        st.info(
                            f"**College:** {current_row['previous_college']} | "
                            f"**Caste:** {current_row['caste']} | "
                            f"**Course:** {current_row['course_interest']}"
                        )

                    existing_remark = "" if pd.isna(current_row["latest_remark"]) else str(current_row["latest_remark"])
                    remark_text = st.text_area(
                        "Calling Remark / Student Feedback",
                        value=existing_remark,
                        height=110,
                        placeholder="e.g., Spoken with student; interested in BCA, visiting campus on Friday with parents.",
                    )

                    save_call = st.form_submit_button(
                        "✅ Save Call Status & Log Activity", type="primary", use_container_width=True
                    )

                    if save_call:
                        clean_remark = (remark_text or "").strip()
                        if new_status != "Pending" and not clean_remark:
                            st.warning("Please enter a brief remark describing the call outcome before saving.")
                        else:
                            try:
                                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                today_str = date.today().strftime("%Y-%m-%d")
                                cursor = conn.cursor()

                                cursor.execute(
                                    """
                                    UPDATE students
                                    SET status = ?, latest_remark = ?, last_called_date = ?, updated_at = ?
                                    WHERE id = ? AND assigned_to = ?
                                    """,
                                    (new_status, clean_remark, today_str, now_str, int(selected_sid), my_username),
                                )

                                cursor.execute(
                                    """
                                    INSERT INTO call_logs (
                                        student_id, student_name, faculty_username, faculty_name,
                                        status, remark, call_date, timestamp
                                    )
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        int(selected_sid),
                                        str(current_row["student_name"]),
                                        my_username,
                                        st.session_state.full_name,
                                        new_status,
                                        clean_remark,
                                        today_str,
                                        now_str,
                                    ),
                                )

                                conn.commit()
                                st.session_state.last_save_message = (
                                    f"Saved status '{new_status}' and remark for **{current_row['student_name']}**."
                                )
                                st.rerun()
                            except Exception as exc:
                                conn.rollback()
                                st.error(f"Error saving call update: {exc}")

        elif menu == "🕒 My Daily Call Log":
            st.markdown(
                """
                <div class="app-header">
                    <h2>🕒 My Daily Call Activity History</h2>
                    <p>Complete timestamped log of your calls and remarks</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            df_my_logs = pd.read_sql(
                "SELECT timestamp, student_name, status, remark FROM call_logs WHERE faculty_username = ? ORDER BY id DESC",
                conn,
                params=(my_username,),
            )
            if not df_my_logs.empty:
                st.dataframe(df_my_logs, use_container_width=True, hide_index=True)
            else:
                st.info("You haven't logged any calls yet.")
    finally:
        conn.close()