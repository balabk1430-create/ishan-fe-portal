import os
import sqlite3
import requests
import streamlit as st

def send_whatsapp_raw(mobile: str, message_text: str) -> tuple[bool, str]:
    api_url = st.secrets.get("GREEN_API_URL", os.getenv("GREEN_API_URL", "https://greenapi.com")).rstrip("/")
    instance_id = st.secrets.get("GREEN_INSTANCE_ID", os.getenv("GREEN_INSTANCE_ID", "710722841761")).strip()
    token = st.secrets.get("GREEN_API_TOKEN", os.getenv("GREEN_API_TOKEN", "")).strip()

    if not token:
        return False, "Missing GREEN_API_TOKEN in Secrets."

    digits = "".join(ch for ch in str(mobile) if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 12:
        return False, "Invalid or missing mobile number."

    endpoint = f"{api_url}/waInstance{instance_id}/sendMessage/{token}"
    payload = {"chatId": f"{digits}@c.us", "message": message_text}

    try:
        resp = requests.post(endpoint, json=payload, timeout=10)
        if resp.status_code == 200:
            return True, f"WhatsApp sent to {digits}"
        return False, f"Green-API {resp.status_code}: {resp.text}"
    except Exception as e:
        return False, str(e)

def get_mobile_by_emp(emp_id: str) -> str:
    target = str(emp_id).strip()
    for root, _, files in os.walk("."):
        if ".git" in root:
            continue
        for f in files:
            if f.endswith(".db"):
                try:
                    conn = sqlite3.connect(os.path.join(root, f))
                    row = conn.execute(
                        "SELECT MobileNumber FROM EngineerMasters WHERE TRIM(EmployeeID)=? LIMIT 1;",
                        (target,)
                    ).fetchone()
                    conn.close()
                    if row and row[0]:
                        return str(row[0]).strip()
                except Exception:
                    pass
    return ""

def dispatch_fe_whatsapp(emp_id: str, title: str, body: str, mobile_override: str = "") -> tuple[bool, str]:
    mobile = str(mobile_override or "").strip() or get_mobile_by_emp(emp_id)
    if not mobile:
        return False, f"No mobile number saved for {emp_id}"
    full_msg = f"*ISHAN TECHNOLOGIES — {title}*\n{body}"
    return send_whatsapp_raw(mobile, full_msg)
