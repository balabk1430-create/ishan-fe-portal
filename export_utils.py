from io import BytesIO
import pandas as pd

EXPORT_COLUMNS = [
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
    ("Remarks", "Remarks / Cancellation Note"),
    ("Latitude", "Latitude"),
    ("Longitude", "Longitude"),
    ("PhotoURL", "Photo URL"),
    ("VisitStartTime", "Visit Start Time"),
    ("VisitEndTime", "Visit End Time"),
]

def prepare_export_df(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame()
    for db_col, label in EXPORT_COLUMNS:
        if db_col in df.columns:
            out[label] = df[db_col].fillna("").astype(str)
        else:
            out[label] = ""
    return out

def to_excel_bytes(df: pd.DataFrame, sheet_name: str = "Productivity_Details") -> bytes:
    clean_df = prepare_export_df(df)
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        clean_df.to_excel(writer, index=False, sheet_name=sheet_name)
        worksheet = writer.sheets[sheet_name]
        for idx, col in enumerate(clean_df.columns, 1):
            max_len = max(clean_df[col].astype(str).map(len).max() if not clean_df.empty else 10, len(col)) + 3
            col_letter = worksheet.cell(row=1, column=idx).column_letter
            worksheet.column_dimensions[col_letter].width = min(max_len, 45)
    return output.getvalue()

def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return prepare_export_df(df).to_csv(index=False).encode("utf-8")
