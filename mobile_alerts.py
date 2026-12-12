from datetime import datetime
from zoneinfo import ZoneInfo
import requests

IST = ZoneInfo("Asia/Kolkata")

def now_ist():
    return datetime.now(IST).replace(tzinfo=None)

def send_fe_mobile_alert(emp_id, title, message, priority="high"):
    topic = f"ishan_fe_{str(emp_id).strip()}"
    try:
        requests.post(
            f"https://ntfy.sh/{topic}",
            data=message.encode("utf-8"),
            headers={"Title": title, "Priority": priority, "Tags": "bell,wrench"},
            timeout=5
        )
    except Exception:
        pass

def check_1hr_task_reminders(db_conn):
    try:
        db_conn.execute("ALTER TABLE AssignedTasks ADD COLUMN ReminderSent INTEGER DEFAULT 0")
        db_conn.commit()
    except Exception:
        pass
    try:
        now = now_ist()
        rows = db_conn.execute("""
            SELECT id, EmployeeID, EngineerName, CustomerName, TicketNumber, ActivityType, Address, RescheduleDate
            FROM AssignedTasks
            WHERE TaskStatus IN ('Assigned', 'Rescheduled')
              AND RescheduleDate IS NOT NULL AND RescheduleDate != ''
              AND COALESCE(ReminderSent, 0) = 0
        """).fetchall()
        for tid, eid, ename, cust, tkt, act, addr, sched_str in rows:
            try:
                sched_dt = datetime.strptime(sched_str.strip(), "%Y-%m-%d %H:%M")
                mins_left = (sched_dt - now).total_seconds() / 60.0
                if 0 < mins_left <= 60:
                    msg = (
                        f"1-Hour Reminder for {ename} ({eid})\n"
                        f"Customer: {cust} | Ticket: {tkt}\n"
                        f"Activity: {act}\n"
                        f"Scheduled Time (IST): {sched_str}\n"
                        f"Address: {addr}"
                    )
                    send_fe_mobile_alert(eid, f"1-Hr Reminder: {cust} ({tkt})", msg, priority="urgent")
                    db_conn.execute("UPDATE AssignedTasks SET ReminderSent = 1 WHERE id = ?", (tid,))
            except Exception:
                continue
        db_conn.commit()
    except Exception:
        pass
# --- AUTOMATIC GREEN-API WHATSAPP TRIGGER ---
from whatsapp_cloud_api import dispatch_fe_whatsapp
_orig_send_fe_mobile_alert = send_fe_mobile_alert
def send_fe_mobile_alert(emp_id, title, message, priority="high", *args, **kwargs):
    res = _orig_send_fe_mobile_alert(emp_id, title, message, priority=priority, *args, **kwargs)
    try:
        dispatch_fe_whatsapp(emp_id, title, message)
    except Exception:
        pass
    return res