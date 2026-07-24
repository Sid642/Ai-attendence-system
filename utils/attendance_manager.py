import csv
import os
from datetime import datetime, timedelta

import pandas as pd

from config import ATTENDANCE_FOLDER, EXPORTS_FOLDER
from utils.database import get_db


def mark_attendance(student_id: int, student_name: str, roll_no: str, department: str, confidence: float, source: str = "camera"):
    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    now = datetime.now().strftime("%H:%M:%S")
    existing = conn.execute(
        "SELECT id FROM attendance WHERE student_id = ? AND attendance_date = ?",
        (student_id, today),
    ).fetchone()
    if existing:
        conn.close()
        return False

    try:
        conn.execute(
            "INSERT INTO attendance (student_id, student_name, roll_no, department, attendance_date, check_in, confidence, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (student_id, student_name, roll_no, department, today, now, confidence, source),
        )
        conn.commit()
        conn.close()
        return True
    except Exception:
        conn.rollback()
        conn.close()
        return False


def get_todays_attendance():
    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    rows = conn.execute("SELECT * FROM attendance WHERE attendance_date = ? ORDER BY created_at DESC", (today,)).fetchall()
    conn.close()
    return rows


def get_recent_attendance(limit: int = 10):
    conn = get_db()
    rows = conn.execute("SELECT * FROM attendance ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return rows


def get_monthly_summary(months: int = 6):
    conn = get_db()
    rows = []
    for offset in range(months):
        month = (datetime.now() - timedelta(days=30 * offset)).strftime("%Y-%m")
        count = conn.execute("SELECT COUNT(*) AS count FROM attendance WHERE substr(attendance_date, 1, 7) = ?", (month,)).fetchone()["count"]
        rows.append({"month": month, "count": count})
    conn.close()
    return list(reversed(rows))


def export_csv_file():
    conn = get_db()
    rows = conn.execute("SELECT * FROM attendance ORDER BY attendance_date DESC, created_at DESC").fetchall()
    conn.close()
    output_path = os.path.join(EXPORTS_FOLDER, "attendance.csv")
    with open(output_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["id", "student_id", "student_name", "roll_no", "department", "attendance_date", "check_in", "confidence", "source", "created_at"])
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))
    return output_path


def export_excel_file():
    conn = get_db()
    rows = conn.execute("SELECT * FROM attendance ORDER BY attendance_date DESC, created_at DESC").fetchall()
    conn.close()
    output_path = os.path.join(EXPORTS_FOLDER, "attendance.xlsx")
    df = pd.DataFrame([dict(row) for row in rows])
    df.to_excel(output_path, index=False)
    return output_path
