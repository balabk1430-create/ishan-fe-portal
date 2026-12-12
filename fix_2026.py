import os, sqlite3, hashlib, pandas as pd

pwd = "Ishan@2026"
h = hashlib.sha256(pwd.encode("utf-8")).hexdigest()

for root, _, files in os.walk("."):
    for f in files:
        path = os.path.join(root, f)
        if f.endswith(".db"):
            conn = sqlite3.connect(path)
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
                if "Password" in cols:
                    cur.execute(f"UPDATE [{t}] SET Password = ?;", (h,))
                if "Active" in cols:
                    cur.execute(f"UPDATE [{t}] SET Active = 1;")
            conn.commit()
            conn.close()
            print("UPDATED DB:", path)
        elif f.endswith(".csv"):
            try:
                df = pd.read_csv(path, dtype=str)
                if "PlainPassword" in df.columns:
                    df["PlainPassword"] = pwd
                    if "Active" in df.columns:
                        df["Active"] = "1"
                    df.to_csv(path, index=False)
                    print("UPDATED CSV:", path)
            except Exception:
                pass
