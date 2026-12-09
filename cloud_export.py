import io
import pandas as pd

FLOW_SCHEMA_COLUMNS = [
    ("VisitDate", "Visit Date"),
    ("EngineerName", "Engineer Name"),
    ("EmployeeID", "Employee ID"),
    ("Zone", "Zone"),
    ("City", "City"),
    ("ActivityType", "Activity Type"),
    ("CustomerName", "Customer Name"),
    ("TicketNumber", "Ticket Number"),
    ("ServiceID", "Service ID"),
    ("WorkDone", "Work Done"),
    ("Status", "Work Status"),
    ("Latitude", "Latitude"),
    ("Longitude", "Longitude"),
    ("PhotoURL", "Photo URL"),
    ("VisitStartTime", "Visit Start Time"),
    ("VisitEndTime", "Visit End Time"),
]

def format_flow_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame()
    for db_col, flow_col in FLOW_SCHEMA_COLUMNS:
        out[flow_col] = df[db_col].astype(str) if db_col in df.columns else ""
    return out

def to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Report") -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
    return output.getvalue()
