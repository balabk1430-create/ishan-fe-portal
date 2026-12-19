from mobile_alerts import send_fe_mobile_alert, check_1hr_task_reminders
import base64
import io
import os
from datetime import datetime, timedelta
import pandas as pd
import pydeck as pdk
import streamlit as st

st.markdown("""
<link rel="manifest" href='data:application/manifest+json,{"name":"Ishan FE Portal","short_name":"Ishan FE","start_url":"/","display":"standalone","background_color":"#0e1117","theme_color":"#0e1117"}'>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Ishan FE">
""", unsafe_allow_html=True)

from streamlit_autorefresh import st_autorefresh
from streamlit_js_eval import get_geolocation

from database import get_connection, hash_password, init_database

st.set_page_config(page_title="Ishan Technologies | FE Productivity & Tracking", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
    <style>
    [data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stStatusWidget"] {display: none !important;} [data-testid="stExpandSidebarButton"], [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"] {display: flex !important; visibility: visible !important; opacity: 1 !important; z-index: 999999 !important;}
    header {background: transparent !important;}
    [data-testid="stHeaderActionElements"] {display: none !important;}
.stApp, .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp label, .stApp span, [data-testid="stMarkdownContainer"] {
    color: #FFFFFF !important;
}

iframe[title*="streamlit_js_eval"], iframe[title*="st_autorefresh"], [data-testid="stCustomComponentV1"], .element-container:has(iframe) {
    height: 0px !important;
    min-height: 0px !important;
    max-height: 0px !important;
    margin: 0 !important;
    padding: 0 !important;
    overflow: hidden !important;
    border: none !important;
}

.dummy {
}
[data-testid="stCaptionContainer"], .stCaption {
    color: #CBD5E1 !important;
}
    </style>
""", unsafe_allow_html=True)
st.markdown("""
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Ishan FE">
<meta name="theme-color" content="#0B132B">
""", unsafe_allow_html=True)
UPLOAD_DIR = "uploaded_photos"
PROFILE_DIR = "profile_pics"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PROFILE_DIR, exist_ok=True)
init_database()
conn = get_connection()

import math
from zoneinfo import ZoneInfo

IST_TZ = ZoneInfo("Asia/Kolkata")

def ist_now():
    return datetime.now(IST_TZ).replace(tzinfo=None)


def _haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * R * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

def ensure_travel_columns(db_conn):
    for stmt in [
        "ALTER TABLE ActiveVisits ADD COLUMN CustomerReachedTime TEXT DEFAULT ''",
        "ALTER TABLE ActiveVisits ADD COLUMN TravelDuration TEXT DEFAULT ''",
        "ALTER TABLE ActiveVisits ADD COLUMN TravelKm REAL DEFAULT 0.0",
        "ALTER TABLE ProductivityTrackers ADD COLUMN CustomerReachedTime TEXT DEFAULT ''",
        "ALTER TABLE ProductivityTrackers ADD COLUMN TravelDuration TEXT DEFAULT ''",
        "ALTER TABLE ProductivityTrackers ADD COLUMN TravelKm REAL DEFAULT 0.0",
        "ALTER TABLE ProductivityTrackers ADD COLUMN WorkDuration TEXT DEFAULT ''"
    ]:
        try:
            db_conn.execute(stmt)
        except Exception:
            pass
    db_conn.commit()

ensure_travel_columns(conn)
for _alter in [
    "ALTER TABLE EngineerMasters ADD COLUMN PhotoBase64 TEXT DEFAULT ''",
    "ALTER TABLE EngineerMasters ADD COLUMN Password TEXT DEFAULT 'Ishan@2026'",
    "ALTER TABLE ProductivityTrackers ADD COLUMN PhotoBase64 TEXT DEFAULT ''"
]:
    try:
        conn.execute(_alter)
    except Exception:
        pass
conn.commit()


if st.query_params.get("run_reminders") == "1":
    check_1hr_task_reminders(conn)
    st.write("REMINDERS_CHECKED_IST")
    st.stop()


ZONES = ["Karnataka", "AP/Telangana", "TN/Kerala"]
ACTIVITY_OPTIONS = [
    "PM Activity",
    "L2 Survey",
    "New Link",
    "New Link Testing",
    "RF Alignment",
    "Down Call",
    "Material Recovery",
    "Fiber Cut",
    "Shifting POP or Customer",
]
PRIORITY_RANK = {"Urgent": 1, "High": 2, "Normal": 3}

def sort_by_priority(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "Priority" not in df.columns:
        return df
    out = df.copy()
    out["_p_rank"] = out["Priority"].map(lambda p: PRIORITY_RANK.get(str(p).strip(), 9))
    out = out.sort_values(by=["_p_rank", "id"], ascending=[True, True]).drop(columns=["_p_rank"])
    return out

def apply_ishan_bg():
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"], .stApp {
        background: radial-gradient(circle at 85% 90%, rgba(215, 25, 32, 0.28) 0%, rgba(11, 19, 43, 0) 45%),
                    linear-gradient(135deg, #0B132B 0%, #1C2541 55%, #0B132B 100%) !important;
    }
    [data-testid="stSidebar"] > div:first-child {
        background-color: #111936 !important;
    }
    [data-testid="stHeader"] {
        background: transparent !important;
    }
    .stDeployButton {
        display: none !important;
    }
    </style>
    """, unsafe_allow_html=True)

apply_ishan_bg()

def to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Report") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
    return buf.getvalue()

def calc_working_hours(in_str: str, out_str: str) -> str:
    try:
        t1 = datetime.strptime(in_str, "%H:%M:%S")
        t2 = datetime.strptime(out_str, "%H:%M:%S")
        secs = max(0, int((t2 - t1).total_seconds()))
        hrs, rem = divmod(secs, 3600)
        mins = rem // 60
        return f"{hrs}h {mins}m"
    except Exception:
        return "0h 0m"

if "user_email" not in st.session_state:
    st.session_state.user_email = ""

if not st.session_state.user_email:
    if os.path.exists("ishan_logo.svg"):
        st.image("ishan_logo.svg", width=340)
    st.title("Field Productivity & Live Tracking Portal")
    st.subheader("Sign In with Work Email & Password")
    with st.form("login_form"):
        email_in = st.text_input("Work Email", placeholder="m.balakumaran@ishantechnologies.com")
        pw_in = st.text_input("Password", type="password", placeholder="Enter password (Initial: Ishan@2026)")
        if st.form_submit_button("Sign In", type="primary"):
            row = conn.execute(
                "SELECT * FROM EngineerMasters WHERE LOWER(EmailID) = ? AND Active = 1",
                (email_in.strip().lower(),),
            ).fetchone()
            if row and str(row["Password"] or "Ishan@2026").strip() == pw_in.strip():
                st.session_state.user_email = row["EmailID"].lower()
                st.session_state.nav_screen = None
                st.rerun()
            else:
                st.error("Invalid email/password or inactive account.")
    st.divider()
    if os.path.exists("assets/IshanFE.apk"):
        with open("assets/IshanFE.apk", "rb") as _apk_f:
            st.download_button(
                label="ðŸ“¥ Download Android App (IshanFE.apk)",
                data=_apk_f.read(),
                file_name="IshanFE.apk",
                mime="application/vnd.android.package-archive",
                use_container_width=True,
                type="primary"
            )
    else:
        st.link_button("ðŸ“¥ Download Android App (IshanFE.apk)", "https://github.com", use_container_width=True)
    st.caption("ðŸ“± **Android Field Engineers:** Download & install **IshanFE.apk** above, then set Location permission to **Allow all the time**.  |  ðŸŽ **iPhone Users:** Open in **Safari** â†’ Share (`â–¡â†‘`) â†’ **Add to Home Screen**.")

    st.stop()

user_row = conn.execute(
    "SELECT * FROM EngineerMasters WHERE LOWER(EmailID) = ? AND Active = 1",
    (st.session_state.user_email.lower(),),
).fetchone()

if not user_row:
    st.session_state.user_email = ""
    st.rerun()

user = dict(user_row)
role = str(user["UserRole"]).strip()
user_zone = str(user["Zone"]).strip()
emp_id = user["EmployeeID"]
now_dt = ist_now()
today_str = now_dt.strftime("%Y-%m-%d")
is_sunday = (now_dt.weekday() == 6)

is_admin_or_gm = role in ["Admin", "Executive", "GM"]
can_edit_staff = role in ["Admin", "Executive"]
is_tl_or_mgr = role in ["TL", "Manager"]
is_fe = role == "Field Engineer"

# --- ROLE-BASED DEVICE & STANDALONE APP RESTRICTION ---
_ua_str = ""
try:
    _ua_str = str(st.context.headers.get("User-Agent", "")).lower()
except Exception:
    _ua_str = ""

_is_mobile_device = any(k in _ua_str for k in ["android", "iphone", "ipad", "ipod", "mobile", "opera mini", "iemobile"])
_can_use_desktop = (is_admin_or_gm or can_edit_staff or is_tl_or_mgr)

if not _can_use_desktop:
    from streamlit_js_eval import streamlit_js_eval
    _standalone_val = streamlit_js_eval(
        js_expressions="(() => { try { const w = window.top || window; const isStandalone = w.matchMedia('(display-mode: standalone)').matches || w.matchMedia('(display-mode: minimal-ui)').matches || w.navigator.standalone === true; const noUrlBar = (w.outerHeight - w.innerHeight) < 85 && !/wv|FBAN|FBAV|Instagram|WhatsApp/i.test(navigator.userAgent); return (isStandalone || noUrlBar) ? 'YES' : 'NO'; } catch(e) { return 'YES'; } })()",
        key=f"pwa_standalone_chk_{emp_id}"
    )
    if _standalone_val is None:
        st.info("Verifying mobile app launch mode...")
        st.stop()

    _is_native_apk = (st.query_params.get("native_apk", "") == "1") or ("ishanfe" in _ua_str)
    if not _is_native_apk and ((_ua_str and not _is_mobile_device) or (_standalone_val != "YES")):
        if os.path.exists("ishan_logo.svg"):
            st.image("ishan_logo.svg", width=280)
        st.error("ðŸš« **Mobile Browser Login Blocked â€” Open From Installed App Icon Only**")
        st.warning(f"Hello **{user['EngineerName']}** (`{role}`), logging in from a regular mobile browser (Chrome / Safari / WhatsApp) or PC is blocked for Field Engineers. Please open this link in Chrome (Android) or Safari (iPhone), tap menu -> Install App / Add to Home Screen, then open the Ishan FE icon from your Home Screen.")
        if st.button("ðŸšª Logout", type="primary"):
            st.session_state.user_email = ""
            st.rerun()
        st.stop()


