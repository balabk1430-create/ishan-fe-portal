import requests
import streamlit as st
from whatsapp_cloud_api import dispatch_fe_whatsapp

def send_fe_mobile_alert(emp_id, title, message, priority="high"):
    topic = f"ishan_fe_{str(emp_id).strip()}"
    try:
        requests.post(
            f"https://ntfy.sh{topic}",
            data=message.encode("utf-8"),
            headers={"Title": title.encode("ascii", "ignore").decode(), "Priority": priority},
            timeout=5
        )
    except Exception:
        pass

    ok, info = dispatch_fe_whatsapp(emp_id, title, message)
    st.session_state["last_wa_status"] = (ok, info)
    return ok
