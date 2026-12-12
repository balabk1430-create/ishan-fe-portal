import os
import sqlite3
import hashlib
import streamlit as st
from turso_bridge import pull_turso_to_local, push_local_to_turso

DB_PATH = "ishan_workflow.db"

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.strip().encode("utf-8")).hexdigest()

class TursoSyncedConnection:
    """Wraps sqlite3.Connection so every commit() persists immediately to Turso Cloud."""
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def commit(self):
        self._conn.commit()
        try:
            push_local_to_turso(DB_PATH)
        except Exception:
            pass

    def __getattr__(self, name):
        return getattr(self._conn, name)

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return TursoSyncedConnection(conn)

def _ensure_column(cur, table: str, col: str, col_def: str):
    existing = [r[1] for r in cur.execute(f"PRAGMA table_info({table})").fetchall()]
    if col not in existing:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

def init_database():
    # Pull latest permanent cloud data from Turso on fresh container startup
    if not st.session_state.get("_turso_pulled"):
        try:
            pulled = pull_turso_to_local(DB_PATH)
            st.session_state["_turso_pulled"] = True
        except Exception:
            pulled = False

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS EngineerMasters (
        EmployeeID TEXT PRIMARY KEY,
        EngineerName TEXT NOT NULL,
        MobileNumber TEXT,
        EmailID TEXT UNIQUE NOT NULL,
        PasswordHash TEXT,
        PhotoPath TEXT,
        Zone TEXT,
        City TEXT,
        Branch TEXT,
        Office TEXT,
        Department TEXT,
        SubDepartment TEXT,
        Designation TEXT,
        TechRole TEXT,
        UserRole TEXT DEFAULT 'Field Engineer',
        Status TEXT DEFAULT 'Available',
        Active INTEGER DEFAULT 1
    )""")
    _ensure_column(cur, "EngineerMasters", "PhotoPath", "TEXT")
    _ensure_column(cur, "EngineerMasters", "PlainPassword", "TEXT")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ActiveVisits (
        EmployeeID TEXT PRIMARY KEY,
        EngineerName TEXT,
        Zone TEXT,
        City TEXT,
        TaskID INTEGER,
        PunchInTime TEXT,
        Latitude REAL,
        Longitude REAL,
        Status TEXT DEFAULT 'Active'
    )""")
    _ensure_column(cur, "ActiveVisits", "TaskID", "INTEGER")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ProductivityTrackers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        VisitDate TEXT,
        EngineerName TEXT,
        EmployeeID TEXT,
        Zone TEXT,
        City TEXT,
        ActivityType TEXT,
        CustomerName TEXT,
        TicketNumber TEXT,
        ServiceID TEXT,
        Address TEXT,
        CustomerLatLong TEXT,
        BTSEndLatLong TEXT,
        WorkDone TEXT,
        Status TEXT,
        RescheduleDate TEXT,
        Latitude REAL,
        Longitude REAL,
        PhotoURL TEXT,
        VisitStartTime TEXT,
        VisitEndTime TEXT
    )""")
    _ensure_column(cur, "ProductivityTrackers", "Address", "TEXT")
    _ensure_column(cur, "ProductivityTrackers", "CustomerLatLong", "TEXT")
    _ensure_column(cur, "ProductivityTrackers", "BTSEndLatLong", "TEXT")
    _ensure_column(cur, "ProductivityTrackers", "RescheduleDate", "TEXT")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS CanceledPlans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        CancelDate TEXT,
        CancelTime TEXT,
        EmployeeID TEXT,
        EngineerName TEXT,
        Zone TEXT,
        City TEXT,
        TaskID INTEGER,
        CustomerName TEXT,
        TicketNumber TEXT,
        CancelReason TEXT,
        Latitude REAL,
        Longitude REAL
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS AssignedTasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        CreatedDate TEXT,
        CreatedTime TEXT,
        AssignedByEmail TEXT,
        AssignedByName TEXT,
        AssignedByRole TEXT,
        EmployeeID TEXT,
        EngineerName TEXT,
        Zone TEXT,
        City TEXT,
        ActivityType TEXT,
        CustomerName TEXT,
        TicketNumber TEXT,
        ServiceID TEXT,
        Address TEXT,
        CustomerLatLong TEXT,
        BTSEndLatLong TEXT,
        Priority TEXT DEFAULT 'Normal',
        TaskStatus TEXT DEFAULT 'Assigned',
        RescheduleDate TEXT,
        StatusRemark TEXT,
        UpdatedAt TEXT
    )""")
    _ensure_column(cur, "AssignedTasks", "ServiceID", "TEXT")
    _ensure_column(cur, "AssignedTasks", "Address", "TEXT")
    _ensure_column(cur, "AssignedTasks", "CustomerLatLong", "TEXT")
    _ensure_column(cur, "AssignedTasks", "BTSEndLatLong", "TEXT")
    _ensure_column(cur, "AssignedTasks", "RescheduleDate", "TEXT")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS EngineerLocations (
        EmployeeID TEXT PRIMARY KEY,
        EngineerName TEXT,
        Zone TEXT,
        City TEXT,
        Latitude REAL,
        Longitude REAL,
        VisitStatus TEXT,
        LastUpdated TEXT
    )""")
    _ensure_column(cur, "EngineerLocations", "VisitStatus", "TEXT")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS LocationHistory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        EmployeeID TEXT,
        EngineerName TEXT,
        Zone TEXT,
        Latitude REAL,
        Longitude REAL,
        RecordedAt TEXT
    )""")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS DailyAttendance (
        AttendanceDate TEXT,
        EmployeeID TEXT,
        EngineerName TEXT,
        Zone TEXT,
        City TEXT,
        PunchInTime TEXT,
        PunchOutTime TEXT,
        WorkingHours TEXT,
        AttendanceStatus TEXT,
        LeaveType TEXT,
        LeaveReason TEXT,
        PRIMARY KEY (AttendanceDate, EmployeeID)
    )""")
    _ensure_column(cur, "DailyAttendance", "PunchOutTime", "TEXT")
    _ensure_column(cur, "DailyAttendance", "WorkingHours", "TEXT")
    _ensure_column(cur, "DailyAttendance", "LeaveType", "TEXT")
    _ensure_column(cur, "DailyAttendance", "LeaveReason", "TEXT")

    default_pw = hash_password("Ishan@2026")
    cur.execute("""
    INSERT OR IGNORE INTO EngineerMasters
    (EmployeeID, EngineerName, MobileNumber, EmailID, PasswordHash, PlainPassword, PhotoPath, Zone, City, Branch, Office, Department, SubDepartment, Designation, TechRole, UserRole, Status, Active)
    VALUES ('11006', 'Balakumaran M', '', 'm.balakumaran@ishantechnologies.com', ?, 'Ishan@2026', '', 'All', 'Bengaluru', 'HQ', 'Corporate', 'Operations', 'Management', 'Admin', 'Admin', 'Admin', 'Available', 1)
    """, (default_pw,))

    conn.commit()
    conn.close()
    try:
        push_local_to_turso(DB_PATH)
    except Exception:
        pass
