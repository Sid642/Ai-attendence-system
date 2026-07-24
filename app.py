import base64
import os
import pickle
from datetime import datetime
from functools import wraps
from io import BytesIO

try:
    import cv2
except Exception:
    cv2 = None
try:
    import numpy as np
except Exception:
    np = None
from flask import Flask, redirect, render_template, request, session, jsonify, url_for, flash, send_file
from werkzeug.utils import secure_filename

from config import BASE_DIR, UPLOAD_FOLDER, ENCODINGS_FOLDER
from utils.attendance_manager import export_csv_file, export_excel_file, get_recent_attendance, get_todays_attendance, mark_attendance, get_monthly_summary
from utils.database import authenticate_admin, get_db, init_db
def _get_face_detector():
    from utils.face_detector import detect_faces, get_face_quality
    return detect_faces, get_face_quality


def _get_face_encoder_funcs():
    from utils.face_encoder import encode_image, load_all_encodings, load_encoding, save_encoding
    return encode_image, load_all_encodings, load_encoding, save_encoding

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")

init_db()


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session and "student_id" not in session:
            return redirect(url_for("login"))
        return func(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = authenticate_admin(username, password)
        if admin:
            session["admin_id"] = admin["id"]
            session["username"] = admin["username"]
            return redirect(url_for("dashboard"))

        # Try student login (use roll_no or email as username)
        from utils.database import authenticate_student
        student = authenticate_student(username, password)
        if student:
            session["student_id"] = student["id"]
            session["username"] = student["name"]
            return redirect(url_for("attendance"))

        flash("Invalid credentials. Please try again.", "danger")
    return render_template("login.html")


@app.route('/register', methods=['GET', 'POST'])
def register():
    # Student self-registration
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        username = request.form.get('username','').strip()
        roll_no = request.form.get('roll_no','').strip()
        department = request.form.get('department','').strip()
        email = request.form.get('email','').strip()
        password = request.form.get('password','')
        confirm = request.form.get('confirm','')

        if not all([name, username, roll_no, department, password]):
            flash('All fields except email are required.', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')
        from utils.database import hash_password, get_db
        conn = get_db()
        # check uniqueness
        exists = conn.execute('SELECT id FROM students WHERE username = ? OR roll_no = ? OR email = ?', (username, roll_no, email)).fetchone()
        if exists:
            conn.close()
            flash('A student with that username, roll number or email already exists.', 'danger')
            return render_template('register.html')

        pwd_hash = hash_password(password)
        conn.execute('INSERT INTO students (name, username, roll_no, department, email, password_hash, status) VALUES (?, ?, ?, ?, ?, ?, "active")',
                     (name, username, roll_no, department, email, pwd_hash))
        student_id = conn.execute('SELECT last_insert_rowid() AS id').fetchone()['id']
        conn.commit()
        conn.close()

        session['student_id'] = student_id
        session['username'] = name
        flash('Registration successful. Capture your face to complete attendance setup.', 'success')
        return redirect(url_for('capture_face'))

    return render_template('register.html')


@app.route('/capture-face')
@login_required
def capture_face():
    if 'student_id' not in session:
        flash('Face capture is only available to students.', 'warning')
        return redirect(url_for('dashboard'))
    return render_template('capture_face.html')


@app.route('/api/register_face', methods=['POST'])
@login_required
def register_face():
    if 'student_id' not in session:
        return jsonify({'success': False, 'message': 'Student login required.'}), 403
    payload = request.get_json(silent=True) or {}
    image_data = payload.get('image', '')
    if not image_data:
        return jsonify({'success': False, 'message': 'No image supplied.'}), 400

    try:
        header, encoded = image_data.split(',', 1)
        image_bytes = base64.b64decode(encoded)
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        os.makedirs(ENCODINGS_FOLDER, exist_ok=True)
        image_path = os.path.join(UPLOAD_FOLDER, f"student_{session['student_id']}_capture.jpg")
        with open(image_path, 'wb') as handle:
            handle.write(image_bytes)
        encode_image, _load_all, _load_encoding, save_encoding = _get_face_encoder_funcs()
        encoding = encode_image(image_path)
        encoding_path = os.path.join(ENCODINGS_FOLDER, f"student_{session['student_id']}.pkl")
        save_encoding(session['student_id'], encoding, encoding_path)
        conn = get_db()
        conn.execute('UPDATE students SET photo_path = ?, encoding_path = ? WHERE id = ?', (image_path, encoding_path, session['student_id']))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Face registered successfully.'})
    except Exception as exc:
        return jsonify({'success': False, 'message': f'Face registration failed: {exc}'}), 500


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "admin_id" in session:
            return func(*args, **kwargs)
        if "student_id" in session:
            return redirect(url_for("attendance"))
        return redirect(url_for("login"))
    return wrapper


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def index():
    root_index = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(root_index):
        return send_file(root_index)
    # fallback: require login and redirect to dashboard
    if "admin_id" not in session and "student_id" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
@admin_required
def dashboard():
    conn = get_db()
    total_students = conn.execute("SELECT COUNT(*) AS count FROM students WHERE status = 'active'").fetchone()["count"]
    today = datetime.now().strftime("%Y-%m-%d")
    todays_attendance = conn.execute("SELECT COUNT(*) AS count FROM attendance WHERE attendance_date = ?", (today,)).fetchone()["count"]
    present_count = todays_attendance
    absent_count = max(total_students - present_count, 0)
    recent_records = get_recent_attendance(6)
    conn.close()
    return render_template(
        "dashboard.html",
        total_students=total_students,
        todays_attendance=todays_attendance,
        present_count=present_count,
        absent_count=absent_count,
        recent_records=recent_records,
    )


@app.route("/students", methods=["GET", "POST"])
@admin_required
def students():
    conn = get_db()
    query = request.args.get("q", "")
    if query:
        rows = conn.execute(
            "SELECT * FROM students WHERE name LIKE ? OR roll_no LIKE ? OR department LIKE ? ORDER BY created_at DESC",
            (f"%{query}%", f"%{query}%", f"%{query}%"),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM students ORDER BY created_at DESC").fetchall()
    conn.close()
    return render_template("students.html", students=rows, query=query)


@app.route("/students/add", methods=["POST"])
@admin_required
def add_student():
    name = request.form.get("name", "").strip()
    roll_no = request.form.get("roll_no", "").strip()
    department = request.form.get("department", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()

    if not all([name, roll_no, department]):
        flash("Name, roll number, and department are required.", "danger")
        return redirect(url_for("students"))

    conn = get_db()
    existing = conn.execute("SELECT id FROM students WHERE roll_no = ?", (roll_no,)).fetchone()
    if existing:
        conn.close()
        flash("Roll number already exists.", "danger")
        return redirect(url_for("students"))

    conn.execute(
        "INSERT INTO students (name, roll_no, department, email, phone, status) VALUES (?, ?, ?, ?, ?, 'active')",
        (name, roll_no, department, email, phone),
    )
    student_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    conn.commit()
    conn.close()
    # handle optional password for student login
    student_password = request.form.get('password')
    if student_password:
        from utils.database import hash_password
        pwd_hash = hash_password(student_password)
        conn = get_db()
        conn.execute("UPDATE students SET password_hash = ? WHERE id = ?", (pwd_hash, student_id))
        conn.commit()
        conn.close()
    uploaded_file = request.files.get("photo")
    if uploaded_file and uploaded_file.filename:
        filename = f"student_{student_id}{os.path.splitext(uploaded_file.filename)[1]}"
        path = os.path.join(UPLOAD_FOLDER, filename)
        uploaded_file.save(path)
        try:
            encode_image, _load_all, _load_encoding, save_encoding = _get_face_encoder_funcs()
            encoding = encode_image(path)
            encoding_path = os.path.join(ENCODINGS_FOLDER, f"student_{student_id}.pkl")
            save_encoding(student_id, encoding, encoding_path)
            conn = get_db()
            conn.execute(
                "UPDATE students SET photo_path = ?, encoding_path = ? WHERE id = ?",
                (path, encoding_path, student_id),
            )
            conn.commit()
            conn.close()
            flash("Student added and face encoding generated.", "success")
        except Exception as exc:
            flash(f"Face encoding failed: {exc}", "warning")
    else:
        flash("Student added successfully. Upload a photo to generate face encodings.", "info")

    return redirect(url_for("students"))


@app.route("/students/update/<int:student_id>", methods=["POST"])
@admin_required
def update_student(student_id):
    name = request.form.get("name", "").strip()
    roll_no = request.form.get("roll_no", "").strip()
    department = request.form.get("department", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()

    conn = get_db()
    conn.execute(
        "UPDATE students SET name = ?, roll_no = ?, department = ?, email = ?, phone = ?, updated_at = ? WHERE id = ?",
        (name, roll_no, department, email, phone, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), student_id),
    )
    conn.commit()
    conn.close()

    uploaded_file = request.files.get("photo")
    if uploaded_file and uploaded_file.filename:
        filename = f"student_{student_id}{os.path.splitext(uploaded_file.filename)[1]}"
        path = os.path.join(UPLOAD_FOLDER, filename)
        uploaded_file.save(path)
        try:
            encode_image, _load_all, _load_encoding, save_encoding = _get_face_encoder_funcs()
            encoding = encode_image(path)
            encoding_path = os.path.join(ENCODINGS_FOLDER, f"student_{student_id}.pkl")
            save_encoding(student_id, encoding, encoding_path)
            conn = get_db()
            conn.execute(
                "UPDATE students SET photo_path = ?, encoding_path = ? WHERE id = ?",
                (path, encoding_path, student_id),
            )
            conn.commit()
            conn.close()
            flash("Student updated and face encoding refreshed.", "success")
        except Exception as exc:
            flash(f"Face encoding refresh failed: {exc}", "warning")
    else:
        flash("Student updated successfully.", "success")

    return redirect(url_for("students"))


@app.route("/students/delete/<int:student_id>")
@admin_required
def delete_student(student_id):
    conn = get_db()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.execute("DELETE FROM attendance WHERE student_id = ?", (student_id,))
    conn.commit()
    conn.close()
    flash("Student deleted successfully.", "success")
    return redirect(url_for("students"))


@app.route("/attendance")
@login_required
def attendance():
    selected_date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    student_filter = request.args.get("student", "")
    conn = get_db()
    is_student = 'student_id' in session
    student_info = None
    if is_student:
        student_id = session['student_id']
        student_info = conn.execute("SELECT id,name,roll_no,department FROM students WHERE id = ?", (student_id,)).fetchone()
        rows = conn.execute(
            "SELECT * FROM attendance WHERE student_id = ? ORDER BY attendance_date DESC, created_at DESC",
            (student_id,),
        ).fetchall()
        # compute basic summary
        total_present = conn.execute("SELECT COUNT(*) AS cnt FROM attendance WHERE student_id = ?", (student_id,)).fetchone()["cnt"]
        # total possible days could be number of distinct attendance dates in DB or class days; we'll use distinct attendance_date count
        distinct_days = conn.execute("SELECT COUNT(DISTINCT attendance_date) AS cnt FROM attendance").fetchone()["cnt"]
        attendance_percentage = round((total_present / distinct_days * 100), 2) if distinct_days else 0.0
        students = []
        conn.close()
        return render_template("attendance.html", records=rows, selected_date=selected_date, student_filter=student_filter, students=students, is_student=True, student_info=student_info, total_present=total_present, attendance_percentage=attendance_percentage)

    # admin / generic view
    if student_filter:
        rows = conn.execute(
            "SELECT * FROM attendance WHERE attendance_date = ? AND student_name LIKE ? ORDER BY created_at DESC",
            (selected_date, f"%{student_filter}%"),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM attendance WHERE attendance_date = ? ORDER BY created_at DESC",
            (selected_date,),
        ).fetchall()
    students = conn.execute("SELECT id, name, roll_no FROM students WHERE status = 'active' ORDER BY name").fetchall()
    conn.close()
    return render_template("attendance.html", records=rows, selected_date=selected_date, student_filter=student_filter, students=students, is_student=False)



@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    # Profile is for students only
    if 'student_id' not in session:
        flash('Profile is available to students only.', 'warning')
        return redirect(url_for('dashboard'))

    student_id = session['student_id']
    conn = get_db()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()
    if not student:
        conn.close()
        flash('Student record not found.', 'danger')
        return redirect(url_for('login'))

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'update_profile':
            name = request.form.get('name','').strip()
            department = request.form.get('department','').strip()
            email = request.form.get('email','').strip()
            phone = request.form.get('phone','').strip()
            conn.execute('UPDATE students SET name=?, department=?, email=?, phone=?, updated_at=? WHERE id=?',
                         (name, department, email, phone, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), student_id))
            conn.commit()
            flash('Profile updated.', 'success')
        elif action == 'change_password':
            current = request.form.get('current_password','')
            newp = request.form.get('new_password','')
            confirm = request.form.get('confirm_password','')
            from utils.database import verify_password, hash_password
            stored = student['password_hash'] or ''
            if not verify_password(current, stored):
                flash('Current password is incorrect.', 'danger')
            elif newp != confirm:
                flash('New passwords do not match.', 'danger')
            elif len(newp) < 6:
                flash('New password must be at least 6 characters.', 'danger')
            else:
                conn.execute('UPDATE students SET password_hash=? WHERE id=?', (hash_password(newp), student_id))
                conn.commit()
                flash('Password changed successfully.', 'success')

        student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()
    conn.close()
    return render_template('profile.html', student=student)


@app.route("/reports")
@admin_required
def reports():
    conn = get_db()
    all_students = conn.execute("SELECT COUNT(*) AS count FROM students WHERE status = 'active'").fetchone()["count"]
    today = datetime.now().strftime("%Y-%m-%d")
    today_present = conn.execute("SELECT COUNT(*) AS count FROM attendance WHERE attendance_date = ?", (today,)).fetchone()["count"]
    today_absent = max(all_students - today_present, 0)
    monthly_summary = get_monthly_summary(6)
    conn.close()
    attendance_percentage = round((today_present / all_students * 100), 2) if all_students else 0.0
    return render_template(
        "reports.html",
        all_students=all_students,
        today_present=today_present,
        today_absent=today_absent,
        attendance_percentage=attendance_percentage,
        monthly_summary=monthly_summary,
    )


@app.route("/api/recognize", methods=["POST"])
@login_required
def recognize():
    payload = request.get_json(silent=True) or {}
    image_data = payload.get("image", "")
    if not image_data:
        return jsonify({"success": False, "message": "No image supplied."}), 400

    try:
        header, encoded = image_data.split(",", 1)
        image_bytes = base64.b64decode(encoded)
        if np is None or cv2 is None:
            return jsonify({"success": False, "message": "Server missing numpy/opencv dependencies."}), 500
        nparr = np.frombuffer(image_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Unable to decode image.")

        known_people = []
        conn = get_db()
        students = conn.execute("SELECT * FROM students WHERE status = 'active' ORDER BY id").fetchall()
        conn.close()
        for student in students:
            if student["encoding_path"] and os.path.exists(student["encoding_path"]):
                with open(student["encoding_path"], "rb") as handle:
                    encoding = pickle.load(handle)
                known_people.append({
                    "student_id": student["id"],
                    "name": student["name"],
                    "roll_no": student["roll_no"],
                    "department": student["department"],
                    "encoding": encoding,
                })

        if not known_people:
            return jsonify({"success": False, "message": "No registered students with encodings found."}), 404

        detect_faces, get_face_quality = _get_face_detector()
        detected_faces = detect_faces(frame)
        if not detected_faces:
            return jsonify({"success": False, "message": "No face detected in the frame."}), 200

        results = []
        for face_location in detected_faces:
            face_quality, quality_score = get_face_quality(frame, face_location)
            if not face_quality:
                continue
            try:
                face_encoding = encode_image_from_frame(frame, face_location)
            except Exception:
                continue
            matched = None
            best_distance = 1.0
            for person in known_people:
                from face_recognition import face_distance
                distances = face_distance([person["encoding"]], face_encoding)
                distance = float(distances[0])
                if distance < best_distance and distance < 0.45:
                    best_distance = distance
                    matched = person
            if matched:
                mark_attendance(
                    matched["student_id"],
                    matched["name"],
                    matched["roll_no"],
                    matched["department"],
                    round((1 - best_distance) * 100, 2),
                    "camera",
                )
                results.append({
                    "name": matched["name"],
                    "roll_no": matched["roll_no"],
                    "department": matched["department"],
                    "confidence": round((1 - best_distance) * 100, 2),
                    "quality": round(quality_score, 2),
                })

        return jsonify({"success": True, "recognized": results, "count": len(results)})
    except Exception as exc:
        return jsonify({"success": False, "message": f"Recognition error: {exc}"}), 500


@app.route("/api/export/csv")
@admin_required
def export_csv():
    output_path = export_csv_file()
    return send_file(output_path, as_attachment=True, download_name="attendance.csv")


@app.route("/api/export/excel")
@admin_required
def export_excel():
    output_path = export_excel_file()
    return send_file(output_path, as_attachment=True, download_name="attendance.xlsx")


def encode_image_from_frame(frame, face_location):
    if cv2 is None:
        raise RuntimeError("OpenCV is not available in the server environment.")
    from face_recognition import face_encodings
    top, right, bottom, left = face_location
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    encodings = face_encodings(rgb, [face_location])
    if not encodings:
        raise ValueError("Unable to encode the detected face.")
    return encodings[0]


@app.route('/__debug_admins')
def debug_admins():
    # Temporary debug endpoint: shows admin users when running in debug and from localhost
    if not app.debug:
        return jsonify({"error": "disabled"}), 403
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "forbidden"}), 403
    conn = get_db()
    rows = conn.execute("SELECT id, username, created_at FROM admin ORDER BY id").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run the AI Attendance Flask app")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "5000")))
    parser.add_argument("--debug", action="store_true", default=True)
    args = parser.parse_args()
    app.run(debug=args.debug, host=args.host, port=args.port)
