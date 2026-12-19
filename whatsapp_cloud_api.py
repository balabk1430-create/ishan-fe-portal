import os
import sqlite3
import pandas as pd
import requests
import streamlit as st

def _get_bot_url() -> str:
    # 1. Fetch live ISHAN_BOT_URL directly from Turso Cloud so bot PC restarts auto-sync instantly
    try:
        from turso_bridge import turso_pipeline
        res = turso_pipeline(["SELECT SettingValue FROM AppSettings WHERE SettingKey='ISHAN_BOT_URL' LIMIT 1;"])
        if res:
            rows = res["results"][0]["response"]["result"]["rows"]
            if rows and rows[0][0].get("value"):
                return str(rows[0][0]["value"]).strip().rstrip("/")
    except Exception:
        pass
    if os.path.exists("ishan_workflow.db"):
        try:
            conn = sqlite3.connect("ishan_workflow.db")
            row = conn.execute("SELECT SettingValue FROM AppSettings WHERE SettingKey='ISHAN_BOT_URL' LIMIT 1;").fetchone()
            conn.close()
            if row and row[0] and str(row[0]).strip():
                return str(row[0]).strip().rstrip("/")
        except Exception:
            pass
    # 2. Fallback to Streamlit Secrets / env
    try:
        url = str(st.secrets.get("ISHAN_BOT_URL", "")).strip()
    except Exception:
        url = ""
    if not url:
        url = os.getenv("ISHAN_BOT_URL", "").strip()
    return url.rstrip("/")

def send_whatsapp_raw(mobile: str, message_text: str) -> tuple[bool, str]:
    _up_m = str(message_text).upper()
    if "GPS" in _up_m and ("TURNE" in _up_m or "OFF" in _up_m or "SIGNAL" in _up_m):
        return False, "GPS-OFF WhatsApp alerts disabled."
    bot_url = _get_bot_url()
    if not bot_url or "trycloudflare.com" in bot_url and len(bot_url) < 28:
        return False, "Paste your active https://<subdomain>.trycloudflare.com URL into the Bot Tunnel URL box below."

    digits = "".join(ch for ch in str(mobile) if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) < 10:
        return False, f"Invalid or missing 10-digit mobile number ({mobile})."

    endpoint = f"{bot_url}/send-task"
    payload = {"phone": digits, "message": message_text}

    try:
        resp = requests.post(endpoint, json=payload, timeout=12)
        if resp.status_code in (200, 201):
            return True, f"WhatsApp sent via IshanTaskBot to {digits}!"
        return False, f"IshanTaskBot Error {resp.status_code}: {resp.text}"
    except Exception as e:
        return False, f"Cannot reach IshanTaskBot ({bot_url}): {e}"

def get_mobile_by_emp(emp_id: str) -> str:
    target = str(emp_id).strip()
    if os.path.exists("ishan_workflow.db"):
        try:
            conn = sqlite3.connect("ishan_workflow.db")
            row = conn.execute(
                "SELECT MobileNumber FROM EngineerMasters WHERE TRIM(EmployeeID)=? LIMIT 1;",
                (target,)
            ).fetchone()
            conn.close()
            if row and row[0]:
                return str(row[0]).strip()
        except Exception:
            pass
    for f in os.listdir("."):
        if f.endswith(".csv"):
            try:
                df = pd.read_csv(f, dtype=str).fillna("")
                if "EmployeeID" in df.columns and "MobileNumber" in df.columns:
                    m = df[df["EmployeeID"].str.strip() == target]["MobileNumber"].tolist()
                    if m and m[0].strip():
                        return m[0].strip()
            except Exception:
                pass
    return ""

def dispatch_fe_whatsapp(emp_id: str, title: str, body: str) -> tuple[bool, str]:
    mobile = get_mobile_by_emp(emp_id)
    if not mobile:
        return False, f"No mobile number saved for Employee ID {emp_id}."
    full_msg = f"*ISHAN TECHNOLOGIES — {title}*\n{body}"
    return send_whatsapp_raw(mobile, full_msg)

def notify_assigner_whatsapp(db_conn, task_id: int, fe_id: str, fe_name: str, cust: str, ticket: str, reason: str):
    try:
        t_row = db_conn.execute(
            "SELECT AssignedByEmail, AssignedByName FROM AssignedTasks WHERE id = ? LIMIT 1;",
            (int(task_id),)
        ).fetchone()
        if not t_row:
            return False, "Task record not found."
        by_email = str(t_row[0] or "").strip().lower()
        by_name = str(t_row[1] or "").strip()

        m_row = None
        if by_email:
            m_row = db_conn.execute(
                "SELECT MobileNumber, EngineerName FROM EngineerMasters WHERE LOWER(TRIM(EmailID)) = ? LIMIT 1;",
                (by_email,)
            ).fetchone()
        if (not m_row or not m_row[0]) and by_name:
            m_row = db_conn.execute(
                "SELECT MobileNumber, EngineerName FROM EngineerMasters WHERE TRIM(EngineerName) = ? LIMIT 1;",
                (by_name,)
            ).fetchone()

        if not m_row or not m_row[0]:
            return False, f"No mobile number saved for assigner ({by_name or by_email})."

        assigner_mobile = str(m_row[0]).strip()
        assigner_name = str(m_row[1] or by_name or "Manager").strip()
        msg = (
            f"*ISHAN TECHNOLOGIES — TASK CANCELED BY FE*\n"
            f"Hi {assigner_name},\n"
            f"Canceled By: {fe_name} ({fe_id})\n"
            f"Task ID: #{task_id}\n"
            f"Customer: {cust}\n"
            f"Ticket: {ticket}\n"
            f"Reason: {reason}"
        )
        return send_whatsapp_raw(assigner_mobile, msg)
    except Exception as e:
        return False, str(e)
