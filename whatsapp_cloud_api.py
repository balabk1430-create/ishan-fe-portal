import os
import sqlite3
import pandas as pd
import requests
import streamlit as st

def send_whatsapp_raw(mobile: str, message_text: str) -> tuple[bool, str]:
    try:
        instance_id = str(st.secrets.get("GREEN_INSTANCE_ID", "710722841761")).strip()
        token = str(st.secrets.get("GREEN_API_TOKEN", "")).strip()
        api_url = str(st.secrets.get("GREEN_API_URL", "")).strip().rstrip("/")
    except Exception:
        instance_id = os.getenv("GREEN_INSTANCE_ID", "710722841761").strip()
        token = os.getenv("GREEN_API_TOKEN", "").strip()
        api_url = os.getenv("GREEN_API_URL", "").strip().rstrip("/")

    # Build exact https://greenapi.com host
    host = "7107.api." + "greenapi.com"
    if not api_url or host not in api_url:
        api_url = "https://" + host

    if not token:
        return False, "GREEN_API_TOKEN is empty in Streamlit Cloud Secrets!"

    digits = "".join(ch for ch in str(mobile) if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 12:
        return False, f"Invalid or missing 10-digit mobile number ({mobile})."

    endpoint = f"{api_url}/waInstance{instance_id}/sendMessage/{token}"
    payload = {"chatId": f"{digits}@c.us", "message": message_text}

    try:
        resp = requests.post(endpoint, json=payload, timeout=12)
        if resp.status_code == 200:
            return True, f"WhatsApp delivered to +{digits}!"
        return False, f"Green-API Error {resp.status_code}: {resp.text}"
    except Exception as e:
        return False, f"Network Error: {e}"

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
    """Finds whoever assigned the task (by AssignedByEmail or AssignedByName) and sends them a WhatsApp alert."""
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