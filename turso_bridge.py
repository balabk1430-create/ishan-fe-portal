import os
import sqlite3
import requests
import streamlit as st

def _get_turso_creds():
    url, token = "", ""
    try:
        url = str(st.secrets.get("TURSO_DATABASE_URL", "")).strip()
        token = str(st.secrets.get("TURSO_AUTH_TOKEN", "")).strip()
    except Exception:
        pass
    if not url:
        url = os.getenv("TURSO_DATABASE_URL", "").strip()
    if not token:
        token = os.getenv("TURSO_AUTH_TOKEN", "").strip()
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    return url.rstrip("/"), token

def turso_pipeline(statements: list):
    url, token = _get_turso_creds()
    if not url or not token:
        return None
    reqs = []
    for s in statements:
        if isinstance(s, str):
            reqs.append({"type": "execute", "stmt": {"sql": s}})
        else:
            sql, params = s
            args = []
            for p in params:
                if p is None:
                    args.append({"type": "null"})
                elif isinstance(p, bool):
                    args.append({"type": "integer", "value": "1" if p else "0"})
                elif isinstance(p, int):
                    args.append({"type": "integer", "value": str(p)})
                elif isinstance(p, float):
                    args.append({"type": "float", "value": p})
                else:
                    args.append({"type": "text", "value": str(p)})
            reqs.append({"type": "execute", "stmt": {"sql": sql, "args": args}})
    reqs.append({"type": "close"})
    resp = requests.post(
        f"{url}/v2/pipeline",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"requests": reqs},
        timeout=20
    )
    resp.raise_for_status()
    return resp.json()

def _parse_cell(cell):
    t = cell.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(cell["value"])
    if t == "float":
        return float(cell["value"])
    return cell.get("value")

def pull_turso_to_local(db_path: str):
    """Downloads all tables and rows from Turso into local SQLite when container starts."""
    url, token = _get_turso_creds()
    if not url or not token:
        return False
    res = turso_pipeline([
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
    ])
    if not res:
        return False
    rows = res["results"][0]["response"]["result"]["rows"]
    if not rows:
        return False  # Turso is empty; let local seed upload first

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    for r in rows:
        tname = _parse_cell(r[0])
        create_sql = _parse_cell(r[1])
        if not tname or not create_sql:
            continue
        cur.execute(f"DROP TABLE IF EXISTS [{tname}];")
        cur.execute(create_sql)
        data_res = turso_pipeline([f"SELECT * FROM [{tname}];"])
        d_rows = data_res["results"][0]["response"]["result"]["rows"]
        if d_rows:
            cols_count = len(d_rows[0])
            placeholders = ", ".join(["?"] * cols_count)
            parsed_rows = [tuple(_parse_cell(c) for c in dr) for dr in d_rows]
            cur.executemany(f"INSERT INTO [{tname}] VALUES ({placeholders})", parsed_rows)
    conn.commit()
    conn.close()
    return True

def push_local_to_turso(db_path: str):
    """Uploads local SQLite tables and rows to Turso so cloud state stays permanently saved."""
    url, token = _get_turso_creds()
    if not url or not token or not os.path.exists(db_path):
        return False
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    tables = cur.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
    ).fetchall()

    stmts = []
    for tname, create_sql in tables:
        stmts.append(f"DROP TABLE IF EXISTS [{tname}];")
        stmts.append(create_sql)
        rows = cur.execute(f"SELECT * FROM [{tname}];").fetchall()
        for r in rows:
            placeholders = ", ".join(["?"] * len(r))
            stmts.append((f"INSERT INTO [{tname}] VALUES ({placeholders})", list(r)))
    conn.close()

    # Send in batches of 80 statements
    for i in range(0, len(stmts), 80):
        turso_pipeline(stmts[i:i+80])
    return True
