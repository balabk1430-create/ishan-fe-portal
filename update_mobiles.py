import os
import sqlite3
import pandas as pd

mobile_map = {
    "05907": "8073005885",
    "06908": "8495969120",
    "07509": "7349255601",
    "07769": "9008427714",
    "07832": "9653975266",
    "07955": "6363123880",
    "08207": "9113075544",
    "08210": "7829765273",
    "08494": "7338632968",
    "08733": "9535988408",
    "08964": "9008618565",
    "09494": "9887005371",
    "10293": "6362233219",
    "10328": "8861470751",
    "10330": "7760045874",
    "10404": "8123872459",
    "10696": "8825255204",
    "10877": "9844042724",
    "10890": "9739751126",
    "10906": "7992264307",
    "10937": "9844080455",
    "11025": "7708637786",
}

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
                id_col = next((c for c in ["EmployeeID", "emp_code", "employee_code"] if c in cols), None)
                mob_col = next((c for c in ["MobileNumber", "mobile_number", "Mobile", "Phone"] if c in cols), None)
                if id_col and mob_col:
                    for emp_id, mob in mobile_map.items():
                        cur.execute(f"UPDATE [{t}] SET [{mob_col}] = ? WHERE TRIM([{id_col}]) = ?;", (mob, emp_id))
            conn.commit()
            conn.close()
            print("UPDATED DB MOBILES:", path)
        elif f.endswith(".csv"):
            try:
                df = pd.read_csv(path, dtype=str).fillna("")
                id_col = next((c for c in ["EmployeeID", "Employee Code", "emp_code"] if c in df.columns), None)
                mob_col = next((c for c in ["MobileNumber", "Mobile number", "Mobile"] if c in df.columns), None)
                if id_col and mob_col:
                    for emp_id, mob in mobile_map.items():
                        mask = df[id_col].str.strip() == emp_id
                        if mask.any():
                            df.loc[mask, mob_col] = mob
                    df.to_csv(path, index=False)
                    print("UPDATED CSV MOBILES:", path)
            except Exception:
                pass
