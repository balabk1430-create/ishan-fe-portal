import sqlite3
import hashlib
import glob
import pandas as pd
import streamlit as st

def hash_pwd(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def update_employee_password(emp_id: str, new_password: str) -> bool:
    emp_id = str(emp_id).strip()
    new_password = str(new_password).strip()
    if not emp_id or not new_password:
        return False

    pwd_hash = hash_pwd(new_password)
    updated = False

    # 1. Update SQLite database
    for db in glob.glob("*.db"):
        conn = sqlite3.connect(db)
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
        for t in tables:
            cols = [c[1] for c in cur.execute(f"PRAGMA table_info([{t}]);").fetchall()]
            id_col = next((c for c in ["EmployeeID", "emp_code", "employee_code", "username"] if c in cols), None)
            if not id_col:
                continue

            if "PlainPassword" in cols:
                cur.execute(f"UPDATE [{t}] SET PlainPassword = ? WHERE TRIM([{id_col}]) = ?;", (new_password, emp_id))
                if cur.rowcount > 0:
                    updated = True
            if "PasswordHash" in cols:
                cur.execute(f"UPDATE [{t}] SET PasswordHash = ? WHERE TRIM([{id_col}]) = ?;", (pwd_hash, emp_id))
                if cur.rowcount > 0:
                    updated = True
            if "password_hash" in cols:
                cur.execute(f"UPDATE [{t}] SET password_hash = ? WHERE TRIM([{id_col}]) = ?;", (pwd_hash, emp_id))
                if cur.rowcount > 0:
                    updated = True
        conn.commit()
        conn.close()

    # 2. Update any CSV files so table views and backups stay in sync
    for f in glob.glob("*.csv"):
        try:
            df = pd.read_csv(f, dtype=str).fillna("")
            id_col = next((c for c in ["EmployeeID", "Employee Code", "emp_code"] if c in df.columns), None)
            if id_col and "PlainPassword" in df.columns:
                mask = df[id_col].str.strip() == emp_id
                if mask.any():
                    df.loc[mask, "PlainPassword"] = new_password
                    df.to_csv(f, index=False)
                    updated = True
        except Exception:
            pass

    return updated

def render_password_change_ui():
    # Identify currently logged-in user
    current_id = (
        st.session_state.get("EmployeeID")
        or st.session_state.get("emp_id")
        or st.session_state.get("user_id")
        or st.session_state.get("username")
    )
    current_role = (
        st.session_state.get("UserRole")
        or st.session_state.get("user_role")
        or st.session_state.get("role")
        or ""
    )

    if not current_id:
        return

    with st.sidebar.expander("🔑 Change Login Password", expanded=False):
        target_id = str(current_id).strip()
        if current_role == "Admin":
            target_id = st.text_input("Employee ID to Update", value=target_id, key="pwd_target_id")

        new_pwd = st.text_input("New Password", type="password", key="new_pwd_input")
        confirm_pwd = st.text_input("Confirm New Password", type="password", key="confirm_pwd_input")

        if st.button("Update Password", key="btn_save_new_pwd"):
            if not new_pwd:
                st.error("Please enter a new password.")
            elif new_pwd != confirm_pwd:
                st.error("Passwords do not match.")
            else:
                ok = update_employee_password(target_id, new_pwd)
                if ok:
                    st.success(f"Password updated for {target_id}! PlainPassword table synced.")
                    st.rerun()
                else:
                    st.error(f"Employee ID '{target_id}' not found.")