fe_lat = None
fe_lon = None
has_valid_gps = False
if is_fe and st.session_state.get("nav_screen", "Punch In / Visit & Punch Out") == "Punch In / Visit & Punch Out":
    _av_check = conn.execute("SELECT 1 FROM ActiveVisits WHERE EmployeeID = ?", (emp_id,)).fetchone()
    if _av_check:
        # Track continuously every 30s ONLY during active visit (middle time)
        st_autorefresh(interval=30000, key=f"fe_active_visit_gps_{emp_id}")
    geo = get_geolocation()
    has_valid_gps = (
        isinstance(geo, dict)
        and "coords" in geo
        and isinstance(geo["coords"], dict)
        and geo["coords"].get("latitude") is not None
        and geo["coords"].get("longitude") is not None
    )
    if has_valid_gps:
        fe_lat = float(geo["coords"]["latitude"])
        fe_lon = float(geo["coords"]["longitude"])
    elif _av_check:
        if os.path.exists("ishan_logo.svg"):
            st.image("ishan_logo.svg", width=300)
        st.error("ðŸ“ **Location Turned OFF During Active Visit!**")
        st.warning(
            "You have an active visit in progress, and your phone GPS was turned OFF or blocked. Please turn ON Location / GPS and allow browser access to continue your visit."
        )
        if st.button("ðŸ”„ Retry Location Check", type="primary"):
            st.rerun()
        st.stop()

def scope_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or is_admin_or_gm:
        return df
    if is_tl_or_mgr:
        return df[df["Zone"].str.lower() == user_zone.lower()]
    return df[df["EmployeeID"] == emp_id]

if os.path.exists("ishan_logo.svg"):
    st.sidebar.image("ishan_logo.svg", width="stretch")

_initials = "".join([p[0].upper() for p in str(user.get("EngineerName", "U")).split()[:2]]) or "U"
_avatar_html = f'<div style="width:46px;height:46px;border-radius:50%;background:linear-gradient(135deg,#10b981,#0284c7);color:#ffffff;font-weight:700;font-size:16px;display:flex;align-items:center;justify-content:center;border:2px solid #34d399;flex-shrink:0;">{_initials}</div>'

if user.get("PhotoPath") and os.path.exists(user["PhotoPath"]):
    with open(user["PhotoPath"], "rb") as _pf:
        _b64_img = base64.b64encode(_pf.read()).decode("utf-8")
    _ext = os.path.splitext(user["PhotoPath"])[1].lower().lstrip(".") or "png"
    if _ext == "jpg":
        _ext = "jpeg"
    _avatar_html = f'<img src="data:image/{_ext};base64,{_b64_img}" style="width:46px;height:46px;border-radius:50%;object-fit:cover;border:2px solid #34d399;flex-shrink:0;" />'
elif user.get("PhotoBase64"):
    _avatar_html = f'<img src="{user["PhotoBase64"]}" style="width:46px;height:46px;border-radius:50%;object-fit:cover;border:2px solid #34d399;flex-shrink:0;" />'

st.sidebar.markdown(
    f'<div style="background-color:rgba(16,185,129,0.16);border:1px solid rgba(52,211,153,0.4);border-radius:10px;padding:12px;margin-bottom:10px;">'
    f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">{_avatar_html}'
    f'<div style="font-size:15px;font-weight:700;color:#ffffff;line-height:1.25;">{user["EngineerName"]}</div></div>'
    f'<div style="font-size:12px;color:#cbd5e1;line-height:1.6;">'
    f'ID: <code style="color:#6ee7b7;background:rgba(0,0,0,0.3);padding:1px 5px;border-radius:4px;">{emp_id}</code> | '
    f'Role: <code style="color:#6ee7b7;background:rgba(0,0,0,0.3);padding:1px 5px;border-radius:4px;">{role}</code><br>'
    f'Zone: <code style="color:#6ee7b7;background:rgba(0,0,0,0.3);padding:1px 5px;border-radius:4px;">{user_zone}</code>'
    f'</div></div>',
    unsafe_allow_html=True
)

tasks_all = sort_by_priority(pd.read_sql("SELECT * FROM AssignedTasks ORDER BY id DESC", conn))
scoped_tasks = scope_df(tasks_all)

if is_fe and ("android" in _ua_str) and not _is_native_apk:
    st.error("ðŸ“± **Android Field Engineers must use the official Ishan FE Android App (`IshanFE.apk`) for continuous work-time GPS tracking.**")
    if os.path.exists("assets/IshanFE.apk"):
        with open("assets/IshanFE.apk", "rb") as _af:
            st.download_button("ðŸ“¥ Download Official IshanFE.apk Now", data=_af.read(), file_name="IshanFE.apk", mime="application/vnd.android.package-archive", type="primary", use_container_width=True)
    st.info("After downloading: Install **IshanFE.apk** â†’ Set Location permission to **Allow all the time** â†’ Set Battery to **Unrestricted**.")
    st.stop()

if is_fe:
    pending_fe = scoped_tasks[scoped_tasks["TaskStatus"].isin(["Assigned", "In Progress", "Pending", "Pending (Rescheduled)"])] if not scoped_tasks.empty else pd.DataFrame()
    if not pending_fe.empty:
        urg_cnt = len(pending_fe[pending_fe["Priority"] == "Urgent"])
        st.sidebar.warning(f"ðŸ”” **{len(pending_fe)}** Active / Pending Task(s)" + (f" (**{urg_cnt} URGENT**)" if urg_cnt else ""))
else:
    if not scoped_tasks.empty:
        pend_c = len(scoped_tasks[scoped_tasks["TaskStatus"].isin(["Assigned", "Pending", "Pending (Rescheduled)"])])
        att_c = len(scoped_tasks[scoped_tasks["TaskStatus"] == "In Progress"])
        comp_c = len(scoped_tasks[scoped_tasks["TaskStatus"] == "Completed"])
        canc_c = len(scoped_tasks[scoped_tasks["TaskStatus"] == "Task Canceled"])
        st.sidebar.info(
            f"ðŸ”” **Task Alerts ({'All Zones' if is_admin_or_gm else user_zone})**\n\n"
            f"â€¢ Pending/Rescheduled: **{pend_c}**\n"
            f"â€¢ Attended/Active: **{att_c}**\n"
            f"â€¢ Completed: **{comp_c}**\n"
            f"â€¢ Canceled: **{canc_c}**"
        )

st.sidebar.divider()

if is_fe:
    menu = ["Punch In / Visit & Punch Out", "Apply Leave", "My Productivity & Canceled Logs", "Profile Photo & Password"]
elif is_tl_or_mgr:
    menu = ["Dashboard", "Live Map & GPS Tracking", "Assign Tasks & Notifications", "Productivity Details", "Canceled Plans Log", "Attendance, Hours & Leave", "Employee Details (Zone View)", "Profile Photo & Password"]
else:
    menu = ["Dashboard", "Live Map & GPS Tracking", "Assign Tasks & Notifications", "Productivity Details", "Canceled Plans Log", "Attendance, Hours & Leave", "Employee & Role Master", "Profile Photo & Password"]

if "nav_screen" not in st.session_state or st.session_state.nav_screen not in menu:
    st.session_state.nav_screen = menu[0]


for item in menu:
    btn_type = "primary" if st.session_state.nav_screen == item else "secondary"
    if st.sidebar.button(item, key=f"nav_{item}", width="stretch", type=btn_type):
        st.session_state.nav_screen = item
        st.session_state["_close_mobile_sidebar"] = True
        st.rerun()

st.sidebar.divider()
if st.sidebar.button("ðŸšª Logout", width="stretch"):
    st.session_state.user_email = ""
    st.session_state.nav_screen = None
    st.rerun()



# --- AUTO-CLOSE MOBILE SIDEBAR ON NAVIGATION ---
if _is_mobile_device and st.session_state.pop("_close_mobile_sidebar", False):
    import streamlit.components.v1 as _stc
    _stc.html('''
        <script>
        const btn = window.parent.document.querySelector('[data-testid="stSidebarCollapseButton"] button, [data-testid="baseButton-headerNoPadding"]');
        if (btn) { btn.click(); }
        </script>
    ''', height=0)

# --- ANDROID NATIVE BACKGROUND GPS BRIDGE ---
if is_fe:
    import streamlit.components.v1 as _apk_stc
    _apk_att = conn.execute("SELECT PunchInTime, PunchOutTime FROM DailyAttendance WHERE AttendanceDate = ? AND EmployeeID = ?", (ist_now().strftime("%Y-%m-%d"), emp_id)).fetchone()
    _is_shifted = bool(_apk_att and _apk_att["PunchInTime"] and not _apk_att["PunchOutTime"])
    _apk_stc.html(f'''
        <script>
        try {{
            const b = (window.parent && window.parent.AndroidBridge) ? window.parent.AndroidBridge : window.AndroidBridge;
            if (b) {{
                if ({str(_is_shifted).lower()}) {{
                    if (b.startTracking) b.startTracking("{emp_id}", "{user['EngineerName']}", "{user_zone}", "{user['City'] or ''}");
                    else if (b.startShift) b.startShift("{emp_id}", "{user['EngineerName']}", "{user_zone}", "{user['City'] or ''}");
                }} else {{
                    if (b.stopTracking) b.stopTracking();
                    else if (b.stopShift) b.stopShift();
                }}
            }}
        }} catch(e) {{}}
        </script>
    ''', height=0)

screen = st.session_state.nav_screen

