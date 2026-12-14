from datetime import datetime, timedelta, timezone
import requests
import streamlit as st
from whatsapp_cloud_api import dispatch_fe_whatsapp

IST = timezone(timedelta(hours=5, minutes=30))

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

def check_1hr_task_reminders(db_conn):
    try:
        cols = [r[1] for r in db_conn.execute("PRAGMA table_info(AssignedTasks)").fetchall()]
        if "ReminderSent" not in cols:
            db_conn.execute("ALTER TABLE AssignedTasks ADD COLUMN ReminderSent INTEGER DEFAULT 0")
            db_conn.commit()
        now_ist = datetime.now(IST).replace(tzinfo=None)
        rows = db_conn.execute(
            "SELECT id, EmployeeID, CustomerName, TicketNumber, RescheduleDate FROM AssignedTasks WHERE TaskStatus IN ('Assigned', 'Pending', 'Pending (Rescheduled)', 'Rescheduled') AND COALESCE(ReminderSent, 0) = 0"
        ).fetchall()
        for r in rows:
            tid, eid, cust, tkt, sched = r[0], r[1], r[2], r[3], r[4]
            if not sched:
                continue
            try:
                sdt = datetime.strptime(str(sched).strip(), "%Y-%m-%d %H:%M")
                mins_left = (sdt - now_ist).total_seconds() / 60.0
                if 0 <= mins_left <= 60:
                    msg = f"Reminder: Task #{tid} ({tkt}) for {cust} is scheduled at {sched} (within 1 hour)."
                    send_fe_mobile_alert(eid, f"1-Hr Reminder: {cust} ({tkt})", msg, priority="urgent")
                    db_conn.execute("UPDATE AssignedTasks SET ReminderSent = 1 WHERE id = ?", (tid,))
                    db_conn.commit()
            except Exception:
                pass
    except Exception:
        pass

