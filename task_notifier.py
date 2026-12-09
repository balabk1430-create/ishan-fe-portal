import sqlite3
from datetime import datetime, timedelta
import requests
import streamlit as st

DB_PATH = "ishan_workflow.db"

def init_tasks_table():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fe_tasks (
            task_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fe_id TEXT,
            fe_name TEXT,
            site_name TEXT,
            task_details TEXT,
            scheduled_dt TEXT,
            status TEXT DEFAULT 'Assigned',
            remark TEXT DEFAULT '',
            reminder_sent INTEGER DEFAULT 0,
            updated_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def send_mobile_alert(fe_id: str, title: str, message: str, priority: str = "high"):
    """Sends instant push notification to the FE's mobile via free ntfy.sh app."""
    topic = f"ishan_fe_{fe_id.strip()}"
    try:
        requests.post(
            f"https://ntfy.sh{topic}",
            data=message.encode("utf-8"),
            headers={
                "Title": title,
                "Priority": priority,
                "Tags": "bell,wrench"
            },
            timeout=5
        )
    except Exception:
        pass

def check_and_send_1hr_reminders():
    """Checks for Assigned/Rescheduled tasks due in <= 60 mins and sends 1-hr alert."""
    init_tasks_table()
    now = datetime.now()
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT task_id, fe_id, fe_name, site_name, task_details, scheduled_dt
        FROM fe_tasks
        WHERE status IN ('Assigned', 'Rescheduled') AND reminder_sent = 0
    """).fetchall()

    for task_id, fe_id, fe_name, site_name, details, sched_str in rows:
        try:
            sched_dt = datetime.strptime(sched_str, "%Y-%m-%d %H:%M")
            mins_left = (sched_dt - now).total_seconds() / 60.0
            # Trigger when between 0 and 60 minutes before scheduled time
            if 0 < mins_left <= 60:
                msg = (
                    f"Reminder (1 Hr Before): {site_name}\n"
                    f"Task: {details}\n"
                    f"Scheduled Time: {sched_str}"
                )
                send_mobile_alert(fe_id, "Upcoming Task in 1 Hour", msg, priority="urgent")
                conn.execute("UPDATE fe_tasks SET reminder_sent = 1 WHERE task_id = ?", (task_id,))
        except Exception:
            continue

    conn.commit()
    conn.close()

def render_task_manager(fe_list_df):
    """UI block for Assigning, Cancelling, or Rescheduling tasks with auto-notifications."""
    init_tasks_table()
    check_and_send_1hr_reminders()

    st.subheader("Assign & Manage Field Engineer Tasks")

    # --- 1. Assign New Task ---
    with st.expander("Assign New Task", expanded=True):
        fe_options = {
            f"{row['EngineerName']} ({row['EmployeeID']})": (row['EmployeeID'], row['EngineerName'])
            for _, row in fe_list_df.iterrows()
        }
        selected_label = st.selectbox("Select Field Engineer", list(fe_options.keys()))
        site_name = st.text_input("Customer / Site Name")
        task_details = st.text_area("Task / PM Details")
        col1, col2 = st.columns(2)
        with col1:
            t_date = st.date_input("Scheduled Date", value=datetime.now().date())
        with col2:
            t_time = st.time_input("Scheduled Time", value=(datetime.now() + timedelta(hours=2)).time())

        if st.button("Assign Task & Notify FE", type="primary"):
            fe_id, fe_name = fe_options[selected_label]
            sched_str = f"{t_date.strftime('%Y-%m-%d')} {t_time.strftime('%H:%M')}"
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            conn = sqlite3.connect(DB_PATH)
            conn.execute("""
                INSERT INTO fe_tasks (fe_id, fe_name, site_name, task_details, scheduled_dt, status, updated_at)
                VALUES (?, ?, ?, ?, ?, 'Assigned', ?)
            """, (fe_id, fe_name, site_name, task_details, sched_str, now_str))
            conn.commit()
            conn.close()

            send_mobile_alert(
                fe_id,
                f"New Task Assigned: {site_name}",
                f"Hi {fe_name}, new task at {site_name}.\nDetails: {task_details}\nTime: {sched_str}"
            )
            st.success(f"Task assigned to {fe_name} and mobile notification sent!")
            st.rerun()

    # --- 2. Update Status: Cancel or Reschedule Dropdown ---
    st.markdown("### Active & Scheduled Tasks")
    conn = sqlite3.connect(DB_PATH)
    tasks = conn.execute("""
        SELECT task_id, fe_id, fe_name, site_name, task_details, scheduled_dt, status, remark
        FROM fe_tasks ORDER BY task_id DESC
    """).fetchall()
    conn.close()

    for task_id, fe_id, fe_name, site_name, details, sched_str, status, remark in tasks:
        with st.container(border=True):
            st.markdown(f"**#{task_id} | {site_name}** — Assigned to **{fe_name} ({fe_id})** | Scheduled: `{sched_str}` | Status: **{status}**")
            st.caption(details)

            action = st.selectbox(
                "Action",
                ["Keep Current", "Cancel Task", "Reschedule Task"],
                key=f"act_{task_id}"
            )

            if action == "Cancel Task":
                cancel_reason = st.text_input("Cancellation Reason", key=f"creason_{task_id}")
                if st.button("Confirm Cancel & Notify", key=f"cbtn_{task_id}"):
                    conn = sqlite3.connect(DB_PATH)
                    conn.execute(
                        "UPDATE fe_tasks SET status='Cancelled', remark=?, updated_at=? WHERE task_id=?",
                        (cancel_reason, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), task_id)
                    )
                    conn.commit()
                    conn.close()
                    send_mobile_alert(
                        fe_id,
                        f"Task Cancelled: {site_name}",
                        f"Task #{task_id} at {site_name} ({sched_str}) is CANCELLED.\nReason: {cancel_reason}"
                    )
                    st.warning("Task cancelled and FE notified.")
                    st.rerun()

            elif action == "Reschedule Task":
                c1, c2 = st.columns(2)
                with c1:
                    new_date = st.date_input("New Date", key=f"rdate_{task_id}")
                with c2:
                    new_time = st.time_input("New Time", key=f"rtime_{task_id}")
                resched_reason = st.text_input("Reschedule Note (optional)", key=f"rnote_{task_id}")

                if st.button("Confirm Reschedule & Notify", key=f"rbtn_{task_id}"):
                    new_sched = f"{new_date.strftime('%Y-%m-%d')} {new_time.strftime('%H:%M')}"
                    conn = sqlite3.connect(DB_PATH)
                    conn.execute("""
                        UPDATE fe_tasks
                        SET status='Rescheduled', scheduled_dt=?, remark=?, reminder_sent=0, updated_at=?
                        WHERE task_id=?
                    """, (new_sched, resched_reason, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), task_id))
                    conn.commit()
                    conn.close()
                    send_mobile_alert(
                        fe_id,
                        f"Task Rescheduled: {site_name}",
                        f"Task #{task_id} at {site_name} rescheduled to {new_sched}.\nNote: {resched_reason}\n(You will get a reminder 1 hour before.)"
                    )
                    st.success(f"Rescheduled to {new_sched}. FE notified & 1-hour reminder armed!")
                    st.rerun()
