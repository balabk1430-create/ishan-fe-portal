import sqlite3
from datetime import datetime
import pandas as pd
import streamlit as st
from streamlit_js_eval import get_geolocation
from streamlit_autorefresh import st_autorefresh
import folium
from streamlit_folium import st_folium

DB_PATH = "ishan_workflow.db"

def init_gps_table():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fe_live_locations (
            fe_id TEXT PRIMARY KEY,
            fe_name TEXT,
            latitude REAL,
            longitude REAL,
            accuracy REAL,
            status TEXT,
            updated_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def capture_fe_gps(fe_id: str, fe_name: str, status: str = "Active"):
    """Call this inside the Field Engineer's view to capture & save their live GPS."""
    init_gps_table()
    st_autorefresh(interval=30000, key=f"gps_refresh_{fe_id}")

    loc = get_geolocation()
    if loc and "coords" in loc:
        lat = loc["coords"]["latitude"]
        lon = loc["coords"]["longitude"]
        acc = loc["coords"].get("accuracy", 0)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
            INSERT INTO fe_live_locations (fe_id, fe_name, latitude, longitude, accuracy, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fe_id) DO UPDATE SET
                fe_name=excluded.fe_name,
                latitude=excluded.latitude,
                longitude=excluded.longitude,
                accuracy=excluded.accuracy,
                status=excluded.status,
                updated_at=excluded.updated_at
        """, (fe_id, fe_name, lat, lon, acc, status, now))
        conn.commit()
        conn.close()
        st.caption(f"Live GPS synced: {lat:.5f}, {lon:.5f} (Last updated: {now})")
    else:
        st.warning("Please allow Location permission in your browser to sync live GPS.")

def show_live_fe_map():
    """Call this inside your Coordinator/Admin dashboard to view all 62 FEs on a live map."""
    init_gps_table()
    st_autorefresh(interval=30000, key="coordinator_map_refresh")

    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM fe_live_locations ORDER BY updated_at DESC", conn)
    conn.close()

    st.subheader("Field Engineers Live GPS Map")
    if df.empty:
        st.info("No live GPS pings received yet. Engineers must open the portal and allow Location access.")
        return

    center_lat = df["latitude"].mean()
    center_lon = df["longitude"].mean()
    m = folium.Map(location=[center_lat, center_lon], zoom_start=11)

    for _, row in df.iterrows():
        popup_html = (
            f"<b>{row['fe_name']}</b> ({row['fe_id']})<br>"
            f"Status: {row['status']}<br>"
            f"Updated: {row['updated_at']}<br>"
            f"Accuracy: ~{int(row['accuracy'])}m"
        )
        folium.Marker(
            location=[row["latitude"], row["longitude"]],
            popup=folium.Popup(popup_html, max_width=250),
            tooltip=f"{row['fe_name']} ({row['updated_at']})",
            icon=folium.Icon(color="blue", icon="user", prefix="fa"),
        ).add_to(m)

    st_folium(m, width=1100, height=520)
    st.dataframe(df, use_container_width=True)
