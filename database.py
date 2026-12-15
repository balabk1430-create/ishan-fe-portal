import os, sqlite3, hashlib, streamlit as st
from turso_bridge import pull_turso_once, turso_pipeline

DB_PATH = "ishan_workflow.db"
WRITE_PREFIXES = ("INSERT", "UPDATE", "DELETE", "REPLACE", "CREATE", "DROP")

def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.strip().encode("utf-8")).hexdigest()

class FastTursoCursor:
    def __init__(self, cur: sqlite3.Cursor, pending_writes: list):
        self._cur = cur
        self._pending = pending_writes

    def execute(self, sql: str, params=()):
        res = self._cur.execute(sql, params)
        fw = sql.strip().split(None, 1)[0].upper() if sql.strip() else ""
        if fw in WRITE_PREFIXES:
            self._pending.append((sql, list(params)))
        return res

    def executemany(self, sql: str, seq_of_params):
        seq_list = list(seq_of_params)
        res = self._cur.executemany(sql, seq_list)
        fw = sql.strip().split(None, 1)[0].upper() if sql.strip() else ""
        if fw in WRITE_PREFIXES:
            for p in seq_list:
                self._pending.append((sql, list(p)))
        return res

    def __getattr__(self, name):
        return getattr(self._cur, name)

class FastTursoConnection:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
        self._pending = []

    def cursor(self):
        return FastTursoCursor(self._conn.cursor(), self._pending)

    def execute(self, sql: str, params=()):
        return self.cursor().execute(sql, params)

    def commit(self):
        if self._pending:
            stmts = list(self._pending)
            self._pending.clear()
            res = turso_pipeline(stmts)
            if res and "results" in res:
                for item in res["results"]:
                    if item.get("type") == "error":
                        msg = item.get("error", {}).get("message", "")
                        if "duplicate" not in msg.lower() and "already exists" not in msg.lower():
                            st.error(f"Turso Save Error: {msg}")
        self._conn.commit()

    def __getattr__(self, name):
        return getattr(self._conn, name)

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return FastTursoConnection(conn)

def _ensure_column(cur, table: str, col: str, col_def: str):
    existing = [r[1] for r in cur.execute(f"PRAGMA table_info({table})").fetchall()]
    if col not in existing:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