if screen == "Dashboard":
    st.title(f"Dashboard â€” {'All 3 Zones' if is_admin_or_gm else user_zone + ' Zone'}")
    day_label = f"{today_str} (Sunday â€” Week Off / Extra Work Day)" if is_sunday else today_str
    st.caption(f"Date: **{day_label}** | Logged in as **{user['EngineerName']}** ({role})")

    fes = scope_df(pd.read_sql("SELECT * FROM EngineerMasters WHERE UserRole = 'Field Engineer' AND Active = 1", conn))
    att = scope_df(pd.read_sql("SELECT * FROM DailyAttendance WHERE AttendanceDate = ?", conn, params=(today_str,)))
    prod = scope_df(pd.read_sql("SELECT * FROM ProductivityTrackers WHERE VisitDate = ?", conn, params=(today_str,)))
    live = scope_df(pd.read_sql("SELECT * FROM EngineerLocations", conn))

    present_cnt = len(att[att["AttendanceStatus"].str.contains("Present", na=False)]) if not att.empty else 0
    off_or_leave_cnt = max(0, len(fes) - present_cnt)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Engineers", len(fes))
    c2.metric("Present Today", present_cnt)
    c3.metric("Week Off (Sunday)" if is_sunday else "On Leave / Not Punched", off_or_leave_cnt)
    c4.metric("Live GPS Active", len(live))
    c5.metric("Activities Today", len(prod))

    st.divider()
    if is_admin_or_gm and not fes.empty:
        st.subheader("Zone-Wise Field Engineer Summary")
        z_rows = []
        for z in ZONES:
            z_fe = fes[fes["Zone"] == z]
            z_att = att[(att["Zone"] == z) & (att["AttendanceStatus"].str.contains("Present", na=False))] if not att.empty else pd.DataFrame()
            z_live = live[live["Zone"] == z] if not live.empty else pd.DataFrame()
            z_prod = prod[prod["Zone"] == z] if not prod.empty else pd.DataFrame()
            z_rows.append({
                "Zone": z,
                "Total Engineers": len(z_fe),
                "Present": len(z_att),
                "Week Off" if is_sunday else "Leave / Not Punched In": max(0, len(z_fe) - len(z_att)),
                "Live Map Active": len(z_live),
                "Activities Logged Today": len(z_prod),
            })
        st.dataframe(pd.DataFrame(z_rows), width="stretch", hide_index=True)

    st.subheader("Recent Activities")
    all_prod = scope_df(pd.read_sql("SELECT * FROM ProductivityTrackers ORDER BY id DESC LIMIT 10", conn))
    if not all_prod.empty:
        st.dataframe(all_prod[["VisitDate", "EngineerName", "Zone", "CustomerName", "TicketNumber", "ServiceID", "ActivityType", "Status", "RescheduleDate"]], width="stretch", hide_index=True)
    else:
        st.info("No activities logged yet.")

