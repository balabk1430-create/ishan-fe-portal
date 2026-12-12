import sqlite3
import hashlib
import pandas as pd
import streamlit as st
import glob

DEFAULT_PASSWORD = "Ishan@123"

def hash_pwd(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def get_db_path() -> str:
    dbs = glob.glob("*.db")
    return dbs[0] if dbs else "portal.db"

def wipe_and_seed_database(csv_source="employees_schema_ready.csv", default_pwd=DEFAULT_PASSWORD):
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';").fetchall()]
    for t in tables:
        cur.execute(f"DELETE FROM [{t}];")
    try:
        cur.execute("DELETE FROM sqlite_sequence;")
    except Exception:
        pass

    df = pd.read_csv(csv_source, dtype=str).fillna("")
    df["PlainPassword"] = default_pwd
    df["Active"] = df["Active"].replace("", "1")
    df["Status"] = df["Status"].replace("", "Available")

    for csv_file in glob.glob("*.csv"):
        lower_name = csv_file.lower()
        if any(k in lower_name for k in ["emp", "eng", "user", "staff"]) and csv_file != "employees_schema_ready.csv":
            df.to_csv(csv_file, index=False)
        elif any(k in lower_name for k in ["prod", "track", "task", "log"]):
            try:
                prod_df = pd.read_csv(csv_file)
                prod_df.iloc[0:0].to_csv(csv_file, index=False)
            except Exception:
                pass
    emp_table = next((t for t in tables if any(k in t.lower() for k in ["emp", "eng", "user"])), "employees")
    if emp_table not in tables:
        cur.execute("""
            CREATE TABLE employees (
                EmployeeID TEXT PRIMARY KEY, EngineerName TEXT, MobileNumber TEXT, EmailID TEXT,
                ProfilePic TEXT, Zone TEXT, City TEXT, Branch TEXT, Office TEXT,
                Department TEXT, SubDepartment TEXT, Designation TEXT, TechRole TEXT,
                UserRole TEXT, Status TEXT, Active INTEGER, PhotoBase64 TEXT,
                PlainPassword TEXT, PasswordHash TEXT
            )
        """)

    cols_info = cur.execute(f"PRAGMA table_info([{emp_table}]);").fetchall()
    existing_cols = [c[1] for c in cols_info]
    pwd_hash = hash_pwd(default_pwd)

    inserted = 0
    for _, row in df.iterrows():
        record = {col: str(row.get(col, "")).strip() for col in df.columns}
        record["Active"] = int(record.get("Active") or 1)
        record["PlainPassword"] = default_pwd
        record["PasswordHash"] = pwd_hash
        record["password_hash"] = pwd_hash

        valid_cols = [c for c in existing_cols if c in record]
        placeholders = ", ".join(["?"] * len(valid_cols))
        col_names = ", ".join([f"[{c}]" for c in valid_cols])
        vals = [record[c] for c in valid_cols]

        cur.execute(f"INSERT INTO [{emp_table}] ({col_names}) VALUES ({placeholders})", vals)
        inserted += 1

    conn.commit()
    conn.close()
    return inserted, db_path

def render_admin_wipe_feed_ui():
    st.markdown("---")
    st.subheader("Admin Data Wipe & Re-Feed Control")
    st.info(f"Default password assigned to all accounts: **{DEFAULT_PASSWORD}**")
    uploaded_csv = st.file_uploader("Upload 18-Column Employee CSV", type=["csv"])
    default_pwd_input = st.text_input("Default Password for All Accounts", value=DEFAULT_PASSWORD)
    confirm = st.checkbox("Confirm: Delete ALL existing employee & productivity records before feeding")
    if st.button("Wipe All Data & Re-Feed Employees", type="primary", disabled=not confirm):
        source = uploaded_csv if uploaded_csv is not None else "employees_schema_ready.csv"
        count, db_used = wipe_and_seed_database(csv_source=source, default_pwd=default_pwd_input)
        st.success(f"Done! Wiped old data in `{db_used}` and fed **{count} employees** with password `{default_pwd_input}`.")
        st.rerun()

if __name__ == "__main__":
    count, db_used = wipe_and_seed_database()
    print(f"FEED COMPLETE: Wiped old records in {db_used} and fed {count} employees with password {DEFAULT_PASSWORD}")