@st.cache_resource(show_spinner=False)
def init_database():
    pull_turso_once(DB_PATH)
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""CREATE TABLE IF NOT EXISTS EngineerMasters (
        EmployeeID TEXT PRIMARY KEY, EngineerName TEXT NOT NULL, MobileNumber TEXT,
        EmailID TEXT UNIQUE NOT NULL, Password TEXT DEFAULT 'Ishan@2026', PhotoPath TEXT,
        PhotoBase64 TEXT DEFAULT '', Zone TEXT, City TEXT, Branch TEXT, Office TEXT,
        Department TEXT, SubDepartment TEXT, Designation TEXT, TechRole TEXT,
        UserRole TEXT DEFAULT 'Field Engineer', Status TEXT DEFAULT 'Available', Active INTEGER DEFAULT 1
    )""")
    _ensure_column(cur, "EngineerMasters", "PhotoPath", "TEXT")
    _ensure_column(cur, "EngineerMasters", "PhotoBase64", "TEXT DEFAULT ''")
    _ensure_column(cur, "EngineerMasters", "Password", "TEXT DEFAULT 'Ishan@2026'")

    cur.execute("""CREATE TABLE IF NOT EXISTS ActiveVisits (
        EmployeeID TEXT PRIMARY KEY, EngineerName TEXT, Zone TEXT, City TEXT,
        TaskID INTEGER, PunchInTime TEXT, Latitude REAL, Longitude REAL, Status TEXT DEFAULT 'Active'
    )""")
    _ensure_column(cur, "ActiveVisits", "TaskID", "INTEGER")

    cur.execute("""CREATE TABLE IF NOT EXISTS ProductivityTrackers (
        id INTEGER PRIMARY KEY AUTOINCREMENT, VisitDate TEXT, EngineerName TEXT,
        EmployeeID TEXT, Zone TEXT, City TEXT, ActivityType TEXT, CustomerName TEXT,
        TicketNumber TEXT, ServiceID TEXT, Address TEXT, CustomerLatLong TEXT,
        BTSEndLatLong TEXT, WorkDone TEXT, Status TEXT, RescheduleDate TEXT,
        Latitude REAL, Longitude REAL, PhotoURL TEXT, PhotoBase64 TEXT,
        VisitStartTime TEXT, CustomerReachedTime TEXT, TravelDuration TEXT,
        TravelKm REAL, VisitEndTime TEXT, WorkDuration TEXT, TeamMembers TEXT
    )""")
    for c in ["Address", "CustomerLatLong", "BTSEndLatLong", "RescheduleDate", "TeamMembers", "PhotoBase64", "CustomerReachedTime", "TravelDuration", "WorkDuration"]:
        _ensure_column(cur, "ProductivityTrackers", c, "TEXT")

    cur.execute("""CREATE TABLE IF NOT EXISTS CanceledPlans (
        id INTEGER PRIMARY KEY AUTOINCREMENT, CancelDate TEXT, CancelTime TEXT,
        EmployeeID TEXT, EngineerName TEXT, Zone TEXT, City TEXT, TaskID INTEGER,
        CustomerName TEXT, TicketNumber TEXT, CancelReason TEXT, Latitude REAL, Longitude REAL
    )""")

    cur.execute("""CREATE TABLE IF NOT EXISTS AssignedTasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, CreatedDate TEXT, CreatedTime TEXT,
        AssignedByEmail TEXT, AssignedByName TEXT, AssignedByRole TEXT,
        EmployeeID TEXT, EngineerName TEXT, Zone TEXT, City TEXT, ActivityType TEXT,
        CustomerName TEXT, TicketNumber TEXT, ServiceID TEXT, Address TEXT,
        CustomerLatLong TEXT, BTSEndLatLong TEXT, Priority TEXT DEFAULT 'Normal',
        TaskStatus TEXT DEFAULT 'Assigned', RescheduleDate TEXT, StatusRemark TEXT, UpdatedAt TEXT,
        ReminderSent INTEGER DEFAULT 0
    )""")
    for c in ["ServiceID", "Address", "CustomerLatLong", "BTSEndLatLong", "RescheduleDate"]:
        _ensure_column(cur, "AssignedTasks", c, "TEXT")
    _ensure_column(cur, "AssignedTasks", "ReminderSent", "INTEGER DEFAULT 0")

    cur.execute("""CREATE TABLE IF NOT EXISTS EngineerLocations (
        EmployeeID TEXT PRIMARY KEY, EngineerName TEXT, Zone TEXT, City TEXT,
        Latitude REAL, Longitude REAL, VisitStatus TEXT, LastUpdated TEXT
    )""")
    _ensure_column(cur, "EngineerLocations", "VisitStatus", "TEXT")

    cur.execute("""CREATE TABLE IF NOT EXISTS LocationHistory (
        id INTEGER PRIMARY KEY AUTOINCREMENT, EmployeeID TEXT, EngineerName TEXT,
        Zone TEXT, Latitude REAL, Longitude REAL, RecordedAt TEXT
    )""")

    cur.execute("""CREATE TABLE IF NOT EXISTS DailyAttendance (
        AttendanceDate TEXT, EmployeeID TEXT, EngineerName TEXT, Zone TEXT, City TEXT,
        PunchInTime TEXT, PunchOutTime TEXT, WorkingHours TEXT, AttendanceStatus TEXT,
        LeaveType TEXT, LeaveReason TEXT, PRIMARY KEY (AttendanceDate, EmployeeID)
    )""")
    for c in ["PunchOutTime", "WorkingHours", "LeaveType", "LeaveReason"]:
        _ensure_column(cur, "DailyAttendance", c, "TEXT")

    cur.execute("""INSERT OR IGNORE INTO EngineerMasters
        (EmployeeID, EngineerName, MobileNumber, EmailID, Password, PhotoPath, Zone, City, Branch, Office, Department, SubDepartment, Designation, TechRole, UserRole, Status, Active)
        VALUES ('11006', 'Balakumaran M', '', 'm.balakumaran@ishantechnologies.com', 'Ishan@2026', '', 'All', 'Bengaluru', 'HQ', 'Corporate', 'Operations', 'Management', 'Admin', 'Admin', 'Admin', 'Available', 1)
    """)

    conn.commit()
    conn.close()
    return True