elif screen == "Punch In / Visit & Punch Out":
    st.title(f"Field Engineer Portal â€” {user['EngineerName']}")
    active_visit = conn.execute("SELECT * FROM ActiveVisits WHERE EmployeeID = ?", (emp_id,)).fetchone()
    gps_badge = f"`{fe_lat:.5f}, {fe_lon:.5f}` (Active Visit Tracking ON)" if (active_visit and has_valid_gps and fe_lat is not None and fe_lon is not None) else ("Ready (Starts on Punch In)" if has_valid_gps else "OFF (Turn ON GPS to Start Visit)")
    st.caption(f"Zone: **{user_zone}** | City: **{user['City']}** | Date: **{today_str}** | GPS: {gps_badge}" + (" | **Sunday (Extra Work = Present)**" if is_sunday else ""))

    today_att = conn.execute("SELECT * FROM DailyAttendance WHERE AttendanceDate = ? AND EmployeeID = ?", (today_str, emp_id)).fetchone()

    now_ts = ist_now().strftime("%Y-%m-%d %H:%M:%S")
    now_time = ist_now().strftime("%I:%M:%S %p")

    if active_visit:
        conn.execute("INSERT OR REPLACE INTO EngineerLocations VALUES (?, ?, ?, ?, ?, ?, 'In Active Visit', ?)", (emp_id, user["EngineerName"], user_zone, user["City"], fe_lat, fe_lon, now_ts))
        conn.execute("INSERT INTO LocationHistory (EmployeeID, EngineerName, Zone, Latitude, Longitude, RecordedAt) VALUES (?, ?, ?, ?, ?, ?)", (emp_id, user["EngineerName"], user_zone, fe_lat, fe_lon, now_ts))
        conn.commit()

    present_in_label = "Present (Sunday Extra Work)" if is_sunday else "Present (Punched In)"
    present_out_label = "Present (Sunday Extra Work - Punched Out)" if is_sunday else "Present (Punched Out)"

    my_tasks = scoped_tasks[scoped_tasks["TaskStatus"].isin(["Assigned", "In Progress", "Pending", "Pending (Rescheduled)"])] if not scoped_tasks.empty else pd.DataFrame()
    my_tasks = sort_by_priority(my_tasks)
    has_assigned_tasks = not my_tasks.empty
    unlogged_tasks = my_tasks[my_tasks["TaskStatus"].isin(["Assigned", "In Progress"])] if has_assigned_tasks else pd.DataFrame()

    if today_att and today_att["PunchInTime"] and today_att["PunchInTime"] != "â€”":
        if today_att["PunchOutTime"]:
            st.info(f"Shift Completed Today | Punch In: **{today_att['PunchInTime']}** | Punch Out: **{today_att['PunchOutTime']}** | Working Hours: **{today_att['WorkingHours']}** (GPS Stopped)")
        else:
            col_s1, col_s2 = st.columns([3, 1])
            col_s1.success(f"Shift Active | First Punch In: **{today_att['PunchInTime']}** | Status: **{today_att['AttendanceStatus'] or present_in_label}** | GPS: **ON**")
            if col_s2.button("ðŸ”´ Punch Out (End Shift & Stop GPS)", type="primary", width="stretch"):
                if active_visit:
                    st.error("Complete, put Pending, Reschedule, or Cancel your current active visit before Punching Out.")
                elif not unlogged_tasks.empty:
                    st.error(f"You still have {len(unlogged_tasks)} unclosed task(s) for today. Complete them or log a Pending / Rescheduled reason & date before Punching Out.")
                else:
                    hrs_worked = calc_working_hours(today_att["PunchInTime"], now_time)
                    conn.execute("UPDATE DailyAttendance SET PunchOutTime = ?, WorkingHours = ?, AttendanceStatus = ? WHERE AttendanceDate = ? AND EmployeeID = ?", (now_time, hrs_worked, present_out_label, today_str, emp_id))
                    conn.execute("DELETE FROM ActiveVisits WHERE EmployeeID = ?", (emp_id,))
                    conn.execute("DELETE FROM EngineerLocations WHERE EmployeeID = ?", (emp_id,))
                    conn.commit()
                    st.success(f"Punched out at {now_time}. Working Hours: {hrs_worked}. Live GPS stopped.")
                    st.rerun()

    if has_assigned_tasks:
        st.subheader("ðŸ”” Your Assigned Tasks (Sorted by Priority: Urgent â†’ High â†’ Normal)")
        show_cols = [c for c in ["id", "Priority", "TaskStatus", "RescheduleDate", "CreatedDate", "AssignedByName", "ActivityType", "CustomerName", "TicketNumber", "ServiceID", "Address", "CustomerLatLong", "BTSEndLatLong", "StatusRemark"] if c in my_tasks.columns]
        st.dataframe(my_tasks[show_cols], width="stretch", hide_index=True)

    st.divider()

    if not active_visit:
        if has_assigned_tasks:
            urgent_unstarted = my_tasks[(my_tasks["Priority"] == "Urgent") & (my_tasks["TaskStatus"].isin(["Assigned", "Pending", "Pending (Rescheduled)"]))]
            selectable_tasks = urgent_unstarted if not urgent_unstarted.empty else my_tasks
            if not urgent_unstarted.empty:
                st.warning("ðŸš¨ **URGENT Task Assigned!** You must attend your **Urgent** priority task first before starting High or Normal tasks.")

            task_choices = {}
            for _, t in selectable_tasks.iterrows():
                task_choices[str(t["id"])] = f"[{t['Priority'].upper()}] Ticket: {t['TicketNumber']} | Service ID: {t['ServiceID'] or 'N/A'} â€” {t['CustomerName']} [{t['ActivityType']}] ({t['TaskStatus']})"
            picked_tid = st.selectbox("Select Assigned Task to Submit Productivity or Cancel *", list(task_choices.keys()), format_func=lambda k: task_choices[k])
        else:
            st.info("No tasks assigned to you right now â€” you can start a **PM Activity** visit below.")
            picked_tid = "0"

        if not has_valid_gps:
            st.error("ðŸ“ **Location is OFF!** Turn ON phone GPS and allow browser Location permission before starting a visit.")
            if st.button("ðŸ”„ Refresh GPS Status"):
                st.rerun()
        if st.button("ðŸŸ¢ Punch In & Start Activity", type="primary", disabled=(not has_valid_gps)):
            tid = int(picked_tid)
            conn.execute("INSERT OR REPLACE INTO ActiveVisits (EmployeeID, EngineerName, Zone, City, TaskID, PunchInTime, Latitude, Longitude, Status, CustomerReachedTime, TravelDuration, TravelKm) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Traveling', '', '', 0.0)", (emp_id, user["EngineerName"], user_zone, user["City"], tid, now_time, fe_lat, fe_lon))
            if not today_att or not today_att["PunchInTime"] or today_att["PunchInTime"] == "â€”":
                conn.execute("INSERT OR REPLACE INTO DailyAttendance VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, NULL)", (today_str, emp_id, user["EngineerName"], user_zone, user["City"], now_time, present_in_label))
            else:
                conn.execute("UPDATE DailyAttendance SET PunchOutTime = NULL, AttendanceStatus = ? WHERE AttendanceDate = ? AND EmployeeID = ?", (present_in_label, today_str, emp_id))
            conn.execute("INSERT OR REPLACE INTO EngineerLocations VALUES (?, ?, ?, ?, ?, ?, 'In Active Visit', ?)", (emp_id, user["EngineerName"], user_zone, user["City"], fe_lat, fe_lon, now_ts))
            conn.execute("INSERT INTO LocationHistory (EmployeeID, EngineerName, Zone, Latitude, Longitude, RecordedAt) VALUES (?, ?, ?, ?, ?, ?)", (emp_id, user["EngineerName"], user_zone, fe_lat, fe_lon, now_ts))
            if tid > 0:
                conn.execute("UPDATE AssignedTasks SET TaskStatus = 'In Progress', StatusRemark = 'Attended by FE', UpdatedAt = ? WHERE id = ?", (now_ts, tid))
            conn.commit()
            st.rerun()

    else:
        linked_task = conn.execute("SELECT * FROM AssignedTasks WHERE id = ?", (active_visit["TaskID"],)).fetchone() if active_visit["TaskID"] and int(active_visit["TaskID"]) > 0 else None
        is_assigned_mode = linked_task is not None

        if has_assigned_tasks and not is_assigned_mode:
            st.error("Task Assigned! Unassigned PM Activity submission is disabled while you have assigned tasks. Switch to your assigned task below to submit productivity or cancel it.")
            first_task = my_tasks.iloc[0]
            if st.button(f"Switch to Assigned Task #{first_task['id']} ({first_task['TicketNumber']})", type="primary"):
                tid = int(first_task["id"])
                conn.execute("UPDATE ActiveVisits SET TaskID = ? WHERE EmployeeID = ?", (tid, emp_id))
                conn.execute("UPDATE AssignedTasks SET TaskStatus = 'In Progress', StatusRemark = 'Attended by FE', UpdatedAt = ? WHERE id = ?", (now_ts, tid))
                conn.commit()
                st.rerun()
            st.stop()

        waiting_urgent = my_tasks[(my_tasks["Priority"] == "Urgent") & (my_tasks["id"] != (linked_task["id"] if is_assigned_mode else -1))] if has_assigned_tasks else pd.DataFrame()
        if not waiting_urgent.empty:
            st.error("ðŸš¨ **NEW URGENT TASK ASSIGNED!** Complete, put **Pending** (with reason), or **Reschedule** (with reason & date) your current visit below so you can attend the **Urgent** task immediately!")

        if is_assigned_mode:
            st.info(f"ðŸ”’ **Assigned Task #{linked_task['id']} [{linked_task['Priority']}] Loaded** (Ticket: **{linked_task['TicketNumber']}** | Service ID: **{linked_task['ServiceID']}**) â€” Only assigned task details are shown and locked.")
        else:
            st.info("ðŸ› ï¸ **Unassigned Mode â€” PM Activity**: No task assigned, so Activity Type is locked to **PM Activity**. Enter site details below.")

        _av_keys = list(active_visit.keys()) if hasattr(active_visit, "keys") else []
        _reached_time = (active_visit["CustomerReachedTime"] or "") if "CustomerReachedTime" in _av_keys else ""
        _travel_dur = (active_visit["TravelDuration"] or "") if "TravelDuration" in _av_keys else ""
        _travel_km = float(active_visit["TravelKm"] or 0.0) if "TravelKm" in _av_keys else 0.0

        if not _reached_time:
            st.warning(f"ðŸš— **In Transit to Customer Site** â€” Started at **{active_visit['PunchInTime']}** | Live GPS Tracking Active")
            if st.button("ðŸ“ Customer End Reached (Stop Travel & Unlock Productivity)", type="primary", width="stretch"):
                if not has_valid_gps or fe_lat is None or fe_lon is None:
                    st.error("ðŸ“ Phone GPS is OFF! Please enable Location before marking Customer End Reached.")
                else:
                    t_dur = calc_working_hours(active_visit["PunchInTime"], now_time)
                    start_ts_full = f"{today_str} {active_visit['PunchInTime']}"
                    hist_pts = conn.execute(
                        "SELECT Latitude, Longitude FROM LocationHistory WHERE EmployeeID = ? AND RecordedAt >= ? ORDER BY id ASC",
                        (emp_id, start_ts_full)
                    ).fetchall()
                    _s_lat = active_visit["Latitude"] if "Latitude" in _av_keys else (active_visit["StartLat"] if "StartLat" in _av_keys else fe_lat); _s_lon = active_visit["Longitude"] if "Longitude" in _av_keys else (active_visit["StartLon"] if "StartLon" in _av_keys else fe_lon); pts = [(_s_lat, _s_lon)] + [(r[0], r[1]) for r in hist_pts] + [(fe_lat, fe_lon)]
                    total_km = 0.0
                    for i in range(1, len(pts)):
                        try:
                            total_km += _haversine_km(pts[i-1][0], pts[i-1][1], pts[i][0], pts[i][1])
                        except Exception:
                            pass
                    total_km = round(total_km, 2)
                    conn.execute(
                        "UPDATE ActiveVisits SET Status = 'On Site', CustomerReachedTime = ?, TravelDuration = ?, TravelKm = ? WHERE EmployeeID = ?",
                        (now_time, t_dur, total_km, emp_id)
                    )
                    conn.execute("INSERT OR REPLACE INTO EngineerLocations VALUES (?, ?, ?, ?, ?, ?, 'Reached Customer End (On Site)', ?)", (emp_id, user["EngineerName"], user_zone, user["City"], fe_lat, fe_lon, now_ts))
                    conn.commit()
                    st.success(f"Customer End Reached at {now_time}! Travel Time: {t_dur} | Distance: {total_km} km")
                    st.rerun()

            st.info("â„¹ï¸ **Productivity submission form is locked until you click `Customer End Reached` above.**")
            st.stop()

        st.success(f"âœ… **On-Site at Customer End** | Travel Start: **{active_visit['PunchInTime']}** â†’ Reached: **{_reached_time}** | Travel Time: **{_travel_dur}** | Distance: **{_travel_km} km**")

        t_done, t_cancel = st.tabs([
            "? Submit Assigned Task Productivity" if is_assigned_mode else "? Submit Activity (Completed / Pending / Rescheduled)",
            "? Cancel Assigned Task" if is_assigned_mode else "? Cancel Plan (Mandatory Reason)"
        ])

        with t_done:
            outcome = st.selectbox("Activity Outcome *", ["Completed", "Pending", "Rescheduled"], key=f"fe_outcome_{active_visit['TaskID']}")
            with st.form("submit_activity_form", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    if is_assigned_mode:
                        def_idx = ACTIVITY_OPTIONS.index(linked_task["ActivityType"]) if linked_task["ActivityType"] in ACTIVITY_OPTIONS else 0
                    else:
                        def_idx = ACTIVITY_OPTIONS.index("PM Activity")
                    act_type = st.selectbox("Activity Type *", ACTIVITY_OPTIONS, index=def_idx, disabled=True)
                    cust_name = st.text_input("Customer Name *", value=(linked_task["CustomerName"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)
                    ticket_no = st.text_input("Ticket Number *", value=(linked_task["TicketNumber"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)
                    srv_id = st.text_input("Service ID *", value=(linked_task["ServiceID"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)
                with c2:
                    city_val = st.text_input("City *", value=((linked_task["City"] or user["City"]) if is_assigned_mode else (user["City"] or "")), disabled=is_assigned_mode)
                    addr_val = st.text_input("Site / Customer Address *", value=(linked_task["Address"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)
                    cust_ll = st.text_input("Customer End Lat/Long *", value=(linked_task["CustomerLatLong"] or "") if is_assigned_mode else f"{fe_lat:.5f}, {fe_lon:.5f}", disabled=is_assigned_mode)
                    bts_ll = st.text_input("BTS End Lat/Long *", value=(linked_task["BTSEndLatLong"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)

                resched_date = None
                if outcome in ["Pending", "Rescheduled"]:
                    resched_date = st.date_input("Rescheduled / Next Planned Date *", value=now_dt.date() + timedelta(days=1))

                work_notes = st.text_area("Work Done / Pending Reason / Reschedule Reason (Mandatory) *")
                photo = st.file_uploader("Upload Site Photo (Mandatory) *", type=["png", "jpg", "jpeg"])

                if st.form_submit_button("Save Activity & Ready for Next", type="primary"):
                    final_act = linked_task["ActivityType"] if is_assigned_mode else "PM Activity"
                    final_cust = (linked_task["CustomerName"] or "") if is_assigned_mode else cust_name.strip()
                    final_tkt = (linked_task["TicketNumber"] or "") if is_assigned_mode else ticket_no.strip()
                    final_srv = (linked_task["ServiceID"] or "") if is_assigned_mode else srv_id.strip()
                    final_city = (linked_task["City"] or user["City"] or "") if is_assigned_mode else city_val.strip()
                    final_addr = (linked_task["Address"] or "") if is_assigned_mode else addr_val.strip()
                    final_cll = (linked_task["CustomerLatLong"] or "") if is_assigned_mode else cust_ll.strip()
                    final_bll = (linked_task["BTSEndLatLong"] or "") if is_assigned_mode else bts_ll.strip()
                    r_date_str = resched_date.strftime("%Y-%m-%d") if (outcome in ["Pending", "Rescheduled"] and resched_date) else ""

                    if not final_cust or not final_tkt or not work_notes.strip():
                        st.error("Customer Name, Ticket Number, and Work Done / Pending / Reschedule Reason are required.")
                    elif photo is None:
                        st.error("ðŸ“¸ Site Photo is mandatory! Please upload a photo before saving.")
                    else:
                        photo_path = os.path.join(UPLOAD_DIR, f"{ist_now().strftime('%Y%m%d_%H%M%S')}_{photo.name}")
                        _site_bytes = bytes(photo.getbuffer())
                        with open(photo_path, "wb") as f:
                            f.write(_site_bytes)
                        _site_ext = os.path.splitext(photo.name)[1].lower().lstrip(".") or "jpeg"
                        if _site_ext == "jpg":
                            _site_ext = "jpeg"
                        _site_b64 = f"data:image/{_site_ext};base64," + base64.b64encode(_site_bytes).decode("utf-8")

                        work_dur_str = calc_working_hours(_reached_time, now_time) if _reached_time else calc_working_hours(active_visit["PunchInTime"], now_time)
                        _team_members_str = f"{user['EngineerName']} ({emp_id})"
                        if is_assigned_mode and linked_task is not None:
                            _rem_raw = str(linked_task["StatusRemark"] or "")
                            if "Joint Task (" in _rem_raw:
                                _team_members_str = _rem_raw.split("Joint Task (", 1)[1].rstrip(")")
                            else:
                                _co_rows = conn.execute("SELECT EngineerName, EmployeeID FROM AssignedTasks WHERE TicketNumber = ? AND CreatedDate = ?", (final_tkt, linked_task["CreatedDate"])).fetchall()
                                if len(_co_rows) > 1:
                                    _team_members_str = ", ".join([f"{r[0]} ({r[1]})" for r in _co_rows])

                        conn.execute("""
                            INSERT INTO ProductivityTrackers
                            (VisitDate, EngineerName, EmployeeID, Zone, City, ActivityType, CustomerName,
                             TicketNumber, ServiceID, Address, CustomerLatLong, BTSEndLatLong, WorkDone, Status, RescheduleDate, Latitude, Longitude, PhotoURL, PhotoBase64, VisitStartTime, CustomerReachedTime, TravelDuration, TravelKm, VisitEndTime, WorkDuration, TeamMembers)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (today_str, user["EngineerName"], emp_id, user_zone, final_city, final_act, final_cust, final_tkt, final_srv, final_addr, final_cll, final_bll, work_notes.strip(), outcome, r_date_str, fe_lat, fe_lon, photo_path, _site_b64, active_visit["PunchInTime"], _reached_time, _travel_dur, _travel_km, now_time, work_dur_str, _team_members_str))

                        if is_assigned_mode:
                            if outcome == "Completed":
                                conn.execute("UPDATE AssignedTasks SET TaskStatus = 'Completed', RescheduleDate = '', StatusRemark = ?, UpdatedAt = ? WHERE id = ?", (work_notes.strip(), now_ts, linked_task["id"]))
                            elif outcome == "Pending":
                                conn.execute("UPDATE AssignedTasks SET TaskStatus = 'Pending', RescheduleDate = ?, StatusRemark = ?, UpdatedAt = ? WHERE id = ?", (r_date_str, f"Pending (Next: {r_date_str}): {work_notes.strip()}", now_ts, linked_task["id"]))
                            else:
                                conn.execute("UPDATE AssignedTasks SET TaskStatus = 'Pending (Rescheduled)', RescheduleDate = ?, StatusRemark = ?, UpdatedAt = ? WHERE id = ?", (r_date_str, f"Rescheduled to {r_date_str}: {work_notes.strip()}", now_ts, linked_task["id"]))

                        conn.execute("DELETE FROM ActiveVisits WHERE EmployeeID = ?", (emp_id,))
                        conn.execute("INSERT OR REPLACE INTO EngineerLocations VALUES (?, ?, ?, ?, ?, ?, 'Available (Between Tasks)', ?)", (emp_id, user["EngineerName"], user_zone, final_city, fe_lat, fe_lon, now_ts))
                        conn.commit()
                        st.success(f"Saved as {outcome}! Ready for your next task or Punch Out.")
                        st.rerun()

        with t_cancel:
            with st.form("cancel_activity_form"):
                c_cust = st.text_input("Customer Name", value=(linked_task["CustomerName"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)
                c_ticket = st.text_input("Ticket Number", value=(linked_task["TicketNumber"] or "") if is_assigned_mode else "", disabled=is_assigned_mode)
                c_reason = st.text_area("Why is this plan canceled? (Mandatory) *")

                if st.form_submit_button("Confirm Cancel Plan", type="primary"):
                    if not c_reason.strip():
                        st.error("Cancellation reason is mandatory.")
                    else:
                        tid = int(active_visit["TaskID"]) if active_visit["TaskID"] else 0
                        fin_c_cust = (linked_task["CustomerName"] or "") if is_assigned_mode else c_cust.strip()
                        fin_c_tkt = (linked_task["TicketNumber"] or "") if is_assigned_mode else c_ticket.strip()
                        conn.execute("""
                            INSERT INTO CanceledPlans
                            (CancelDate, CancelTime, EmployeeID, EngineerName, Zone, City, TaskID, CustomerName, TicketNumber, CancelReason, Latitude, Longitude)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (today_str, now_time, emp_id, user["EngineerName"], user_zone, user["City"] or "", tid, fin_c_cust, fin_c_tkt, c_reason.strip(), fe_lat, fe_lon))

                        if tid > 0:
                            conn.execute("UPDATE AssignedTasks SET TaskStatus = 'Task Canceled', StatusRemark = ?, UpdatedAt = ? WHERE id = ?", (f"Canceled: {c_reason.strip()}", now_ts, tid))

                        conn.execute("DELETE FROM ActiveVisits WHERE EmployeeID = ?", (emp_id,))
                        conn.execute("INSERT OR REPLACE INTO EngineerLocations VALUES (?, ?, ?, ?, ?, ?, 'Available (Task Canceled)', ?)", (emp_id, user["EngineerName"], user_zone, user["City"] or "", fe_lat, fe_lon, now_ts))
                        conn.commit()
                        if tid > 0:
                            from whatsapp_cloud_api import notify_assigner_whatsapp
                            notify_assigner_whatsapp(conn, tid, emp_id, user["EngineerName"], fin_c_cust, fin_c_tkt, c_reason.strip())
                        st.success("Task marked as Canceled. You can now start another activity.")
                        st.rerun()

elif screen == "Apply Leave":
    st.title("Apply Leave")
    with st.form("fe_leave_form"):
        l_date = st.date_input("Leave Date", value=ist_now().date())
        l_type = st.selectbox("Leave Type *", ["Personal Leave", "Medical Leave", "Casual / Other Leave"])
        l_reason = st.text_area("Leave Reason *")
        if st.form_submit_button("Submit Leave Request", type="primary"):
            if not l_reason.strip():
                st.error("Please enter a leave reason.")
            else:
                d_str = l_date.strftime("%Y-%m-%d")
                conn.execute("INSERT OR REPLACE INTO DailyAttendance VALUES (?, ?, ?, ?, ?, 'â€”', 'â€”', '0h 0m', ?, ?, ?)", (d_str, emp_id, user["EngineerName"], user_zone, user["City"] or "", f"On Leave ({l_type})", l_type, l_reason.strip()))
                conn.commit()
                st.success(f"{l_type} recorded for {d_str}.")

    my_leaves = pd.read_sql("SELECT AttendanceDate, AttendanceStatus, LeaveType, LeaveReason FROM DailyAttendance WHERE EmployeeID = ? ORDER BY AttendanceDate DESC", conn, params=(emp_id,))
    if not my_leaves.empty:
        st.subheader("My Attendance & Leave History")
        st.dataframe(my_leaves, width="stretch", hide_index=True)

elif screen == "My Productivity & Canceled Logs":
    st.title("My Productivity & Canceled Plans")
    my_prod = scope_df(pd.read_sql("SELECT * FROM ProductivityTrackers ORDER BY id DESC", conn))
    my_canc = scope_df(pd.read_sql("SELECT * FROM CanceledPlans ORDER BY id DESC", conn))

    fe_prod_view = my_prod.drop(columns=["PhotoURL", "PhotoBase64"], errors="ignore")
    st.subheader("Productivity Records")
    st.dataframe(fe_prod_view, width="stretch", hide_index=True)
    _fe_dc1, _fe_dc2 = st.columns(2)
    with _fe_dc1:
        st.download_button("ðŸ“¥ Download Excel (.xlsx)", to_excel_bytes(fe_prod_view, "MyProductivity"), f"Productivity_{emp_id}_{today_str}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_fe_prod_xlsx")
    with _fe_dc2:
        st.download_button("ðŸ“„ Download CSV (.csv)", fe_prod_view.to_csv(index=False).encode("utf-8-sig"), f"Productivity_{emp_id}_{today_str}.csv", mime="text/csv", use_container_width=True, key="dl_fe_prod_csv")

    st.subheader("Canceled Plans")
    st.dataframe(my_canc, width="stretch", hide_index=True)

elif screen == "Live Map & GPS Tracking":
    st.title("Live Field Engineer Map & GPS Tracking")
    st_autorefresh(interval=60000, key="map_auto_refresh")

    try:
        from turso_bridge import turso_pipeline as _tp_map, _parse_cell as _pc_map
        _m_res = _tp_map(["SELECT EmployeeID, EngineerName, Zone, City, Latitude, Longitude, VisitStatus, LastUpdated FROM EngineerLocations;"])
        if _m_res:
            _m_rows = _m_res["results"][0]["response"]["result"]["rows"]
            _raw_loc = pd.DataFrame([[_pc_map(c) for c in r] for r in _m_rows], columns=["EmployeeID", "EngineerName", "Zone", "City", "Latitude", "Longitude", "VisitStatus", "LastUpdated"])
        else:
            _raw_loc = pd.read_sql("SELECT * FROM EngineerLocations", conn)
    except Exception:
        _raw_loc = pd.read_sql("SELECT * FROM EngineerLocations", conn)
    # 1. Auto-delete stale live pins from previous days (older than today) in both Turso & local SQLite
    _today_prefix = ist_now().strftime("%Y-%m-%d")
    try:
        conn.execute("DELETE FROM EngineerLocations WHERE LastUpdated IS NULL OR SUBSTR(TRIM(LastUpdated), 1, 10) < ?", (_today_prefix,))
        conn.execute("DELETE FROM ActiveVisits WHERE EmployeeID NOT IN (SELECT EmployeeID FROM DailyAttendance WHERE AttendanceDate = ? AND PunchOutTime IS NULL)", (_today_prefix,))
        conn.commit()
    except Exception:
        pass

    # 2. Show only today's live active engineers on the Live Map
    if not _raw_loc.empty and "LastUpdated" in _raw_loc.columns:
        _raw_loc = _raw_loc[_raw_loc["LastUpdated"].astype(str).str.slice(0, 10) == _today_prefix].copy()

    loc_df = scope_df(_raw_loc)
    if is_admin_or_gm and not loc_df.empty:
        z_pick = st.multiselect("Filter Zones", ZONES, default=ZONES)
        loc_df = loc_df[loc_df["Zone"].isin(z_pick)]

    if not loc_df.empty:
        @st.cache_data(ttl=3600, show_spinner=False)
        def _rev_geo_street(lat_r, lon_r):
            try:
                import requests as _rq
                r = _rq.get(
                    "https://openstreetmap.org",
                    params={"format": "jsonv2", "lat": lat_r, "lon": lon_r, "zoom": 17},
                    headers={"User-Agent": "IshanFEPortal/1.0"},
                    timeout=3
                )
                if r.status_code == 200:
                    data = r.json()
                    addr = data.get("address", {})
                    road = addr.get("road") or addr.get("suburb") or addr.get("neighbourhood") or addr.get("village") or addr.get("town") or ""
                    city_p = addr.get("city") or addr.get("state_district") or ""
                    if road and city_p and road.lower() != city_p.lower():
                        return f"{road}, {city_p}"
                    return road or data.get("display_name", "")[:60]
            except Exception:
                pass
            return ""

        _city_fallback = {
            "bengaluru": (12.9716, 77.5946), "bangalore": (12.9716, 77.5946),
            "haveri": (14.7951, 75.3991), "hubli": (15.3647, 75.1240), "mysuru": (12.2958, 76.6394),
            "mangaluru": (12.9141, 74.8560), "belagavi": (15.8497, 74.4977),
            "hyderabad": (17.3850, 78.4867), "vijayawada": (16.5062, 80.6480), "visakhapatnam": (17.6868, 83.2185),
            "chennai": (13.0827, 80.2707), "coimbatore": (11.0168, 76.9558), "kochi": (9.9312, 76.2673)
        }
        _zone_fallback = {"Karnataka": (13.5, 76.5), "AP/Telangana": (16.8, 79.5), "TN/Kerala": (11.1, 78.2)}

        _plot_lats, _plot_lons, _gps_notes, _streets = [], [], [], []
        for _, _r in loc_df.iterrows():
            _la, _lo = _r.get("Latitude"), _r.get("Longitude")
            _ct = str(_r.get("City") or "").strip().lower()
            _zn = str(_r.get("Zone") or "").strip()
            if pd.notna(_la) and pd.notna(_lo) and _la is not None and _lo is not None:
                _pla, _plo = float(_la), float(_lo)
                _gps_notes.append("Live GPS")
                _st_name = _rev_geo_street(round(_pla, 4), round(_plo, 4)) or str(_r.get("City") or _zn)
            else:
                _pla, _plo = _city_fallback.get(_ct, _zone_fallback.get(_zn, (13.5, 77.5)))
                _gps_notes.append("City Approx (GPS Off)")
                _st_name = f"{_r.get('City') or _zn} (GPS Off)"
            _plot_lats.append(_pla)
            _plot_lons.append(_plo)
            _streets.append(_st_name)

        # Detect engineers with GPS OFF or stale > 5 mins during active shift
        _gps_off_names = []
        _now_ist_dt = ist_now().replace(tzinfo=None)
        for _idx, _r in loc_df.iterrows():
            _la = _r.get("Latitude")
            _lu_str = str(_r.get("LastUpdated") or "").strip()
            _is_stale = False
            try:
                if _lu_str:
                    _lu_dt = datetime.strptime(_lu_str[:19], "%Y-%m-%d %H:%M:%S")
                    if (_now_ist_dt - _lu_dt).total_seconds() > 300:
                        _is_stale = True
            except Exception:
                pass
            if _la is None or pd.isna(_la) or _is_stale:
                _gps_off_names.append(f"{_r.get('EngineerName')} ({_r.get('EmployeeID')}) - {_r.get('City')}")
                loc_df.at[_idx, "VisitStatus"] = "âš ï¸ GPS OFF / No Signal"

        if _gps_off_names:
            st.error("ðŸš¨ **GPS OFF / SIGNAL LOST ALERT:** " + " | ".join(_gps_off_names))
            # Auto-dispatch WhatsApp warning to Engineer + Zone TL/Manager (max once per 30 mins per FE)
            conn.execute("CREATE TABLE IF NOT EXISTS AppSettings (SettingKey TEXT PRIMARY KEY, SettingValue TEXT)")
            _wa_sent_any = False
            for _idx, _r in loc_df.iterrows():
                if str(_r.get("VisitStatus") or "").startswith("âš ï¸ GPS OFF"):
                    _fe_id_a = str(_r.get("EmployeeID") or "").strip()
                    _fe_nm_a = str(_r.get("EngineerName") or "").strip()
                    _fe_zn_a = str(_r.get("Zone") or "").strip()
                    _fe_ct_a = str(_r.get("City") or "").strip()
                    _akey = f"GPS_ALERT_{_fe_id_a}"
                    if "_gps_alert_cache" not in st.session_state:
                        st.session_state["_gps_alert_cache"] = {}
                    _can_alert = True
                    _mem_ts = st.session_state["_gps_alert_cache"].get(_akey)
                    if _mem_ts and (_now_ist_dt - _mem_ts).total_seconds() < 3600:
                        _can_alert = False
                    if _can_alert:
                        try:
                            from turso_bridge import turso_pipeline as _tp_al, _parse_cell as _pc_al
                            _ares = _tp_al([("SELECT SettingValue FROM AppSettings WHERE SettingKey = ? LIMIT 1;", [_akey])])
                            _arows = _ares["results"][0]["response"]["result"]["rows"] if _ares else []
                            if _arows and _arows[0][0].get("value"):
                                _last_a = datetime.strptime(str(_arows[0][0]["value"])[:19], "%Y-%m-%d %H:%M:%S")
                                if (_now_ist_dt - _last_a).total_seconds() < 3600:
                                    _can_alert = False
                        except Exception:
                            pass
                    if _can_alert and _fe_id_a:
                        st.session_state["_gps_alert_cache"][_akey] = _now_ist_dt
                        try:
                            from turso_bridge import turso_pipeline as _tp_alw
                            _tp_alw([
                                "CREATE TABLE IF NOT EXISTS AppSettings (SettingKey TEXT PRIMARY KEY, SettingValue TEXT);",
                                ("INSERT OR REPLACE INTO AppSettings (SettingKey, SettingValue) VALUES (?, ?);", [_akey, _now_ist_dt.strftime("%Y-%m-%d %H:%M:%S")])
                            ])
                        except Exception:
                            pass
                        _wa_sent_any = True
                        from whatsapp_cloud_api import dispatch_fe_whatsapp
                        # 1. Warn the Field Engineer
                        dispatch_fe_whatsapp(
                            _fe_id_a,
                            "GPS / LOCATION TURNED OFF",
                            f"Hi {_fe_nm_a}, your duty GPS signal has been OFF for over 5 minutes.\nPlease turn ON your phone Location and keep the Ishan FE app active immediately."
                        )
                        # 2. Notify Zone TL / Manager(s) with a saved mobile number
                        _mgrs = conn.execute(
                            "SELECT EmployeeID FROM EngineerMasters WHERE Active = 1 AND UserRole IN ('TL', 'Manager') AND (Zone = ? OR Zone = 'All') AND MobileNumber IS NOT NULL AND TRIM(MobileNumber) != ''",
                            (_fe_zn_a,)
                        ).fetchall()
                        for _m in _mgrs:
                            dispatch_fe_whatsapp(
                                str(_m[0]).strip(),
                                "FE GPS OFF ALERT",
                                f"Engineer: {_fe_nm_a} ({_fe_id_a})\nZone / City: {_fe_zn_a} â€” {_fe_ct_a}\nStatus: GPS turned OFF or signal lost for >5 mins during active shift."
                            )
            if _wa_sent_any:
                conn.commit()

        loc_df["PlotLat"] = _plot_lats
        loc_df["PlotLon"] = _plot_lons
        loc_df["GPSMode"] = _gps_notes
        loc_df["StreetLocation"] = _streets

        color_map = dict(Karnataka=(220, 38, 38, 240), **{"AP/Telangana": (2, 132, 199, 240), "TN/Kerala": (5, 150, 105, 240)})
        loc_df["color"] = loc_df["Zone"].map(lambda z: list(color_map.get(z, (217, 119, 6, 240))))
        loc_df["label"] = loc_df["EngineerName"] + " (" + loc_df["EmployeeID"] + ")"

        _zoom_lvl = 11 if len(loc_df) == 1 else 6.2
        view = pdk.ViewState(latitude=float(loc_df["PlotLat"].mean()), longitude=float(loc_df["PlotLon"].mean()), zoom=_zoom_lvl)
        osm_tiles = pdk.Layer(
            "TileLayer",
            data="https://openstreetmap.org{z}/{x}/{y}.png",
            min_zoom=0,
            max_zoom=19,
            tile_size=256,
        )
        pins = pdk.Layer("ScatterplotLayer", data=loc_df, get_position="[PlotLon, PlotLat]", get_fill_color="color", get_line_color=[255, 255, 255], line_width_min_pixels=2, stroked=True, get_radius=120, radius_min_pixels=8, radius_max_pixels=14, pickable=True)
        labels = pdk.Layer("TextLayer", data=loc_df, get_position="[PlotLon, PlotLat]", get_text="label", get_size=13, get_color=[15, 23, 42], get_background_color=[255, 255, 255, 220], background=True, get_pixel_offset=[0, -20])

        st.pydeck_chart(pdk.Deck(
            map_style=None,
            layers=[osm_tiles, pins, labels],
            initial_view_state=view,
            tooltip={"text": "{EngineerName} ({EmployeeID})\nZone: {Zone} | City: {City}\nStreet / Area: {StreetLocation}\nStatus: {VisitStatus} ({GPSMode})\nLat: {PlotLat}, Lon: {PlotLon}\nUpdated: {LastUpdated}"},
        ))
        st.dataframe(loc_df.drop(columns=["color", "label", "PlotLat", "PlotLon"], errors="ignore"), width="stretch", hide_index=True)
    else:
        st.info("No active Field Engineers currently punched in (GPS stops automatically upon Punch Out).")

elif screen == "Assign Tasks & Notifications":
    st.title("Assign Field Tasks & Live Status Sheet")
    if "last_wa_status" in st.session_state:
        _wa_ok, _wa_msg = st.session_state.pop("last_wa_status")
        if _wa_ok:
            st.success(f"âœ… {_wa_msg}")
        else:
            st.error(f"âŒ WhatsApp Not Sent: {_wa_msg}")
    all_fes = pd.read_sql("SELECT * FROM EngineerMasters WHERE UserRole = 'Field Engineer' AND Active = 1", conn)
    scoped_fes = scope_df(all_fes)

    with st.expander("âž• Assign New Task to Field Engineer", expanded=True):
        if scoped_fes.empty:
            st.warning("No active Field Engineers in your zone.")
        else:
            with st.form("assign_form", clear_on_submit=True):
                fe_map = {f"{r['EngineerName']} ({r['EmployeeID']}) â€” {r['Zone']} / {r['City']}": r for _, r in scoped_fes.iterrows()}
                picked_fe_labels = st.multiselect("Field Engineers (Select 1 or More) *", list(fe_map.keys()))
                c1, c2 = st.columns(2)
                with c1:
                    t_act = st.selectbox("Activity Type *", ACTIVITY_OPTIONS)
                    t_cust = st.text_input("Customer Name *")
                    t_ticket = st.text_input("Ticket Number *")
                    t_srv = st.text_input("Service ID *")
                with c2:
                    t_addr = st.text_input("Site / Customer Address *")
                    t_cll = st.text_input("Customer End Lat/Long *", placeholder="e.g., 12.9716, 77.5946")
                    t_bll = st.text_input("BTS End Lat/Long *", placeholder="e.g., 12.9352, 77.6245")
                    t_prio = st.selectbox("Priority (Urgent Attended First) *", ["Urgent", "High", "Normal"])

                sd1, sd2 = st.columns(2)
                with sd1:
                    t_sdate = st.date_input("Scheduled Date *", value=ist_now().date())
                with sd2:
                    t_stime = st.time_input("Scheduled Time *", value=(ist_now() + timedelta(hours=2)).time())

                if st.form_submit_button("Assign Task & Send Mobile Alert", type="primary"):
                    if not picked_fe_labels:
                        st.error("Please select at least one Field Engineer.")
                    elif not t_cust.strip() or not t_ticket.strip() or not t_srv.strip():
                        st.error("Customer Name, Ticket Number, and Service ID are required.")
                    else:
                        now_ts = ist_now().strftime("%Y-%m-%d %H:%M:%S")
                        sched_dt_str = f"{t_sdate.strftime('%Y-%m-%d')} {t_stime.strftime('%H:%M')}"
                        sel_fes_list = [fe_map[lbl] for lbl in picked_fe_labels]
                        all_names = ", ".join([f"{x['EngineerName']} ({x['EmployeeID']})" for x in sel_fes_list])
                        team_note = f"Joint Task ({all_names})" if len(sel_fes_list) > 1 else "Pending with FE"

                        for sel_fe in sel_fes_list:
                            conn.execute("""
                                INSERT INTO AssignedTasks
                                (CreatedDate, CreatedTime, AssignedByEmail, AssignedByName, AssignedByRole,
                                 EmployeeID, EngineerName, Zone, City, ActivityType, CustomerName, TicketNumber, ServiceID, Address, CustomerLatLong, BTSEndLatLong, Priority, TaskStatus, RescheduleDate, StatusRemark, UpdatedAt, ReminderSent)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Assigned', ?, ?, ?, 0)
                            """, (today_str, ist_now().strftime("%I:%M:%S %p"), user["EmailID"], user["EngineerName"], role, sel_fe["EmployeeID"], sel_fe["EngineerName"], sel_fe["Zone"], sel_fe["City"] or "", t_act, t_cust.strip(), t_ticket.strip(), t_srv.strip(), t_addr.strip(), t_cll.strip(), t_bll.strip(), t_prio, sched_dt_str, team_note, now_ts))
                            alert_msg = f"New {t_prio} Task Assigned\nCustomer: {t_cust.strip()}\nTicket: {t_ticket.strip()}\nService ID: {t_srv.strip()}\nActivity: {t_act}\nScheduled: {sched_dt_str}\nCombined Working Team ({len(sel_fes_list)}): {all_names}\nAddress: {t_addr.strip()}\nCustomer Lat/Long: {t_cll.strip() or 'N/A'}\nBTS End Lat/Long: {t_bll.strip() or 'N/A'}"
                            send_fe_mobile_alert(sel_fe["EmployeeID"], f"New Task: {t_cust.strip()} ({t_ticket.strip()})", alert_msg, priority="urgent" if t_prio == "Urgent" else "high")

                        conn.commit()
                        st.success(f"Task ({t_prio}) assigned to {len(sel_fes_list)} engineer(s): {all_names} & mobile alerts sent!")
                        st.rerun()

    check_1hr_task_reminders(conn)
    t_df = sort_by_priority(scope_df(pd.read_sql("SELECT * FROM AssignedTasks ORDER BY id DESC", conn)))
    active_tasks_df = t_df[t_df["TaskStatus"].isin(["Assigned", "Rescheduled"])] if not t_df.empty else pd.DataFrame()
    if not active_tasks_df.empty:
        with st.expander("ðŸ”„ Cancel or Reschedule Assigned Task", expanded=True):
            task_opts = {f"#{r['id']} | {r['EngineerName']} ({r['EmployeeID']}) â€” {r['CustomerName']} [{r['TicketNumber']}] ({r['TaskStatus']} | {r['RescheduleDate']})": r for _, r in active_tasks_df.iterrows()}
            sel_t = task_opts[st.selectbox("Select Task", list(task_opts.keys()), key="mod_t_pick")]
            act_choice = st.selectbox("Action *", ["Select Action...", "Cancel Task", "Reschedule Task"], key="mod_t_act")
            if act_choice == "Cancel Task":
                c_rem = st.text_input("Cancellation Reason *", key="mod_c_rem")
                if st.button("Confirm Cancel & Notify FE", type="primary", key="mod_c_btn"):
                    if not c_rem.strip():
                        st.error("Please enter a cancellation reason.")
                    else:
                        conn.execute("UPDATE AssignedTasks SET TaskStatus='Cancelled', StatusRemark=?, UpdatedAt=? WHERE id=?", (f"Cancelled: {c_rem.strip()}", ist_now().strftime("%Y-%m-%d %H:%M:%S"), int(sel_t["id"])))
                        conn.commit()
                        send_fe_mobile_alert(sel_t["EmployeeID"], f"Task Cancelled: {sel_t['CustomerName']}", f"Task #{sel_t['id']} ({sel_t['TicketNumber']}) CANCELLED.\nReason: {c_rem.strip()}", priority="high")
                        st.warning("Task cancelled & mobile alert sent!")
                        st.rerun()
            elif act_choice == "Reschedule Task":
                rc1, rc2 = st.columns(2)
                with rc1:
                    nr_date = st.date_input("New Date *", value=ist_now().date(), key="mod_r_d")
                with rc2:
                    nr_time = st.time_input("New Time *", value=(ist_now() + timedelta(hours=2)).time(), key="mod_r_t")
                r_rem = st.text_input("Reschedule Note *", key="mod_r_rem")
                if st.button("Confirm Reschedule & Set 1-Hr Reminder", type="primary", key="mod_r_btn"):
                    new_s = f"{nr_date.strftime('%Y-%m-%d')} {nr_time.strftime('%H:%M')}"
                    conn.execute("UPDATE AssignedTasks SET TaskStatus='Rescheduled', RescheduleDate=?, StatusRemark=?, UpdatedAt=?, ReminderSent=0 WHERE id=?", (new_s, f"Rescheduled to {new_s}: {r_rem.strip()}", ist_now().strftime("%Y-%m-%d %H:%M:%S"), int(sel_t["id"])))
                    conn.commit()
                    send_fe_mobile_alert(sel_t["EmployeeID"], f"Rescheduled: {sel_t['CustomerName']} -> {new_s}", f"Task #{sel_t['id']} ({sel_t['TicketNumber']}) rescheduled to {new_s}.\nNote: {r_rem.strip()}\n(1-hr reminder set)", priority="high")
                    st.success(f"Rescheduled to {new_s} & 1-hr reminder armed!")
                    st.rerun()
    if not t_df.empty:
        st.dataframe(t_df, width="stretch", hide_index=True)
        st.download_button("Download Assigned Tasks (Excel)", to_excel_bytes(t_df, "AssignedTasks"), f"AssignedTasks_{user_zone.replace('/', '_')}_{today_str}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

elif screen == "Productivity Details":
    st.title("Productivity Details & Site Photos")
    df = scope_df(pd.read_sql("SELECT * FROM ProductivityTrackers ORDER BY id DESC", conn))
    if is_admin_or_gm and not df.empty:
        z_f = st.multiselect("Filter Zones", ZONES, default=ZONES)
        df = df[df["Zone"].isin(z_f)]
    df_clean_view = df.drop(columns=["PhotoBase64"], errors="ignore")
    st.dataframe(df_clean_view, width="stretch", hide_index=True)
    _base_fname = f"Productivity_All_Zones_{today_str}" if is_admin_or_gm else f"Productivity_{user_zone.replace('/', '_')}_{today_str}"
    _dc1, _dc2 = st.columns(2)
    with _dc1:
        st.download_button("ðŸ“¥ Download Productivity (Excel)", to_excel_bytes(df_clean_view, "Productivity"), f"{_base_fname}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True, key="dl_mgr_prod_xlsx")
    with _dc2:
        st.download_button("ðŸ“„ Download Productivity (CSV)", df_clean_view.to_csv(index=False).encode("utf-8-sig"), f"{_base_fname}.csv", mime="text/csv", use_container_width=True, key="dl_mgr_prod_csv")

    if not df.empty:

        photo_rows = df[(df["PhotoURL"].notna() & (df["PhotoURL"] != "")) | (df.get("PhotoBase64", pd.Series(dtype=str)).notna() & (df.get("PhotoBase64", pd.Series(dtype=str)) != ""))]
        if not photo_rows.empty:
            st.divider()
            st.subheader("ðŸ“¸ Uploaded Site Photos (TL / Manager / Admin View)")
            pic_labels = {
                f"#{r['id']} â€” {r['EngineerName']} ({r['Zone']}) | {r['CustomerName']} | Ticket: {r['TicketNumber']} [{r['Status']}]": r
                for _, r in photo_rows.iterrows()
            }
            picked_pic = st.selectbox("Select Activity to Inspect Site Photo", list(pic_labels.keys()))
            rec_p = pic_labels[picked_pic]
            st.caption(f"Date: **{rec_p['VisitDate']}** | Activity: **{rec_p['ActivityType']}** | Outcome: **{rec_p['Status']}** | Notes: {rec_p['WorkDone']}")
            if os.path.exists(str(rec_p["PhotoURL"])):
                st.image(str(rec_p["PhotoURL"]), width=480)
            elif "PhotoBase64" in rec_p and rec_p["PhotoBase64"]:
                st.image(str(rec_p["PhotoBase64"]), width=480)
            else:
                st.warning("Photo file not found on disk.")

elif screen == "Canceled Plans Log":
    st.title("Canceled Plans & Reasons")
    cdf = scope_df(pd.read_sql("SELECT * FROM CanceledPlans ORDER BY id DESC", conn))
    if is_admin_or_gm and not cdf.empty:
        z_f = st.multiselect("Filter Zones", ZONES, default=ZONES)
        cdf = cdf[cdf["Zone"].isin(z_f)]
    st.dataframe(cdf, width="stretch", hide_index=True)
    if not cdf.empty:
        fname = f"CanceledPlans_All_Zones_{today_str}.xlsx" if is_admin_or_gm else f"CanceledPlans_{user_zone.replace('/', '_')}_{today_str}.xlsx"
        st.download_button("Download Canceled Plans (Excel)", to_excel_bytes(cdf, "CanceledPlans"), fname, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

elif screen == "Attendance, Hours & Leave":
    st.title(f"Daily Attendance, Working Hours & Leave ({today_str})" + (" â€” Sunday" if is_sunday else ""))
    fes = scope_df(pd.read_sql("SELECT EmployeeID, EngineerName, Zone, City FROM EngineerMasters WHERE UserRole = 'Field Engineer' AND Active = 1", conn))
    att = pd.read_sql("SELECT * FROM DailyAttendance WHERE AttendanceDate = ?", conn, params=(today_str,))

    default_status = "Week Off (Sunday)" if is_sunday else "Automatic Leave (Not Punched In)"
    default_ltype = "Week Off" if is_sunday else "Auto Leave"
    default_lreason = "Sunday Scheduled Week Off" if is_sunday else "No Punch-In Recorded"

    if not fes.empty:
        merged = fes.merge(att[["EmployeeID", "PunchInTime", "PunchOutTime", "WorkingHours", "AttendanceStatus", "LeaveType", "LeaveReason"]], on="EmployeeID", how="left")
        merged["PunchInTime"] = merged["PunchInTime"].fillna("â€”")
        merged["PunchOutTime"] = merged["PunchOutTime"].fillna("â€”")
        merged["WorkingHours"] = merged["WorkingHours"].fillna("0h 0m")
        merged["AttendanceStatus"] = merged["AttendanceStatus"].fillna(default_status)
        merged["LeaveType"] = merged["LeaveType"].fillna(default_ltype)
        merged["LeaveReason"] = merged["LeaveReason"].fillna(default_lreason)

        st.dataframe(merged, width="stretch", hide_index=True)
        st.download_button("Download Attendance & Working Hours (Excel)", to_excel_bytes(merged, "Attendance"), f"Attendance_Hours_{user_zone.replace('/', '_')}_{today_str}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        if can_edit_staff:
            st.divider()
            st.subheader("Mark Leave / Week Off for Field Engineer (Admin)")
            with st.form("admin_leave_form"):
                fe_sel = st.selectbox("Select Field Engineer", fes["EmployeeID"] + " â€” " + fes["EngineerName"])
                l_type = st.selectbox("Leave / Status Type", ["Personal Leave", "Medical Leave", "Casual / Other Leave", "Week Off"])
                l_rem = st.text_input("Reason / Remarks")
                if st.form_submit_button("Save Status", type="primary"):
                    target_id = fe_sel.split(" â€” ")[0]
                    target_row = fes[fes["EmployeeID"] == target_id].iloc[0]
                    st_label = "Week Off" if l_type == "Week Off" else f"On Leave ({l_type})"
                    conn.execute("INSERT OR REPLACE INTO DailyAttendance VALUES (?, ?, ?, ?, ?, 'â€”', 'â€”', '0h 0m', ?, ?, ?)", (today_str, target_id, target_row["EngineerName"], target_row["Zone"], target_row["City"] or "", st_label, l_type, l_rem.strip()))
                    conn.commit()
                    st.success("Status updated!")
                    st.rerun()

elif screen in ["Employee Details (Zone View)", "Employee & Role Master"]:
    st.title("Employee & Role Master" if can_edit_staff else f"Employee Details ({user_zone} Zone â€” View Only)")
    emp_df = scope_df(pd.read_sql("SELECT * FROM EngineerMasters", conn)).drop(columns=["PasswordHash", "PlainPassword"], errors="ignore")
    st.dataframe(emp_df.drop(columns=(["PasswordHash", "Password", "PhotoPath", "PhotoBase64"] if can_edit_staff else ["PasswordHash", "Password", "Password", "PhotoPath", "PhotoBase64"]), errors="ignore"), width="stretch", hide_index=True)

    if can_edit_staff:
        st.divider()
        sel = st.selectbox("Add / Edit Employee", ["+ Add New Staff"] + emp_df["EmployeeID"].tolist())
        rec = emp_df[emp_df["EmployeeID"] == sel].iloc[0] if sel != "+ Add New Staff" else None
        with st.form("staff_form"):
            c1, c2 = st.columns(2)
            with c1:
                e_id = st.text_input("Employee ID *", value=rec["EmployeeID"] if rec is not None else "", disabled=(rec is not None))
                e_name = st.text_input("Full Name *", value=rec["EngineerName"] if rec is not None else "")
                e_email = st.text_input("Work Email *", value=rec["EmailID"] if rec is not None else "")
                e_mob = st.text_input("Mobile", value=(rec["MobileNumber"] or "") if rec is not None else "")
                e_br = st.text_input("Branch", value=(rec["Branch"] or "") if (rec is not None and "Branch" in rec.keys()) else "")
                e_of = st.text_input("Office", value=(rec["Office"] or "") if (rec is not None and "Office" in rec.keys()) else "")
                e_dp = st.text_input("Department", value=(rec["Department"] or "") if (rec is not None and "Department" in rec.keys()) else "")
            with c2:
                e_zone = st.selectbox("Zone *", ZONES + ["All"], index=(ZONES + ["All"]).index(rec["Zone"]) if (rec is not None and rec["Zone"] in ZONES + ["All"]) else 0)
                e_city = st.text_input("City", value=(rec["City"] or "") if rec is not None else "")
                _role_opts = ["Field Engineer", "TL", "Manager", "GM", "Executive", "Admin"]
                e_role = st.selectbox("Role *", _role_opts, index=_role_opts.index(rec["UserRole"]) if (rec is not None and rec["UserRole"] in _role_opts) else 0)
                e_sd = st.text_input("SubDepartment", value=(rec["SubDepartment"] or "") if (rec is not None and "SubDepartment" in rec.keys()) else "")
                e_dg = st.text_input("Designation", value=(rec["Designation"] or "") if (rec is not None and "Designation" in rec.keys()) else "")
                e_pw = st.text_input("Reset Password (optional)", type="password")
                e_act = st.checkbox("Active", value=bool(rec["Active"]) if rec is not None else True)
            if st.form_submit_button("Save Staff", type="primary"):
                if not e_id.strip() or not e_name.strip() or not e_email.strip():
                    st.error("Employee ID, Name, and Email are required.")
                else:
                    single_pw = e_pw.strip() if e_pw.strip() else ((str(rec["Password"]).strip() if (rec is not None and "Password" in rec.keys() and str(rec["Password"] or "").strip()) else "Ishan@2026"))
                    old_pp = (rec["PhotoPath"] or "") if (rec is not None and "PhotoPath" in rec.keys()) else ""
                    old_pb = (rec["PhotoBase64"] or "") if (rec is not None and "PhotoBase64" in rec.keys()) else ""
                    old_st = (rec["Status"] or "Available") if (rec is not None and "Status" in rec.keys()) else "Available"
                    conn.execute("INSERT OR REPLACE INTO EngineerMasters (EmployeeID, EngineerName, MobileNumber, EmailID, Password, PhotoPath, PhotoBase64, Zone, City, Branch, Office, Department, SubDepartment, Designation, TechRole, UserRole, Status, Active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (e_id.strip(), e_name.strip(), e_mob.strip(), e_email.strip().lower(), single_pw, old_pp, old_pb, e_zone, e_city.strip(), e_br.strip(), e_of.strip(), e_dp.strip(), e_sd.strip(), e_dg.strip(), e_role, e_role, old_st, int(e_act)))
                    conn.commit()
                    st.success(f"Saved {e_name} ({e_id})!")
                    st.rerun()
            pw_df = pd.read_sql("SELECT EmployeeID, EngineerName, UserRole, Zone, City, EmailID, COALESCE(NULLIF(Password, ''), 'Ishan@2026 (Default)') AS Password, Active FROM EngineerMasters ORDER BY EmployeeID", conn)
            st.dataframe(pw_df, width="stretch", hide_index=True)

elif screen == "Profile Photo & Password":
    st.title("Profile Photo & Password Settings")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Upload Profile Photo (1 Photo Only)")
        up_pic = st.file_uploader("Choose Photo (PNG/JPG)", type=["png", "jpg", "jpeg"])
        if up_pic and st.button("Save / Replace Profile Photo", type="primary"):
            old_path = user.get("PhotoPath") or ""
            if old_path and os.path.exists(old_path):
                try:
                    os.remove(old_path)
                except Exception:
                    pass
            for existing_f in os.listdir(PROFILE_DIR):
                if existing_f.startswith(f"{emp_id}_"):
                    try:
                        os.remove(os.path.join(PROFILE_DIR, existing_f))
                    except Exception:
                        pass
            ext = os.path.splitext(up_pic.name)[1].lower() or ".png"
            p_path = os.path.join(PROFILE_DIR, f"{emp_id}_avatar{ext}")
            raw_img = bytes(up_pic.getbuffer())
            with open(p_path, "wb") as f:
                f.write(raw_img)
            mime_ext = "jpeg" if ext in (".jpg", ".jpeg") else "png"
            _p_b64 = f"data:image/{mime_ext};base64," + base64.b64encode(raw_img).decode("utf-8")
            conn.execute("UPDATE EngineerMasters SET PhotoPath = ?, PhotoBase64 = ? WHERE EmployeeID = ?", (p_path, _p_b64, emp_id))
            conn.commit()
            st.success("Old photo deleted and new profile photo updated!")
            st.rerun()

    with c2:
        st.subheader("Change Password")
        with st.form("pw_form"):
            npw = st.text_input("New Password", type="password")
            cpw = st.text_input("Confirm Password", type="password")
            if st.form_submit_button("Update Password", type="primary"):
                if len(npw) < 6 or npw != cpw:
                    st.error("Passwords must match and be at least 6 characters.")
                else:
                    conn.execute("UPDATE EngineerMasters SET Password = ? WHERE EmployeeID = ?", (npw.strip(), emp_id))
                    conn.commit()
                    st.success("Password updated!")



