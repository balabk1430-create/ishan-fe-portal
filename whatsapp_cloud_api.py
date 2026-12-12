import os
import sqlite3
import pandas as pd
import requests
import streamlit as st

def send_whatsapp_raw(mobile: str, message_text: str) -> tuple[bool, str]:
    try:
        api_url = str(st.secrets.get("GREEN_API_URL", "https://greenapi.com")).strip().rstrip("/")
        instance_id = str(st.secrets.get("GREEN_INSTANCE_ID", "710722841761")).strip()
        token = str(st.secrets.get("GREEN_API_TOKEN", "")).strip()
    except Exception:
        api_url = os.getenv("GREEN_API_URL", "https://greenapi.com").strip().rstrip("/")
        instance_id = os.getenv("GREEN_INSTANCE_ID", "710722841761").strip()
        token = os.getenv("GREEN_API_TOKEN", "").strip()

    if not token:
        return False, "GREEN_API_TOKEN is missing in Streamlit Cloud Secrets!"

    digits = "".join(ch for ch in str(mobile) if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 12:
        return False, f"No valid 10-digit mobile number found ({mobile})."

    endpoint = f"{api_url}/waInstance{instance_id}/sendMessage/{token}"
    payload = {"chatId": f"{digits}@c.us", "message": message_text}

    try:
        resp = requests.post(endpoint, json=payload, timeout=12)
        if resp.status_code == 200:
            return True, f"WhatsApp alert delivered to +{digits}!"
        return False, f"Green-API Error {resp.status_code}: {resp.text}"
    except Exception as e:
        return False, f"Connection error: {e}"

def get_mobile_by_emp(emp_id: str) -> str:
    target = str(emp_id).strip()
    # Check SQLite DB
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
    # Fallback check CSV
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
