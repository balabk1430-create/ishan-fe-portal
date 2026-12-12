import os
import sqlite3
import urllib.parse
import pandas as pd
import streamlit as st

def _load_engineers_with_mobile() -> pd.DataFrame:
    # 1. Try SQLite database first
    for root, _, files in os.walk("."):
        if ".git" in root:
            continue
        for f in files:
            if f.endswith(".db"):
                path = os.path.join(root, f)
                try:
                    conn = sqlite3.connect(path)
                    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
                    for t in tables:
                        cols = [c[1] for c in conn.execute(f"PRAGMA table_info([{t}]);").fetchall()]
                        if "EmployeeID" in cols and "MobileNumber" in cols:
                            df = pd.read_sql_query(f"SELECT * FROM [{t}]", conn)
                            conn.close()
                            return df
                    conn.close()
                except Exception:
                    pass

    # 2. Fallback to CSV
    for root, _, files in os.walk("."):
        if ".git" in root:
            continue
        for f in files:
            if f.endswith(".csv"):
                try:
                    df = pd.read_csv(os.path.join(root, f), dtype=str).fillna("")
                    if "EmployeeID" in df.columns and "MobileNumber" in df.columns:
                        return df
                except Exception:
                    pass
    return pd.DataFrame()

def format_wa_link(mobile: str, message: str) -> str:
    digits = "".join(ch for ch in str(mobile) if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 12:
        return ""
    encoded = urllib.parse.quote(message)
    return f"https://wa.me{digits}?text={encoded}"

def render_whatsapp_task_sender():
    df = _load_engineers_with_mobile()
    if df.empty:
        return

    # Filter active engineers (or zone-filtered if user is TL/Manager)
    if "Active" in df.columns:
        df = df[df["Active"].astype(str).str.strip() == "1"]

    user_zone = str(st.session_state.get("Zone", "All")).strip()
    user_role = str(st.session_state.get("UserRole", "")).strip()
    if user_role not in ["Admin", "GM"] and user_zone and user_zone != "All" and "Zone" in df.columns:
        df = df[df["Zone"].astype(str).str.strip() == user_zone]

    st.markdown("---")
    st.subheader("📲 One-Click WhatsApp Task & Alert Dispatch")

    df["Label"] = df.apply(
        lambda r: f"{r.get('EmployeeID', '')} — {r.get('EngineerName', '')} ({r.get('City', '')}) [{'No Mobile' if not str(r.get('MobileNumber', '')).strip() else r.get('MobileNumber', '')}]",
        axis=1
    )

    selected_label = st.selectbox("Select Field Engineer", df["Label"].tolist(), key="wa_eng_select")
    row = df[df["Label"] == selected_label].iloc[0]

    eng_id = str(row.get("EmployeeID", "")).strip()
    eng_name = str(row.get("EngineerName", "")).strip()
    mobile = str(row.get("MobileNumber", "")).strip()
    city = str(row.get("City", "")).strip()

    col1, col2 = st.columns(2)
    with col1:
        task_type = st.selectbox("Alert / Task Type", ["New Task Assigned", "Fiber / Link Down Alert", "Customer Visit / I&FR", "Urgent Follow-Up"], key="wa_task_type")
    with col2:
        site_ticket = st.text_input("Site / Ticket ID", placeholder="e.g., INC-1042 / Bengaluru POP", key="wa_ticket")

    default_msg = (
        f"*ISHAN TECHNOLOGIES — {task_type.upper()}*\n"
        f"Engineer: {eng_name} ({eng_id})\n"
        f"Location: {city}\n"
        f"Ticket/Site: {site_ticket or 'N/A'}\n"
        f"Please update status in the Field Productivity Portal."
    )
    msg_text = st.text_area("WhatsApp Message Preview", value=default_msg, height=130, key="wa_msg_body")

    wa_url = format_wa_link(mobile, msg_text)
    if wa_url:
        st.link_button(f"💬 Send WhatsApp to {eng_name} ({mobile})", wa_url, type="primary")
    else:
        st.warning(f"No valid 10-digit mobile number saved yet for **{eng_name} ({eng_id})**. Feed their mobile number first to enable one-click WhatsApp.")
