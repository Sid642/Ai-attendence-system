import hashlib
import sqlite3
from pathlib import Path

from config import DATABASE_PATH, DEFAULT_ADMIN


def get_db():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            roll_no TEXT UNIQUE NOT NULL,
            department TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            photo_path TEXT,
            encoding_path TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'active'
        );

        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            student_name TEXT NOT NULL,
            roll_no TEXT NOT NULL,
            department TEXT NOT NULL,
            attendance_date TEXT NOT NULL,
            check_in TEXT NOT NULL,
            confidence REAL DEFAULT 0.0,
            source TEXT DEFAULT 'camera',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, attendance_date)
        );
        """
    )
    # Ensure students table has password_hash column for student logins
    cur = conn.execute("PRAGMA table_info(students)")
    cols = [r[1] for r in cur.fetchall()]
    if 'password_hash' not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN password_hash TEXT")
    # Ensure students table has username column for self-registration
    if 'username' not in cols:
        conn.execute("ALTER TABLE students ADD COLUMN username TEXT")
        conn.commit()
    conn.commit()
    conn.close()
    seed_admin()


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    return hash_password(password) == password_hash


def seed_admin():
    conn = get_db()
    admin = conn.execute("SELECT id FROM admin WHERE username = ?", (DEFAULT_ADMIN["username"],)).fetchone()
    if not admin:
        conn.execute(
            "INSERT INTO admin (username, password_hash) VALUES (?, ?)",
            (DEFAULT_ADMIN["username"], hash_password(DEFAULT_ADMIN["password"])),
        )
        conn.commit()
    conn.close()


def authenticate_admin(username: str, password: str):
    conn = get_db()
    row = conn.execute("SELECT * FROM admin WHERE username = ?", (username,)).fetchone()
    conn.close()
    if row and verify_password(password, row["password_hash"]):
        return dict(row)
    return None


def authenticate_student(identifier: str, password: str):
    """Authenticate a student by roll number or email."""
    conn = get_db()
    # allow login by username, roll_no, or email
    row = conn.execute(
        "SELECT * FROM students WHERE username = ? OR roll_no = ? OR email = ?", (identifier, identifier, identifier)
    ).fetchone()
    conn.close()
    if row and row["password_hash"] and verify_password(password, row["password_hash"]):
        return dict(row)
    return None
