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
    if not url or not token or not statements:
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
        timeout=15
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

@st.cache_resource(show_spinner=False)
def pull_turso_once(db_path: str) -> bool:
    """Downloads all tables from Turso in just 2 HTTP calls total per server boot."""
    url, token = _get_turso_creds()
    if not url or not token:
        return False
    res = turso_pipeline([
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
    ])
    if not res:
        return False
    meta_rows = res["results"][0]["response"]["result"]["rows"]
    if not meta_rows:
        return False

    tables = []
    select_stmts = []
    for r in meta_rows:
        tname = _parse_cell(r[0])
        create_sql = _parse_cell(r[1])
        if tname and create_sql:
            tables.append((tname, create_sql))
            select_stmts.append(f"SELECT * FROM [{tname}];")

    # Fetch ALL table contents in ONE single HTTP call
    batch_res = turso_pipeline(select_stmts)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    for idx, (tname, create_sql) in enumerate(tables):
        cur.execute(f"DROP TABLE IF EXISTS [{tname}];")
        cur.execute(create_sql)
        d_rows = batch_res["results"][idx]["response"]["result"]["rows"]
        if d_rows:
            placeholders = ", ".join(["?"] * len(d_rows[0]))
            parsed_rows = [tuple(_parse_cell(c) for c in dr) for dr in d_rows]
            cur.executemany(f"INSERT INTO [{tname}] VALUES ({placeholders})", parsed_rows)
    conn.commit()
    conn.close()
    return True

def push_local_to_turso(db_path: str) -> bool:
    """Pushes all local tables to Turso in a single fast HTTP pipeline batch."""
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

    turso_pipeline(stmts)
    return True
