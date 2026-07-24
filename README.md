# AI Attendance System

A modern Flask-based attendance system with face recognition, SQLite storage, and a premium admin dashboard.

## Features
- Admin login and logout
- Student CRUD with photo upload and face encoding
- Webcam-based attendance recognition
- Duplicate attendance prevention
- Daily, monthly, and filtered attendance reports
- CSV and Excel exports
- Responsive Bootstrap 5 UI with dark mode

## Installation
1. Create and activate a virtual environment.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Start the app:
   ```bash
   python app.py
   ```
4. Open http://127.0.0.1:5000
5. Sign in with the default admin credentials:
   - Username: admin
   - Password: admin123

## Project Structure
- app.py: Flask application entry point
- config.py: app configuration
- utils/: reusable modules for database, face detection, face encoding, and attendance management
- templates/: Jinja2 HTML pages
- static/: CSS, JavaScript, and images
- uploads/, encodings/, attendance/, exports/: runtime data directories

## Deployment
For deployment, use a production server such as Gunicorn behind Nginx or a platform like Render, Railway, or Heroku.

## Notes
- The system uses SQLite for ease of deployment.
- Face recognition depends on a camera-enabled browser for live attendance capture.
