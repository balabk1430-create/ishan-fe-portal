import sqlite3, glob, hashlib, pandas as pd

pwd = "Ishan@123"
h = hashlib.sha256(pwd.encode("utf-8")).hexdigest()

for db in glob.glob("*.db"):
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
    for t in tables:
        cols = [c[1] for c in cur.execute(f"PRAGMA table_info([{t}]);").fetchall()]
        if "PlainPassword" in cols:
            cur.execute(f"UPDATE [{t}] SET PlainPassword = ?;", (pwd,))
        if "PasswordHash" in cols:
            cur.execute(f"UPDATE [{t}] SET PasswordHash = ?;", (h,))
        if "password_hash" in cols:
            cur.execute(f"UPDATE [{t}] SET password_hash = ?;", (h,))
    conn.commit()
    conn.close()

for f in glob.glob("*.csv"):
    df = pd.read_csv(f, dtype=str)
    if "PlainPassword" in df.columns:
        df["PlainPassword"] = pwd
        df.to_csv(f, index=False)

print("DONE: PlainPassword set to Ishan@123 in all DBs and CSVs!")
