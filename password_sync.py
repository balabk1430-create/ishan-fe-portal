import os
import sqlite3
import hashlib
import pandas as pd
import streamlit as st

DEFAULT_PASSWORD = "Ishan@2026"

def hash_pwd(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def sync_all_passwords(target_email_or_id=None, new_password=DEFAULT_PASSWORD):
    new_password = str(new_password).strip()
    pwd_hash = hash_pwd(new_password)
    target = str(target_email_or_id).strip().lower() if target_email_or_id else None
    updated_any = False

    for root, _, files in os.walk("."):
        if ".git" in root:
            continue
        for f in files:
            path = os.path.join(root, f)
            if f.endswith(".db"):
                conn = sqlite3.connect(path)
                cur = conn.cursor()
                tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';").fetchall()]
                for t in tables:
                    cols = [c[1] for c in cur.execute(f"PRAGMA table_info([{t}]);").fetchall()]
                    pwd_cols = [c for c in ["PlainPassword", "PasswordHash", "password_hash", "Password", "password"] if c in cols]
                    if not pwd_cols:
                        continue

                    if target is None:
                        for c in pwd_cols:
                            val = new_password if c == "PlainPassword" else pwd_hash
                            cur.execute(f"UPDATE [{t}] SET [{c}] = ?;", (val,))
                        if "Active" in cols:
                            cur.execute(f"UPDATE [{t}] SET Active = 1;")
                        updated_any = True
                    else:
                        id_cols = [c for c in ["EmployeeID", "EmailID", "email", "emp_code", "username"] if c in cols]
                        for id_c in id_cols:
                            for c in pwd_cols:
                                val = new_password if c == "PlainPassword" else pwd_hash
                                cur.execute(f"UPDATE [{t}] SET [{c}] = ? WHERE LOWER(TRIM([{id_c}])) = ?;", (val, target))
                                if cur.rowcount > 0:
                                    updated_any = True
                conn.commit()
                conn.close()

            elif f.endswith(".csv"):
                try:
                    df = pd.read_csv(path, dtype=str).fillna("")
                    if "PlainPassword" in df.columns:
                        if target is None:
                            df["PlainPassword"] = new_password
                            if "Active" in df.columns:
                                df["Active"] = "1"
                            df.to_csv(path, index=False)
                            updated_any = True
                        else:
                            for id_c in ["EmployeeID", "EmailID", "email", "Employee Code"]:
                                if id_c in df.columns:
                                    mask = df[id_c].str.strip().str.lower() == target
                                    if mask.any():
                                        df.loc[mask, "PlainPassword"] = new_password
                                        df.to_csv(path, index=False)
                                        updated_any = True
                except Exception:
                    pass
    return updated_any

def filter_table_for_role(df: pd.DataFrame) -> pd.DataFrame:
    """Only Admin can see PlainPassword; hide it from GM, Manager, TL, and Field Engineer."""
    role = (
        st.session_state.get("UserRole")
        or st.session_state.get("user_role")
        or st.session_state.get("role")
        or ""
    )
    if str(role).strip() != "Admin" and isinstance(df, pd.DataFrame) and "PlainPassword" in df.columns:
        return df.drop(columns=["PlainPassword"])
    return df

def render_password_change_ui():
    user_email = st.session_state.get("EmailID") or st.session_state.get("email") or ""
    user_id = st.session_state.get("EmployeeID") or st.session_state.get("emp_id") or ""
    role = st.session_state.get("UserRole") or st.session_state.get("user_role") or st.session_state.get("role") or ""

    identifier = str(user_email or user_id).strip()
    if not identifier:
        return

    with st.sidebar.expander("🔑 Change Password", expanded=False):
        target_user = identifier
        if str(role).strip() == "Admin":
            target_user = st.text_input("Employee ID or Work Email", value=identifier, key="adm_pwd_target")

        new_pwd = st.text_input("New Password", type="password", key="sync_new_pwd")
        confirm_pwd = st.text_input("Confirm Password", type="password", key="sync_conf_pwd")

        if st.button("Save New Password", key="btn_sync_pwd"):
            if not new_pwd:
                st.error("Enter a new password.")
            elif new_pwd != confirm_pwd:
                st.error("Passwords do not match.")
            else:
                if sync_all_passwords(target_user, new_pwd):
                    st.success("Live password & PlainPassword updated together!")
                    st.rerun()
                else:
                    st.error("Account not found.")

if __name__ == "__main__":
    sync_all_passwords(None, DEFAULT_PASSWORD)
    print("MERGED & SYNCED: Live password and PlainPassword set to Ishan@2026 for all accounts!")
