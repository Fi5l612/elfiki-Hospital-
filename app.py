# =====================================================
# app.py — Flask backend for Elfiki-hospital (مستشفى الفكي)
#
# Works with the hospital_db database from sql/schema_eer.sql
# plus the website add-on in sql/website_addon.sql.
#
# Run it with:   python app.py
# Then open:     http://127.0.0.1:5000
# =====================================================

import hashlib
import hmac
import json
import os
import re
import secrets
import urllib.error
import urllib.request
from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import (Flask, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
import mysql.connector
from mysql.connector import errorcode

from translations import DB_VALUES_AR, JS_KEYS, TRANSLATIONS

# -----------------------------------------------------
# SETTINGS — override via environment variables (see .env.example)
# -----------------------------------------------------
def load_env_file():
    """
    Read KEY=VALUE lines from a .env file next to app.py, if there is one.
    Settings already exported in the terminal win over the file.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                value = value.strip().strip('"').strip("'")
                if value:
                    os.environ.setdefault(key.strip(), value)
    except FileNotFoundError:
        pass


load_env_file()

DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "3306"))
DB_USER = os.environ.get("DB_USER", "hospital")          # dedicated MySQL user created in sql/website_addon.sql
DB_PASSWORD = os.environ.get("DB_PASSWORD", "Hospital#2026")
DB_NAME = os.environ.get("DB_NAME", "hospital_db")

# Your database holds more than one hospital; this is the one the website shows.
HOSPITAL_ID = int(os.environ.get("HOSPITAL_ID", "1"))

# Every employee's starting password (each employee can change it from their dashboard)
DEFAULT_PASSWORD = "pass123"
MIN_PASSWORD_LENGTH = 8

# Wrong passwords: after 5 failures from the same address, wait 10 minutes
MAX_LOGIN_FAILURES = 5
LOGIN_LOCK_MINUTES = 10

# How far ahead people can book
APPT_MAX_DAYS = 90
VISIT_MAX_DAYS = 30
# Clinics are closed on Friday and Saturday (Python: Monday = 0 ... Friday = 4, Saturday = 5).
# Visits to admitted patients are allowed every day.
CLINIC_CLOSED_DAYS = {4, 5}

# ElevenLabs (AI reader). Get a key at elevenlabs.io and set it before starting the app:
#   export ELEVENLABS_API_KEY="your-key"      (Linux / Mac)
# Without a key, the site uses the browser's built-in voice instead.
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"     # any voice ID from your ElevenLabs account
ELEVENLABS_MODEL = "eleven_multilingual_v2"      # this model speaks Arabic and English


def make_slots(start, end, minutes=30):
    """List of 'HH:MM' times from start up to (not including) end."""
    slots = []
    current = datetime.combine(date.today(), start)
    stop = datetime.combine(date.today(), end)
    while current < stop:
        slots.append(current.strftime("%H:%M"))
        current += timedelta(minutes=minutes)
    return slots


# Appointments: 8:00 AM to 2:00 PM, one every 30 minutes (last one starts 1:30 PM)
APPOINTMENT_SLOTS = make_slots(time(8, 0), time(14, 0))
# Visits: 10:00 AM – 1:00 PM and 4:00 PM – 8:00 PM, in 30-minute slots
VISIT_SLOTS = make_slots(time(10, 0), time(13, 0)) + make_slots(time(16, 0), time(20, 0))
MAX_VISITORS_PER_SLOT = 2

# What HR can choose when hiring: type -> (emp_type in your design, role on the website)
HIRE_TYPES = {
    "DOCTOR": ("MEDICAL", "DOCTOR"),
    "MEDICAL": ("MEDICAL", "STAFF"),
    "PHARMACIST": ("NON_MEDICAL", "PHARMACIST"),
    "HR": ("NON_MEDICAL", "HR"),
    "STAFF": ("NON_MEDICAL", "STAFF"),
}

# -----------------------------------------------------
# Create the Flask app
# -----------------------------------------------------
app = Flask(__name__)


def load_secret_key():
    """
    Flask signs the login session with this key, so it must be secret.
    Order: the SECRET_KEY environment variable, else the .secret_key file next to app.py.
    If neither exists, a random key is made once and saved in .secret_key.
    """
    key = os.environ.get("SECRET_KEY", "").strip()
    if key:
        return key
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".secret_key")
    try:
        with open(path) as f:
            key = f.read().strip()
    except FileNotFoundError:
        key = ""
    if not key:
        key = secrets.token_hex(32)
        # 0o600 = only your user can read the file
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(key)
    return key


app.secret_key = load_secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


@app.after_request
def set_security_headers(response):
    """Apply baseline HTTP hardening headers to all responses."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


# =====================================================
# DATABASE HELPERS
# =====================================================
def get_db():
    """Return a new connection to the MySQL database."""
    return mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
    )


def run_query(sql, values=(), fetch=False):
    """
    Run one SQL statement.
    - sql:    the SQL text, using %s for every value
    - values: the values that replace each %s (this keeps us safe from SQL injection)
    - fetch:  True  -> return the rows (for SELECT)
              False -> save the changes (for INSERT / UPDATE / DELETE)
    """
    conn = get_db()
    cursor = conn.cursor(dictionary=True)  # rows look like {"name": "..."}
    try:
        cursor.execute(sql, values)
        if fetch:
            return cursor.fetchall()
        conn.commit()
        return None
    finally:
        cursor.close()
        conn.close()


def log_event(event, actor_name, emp_id=None, details=None):
    """Write one line to the activity_log table (who did what, and when)."""
    try:
        run_query(
            "INSERT INTO activity_log (event_type, emp_id, actor_name, details, ip_address) "
            "VALUES (%s, %s, %s, %s, %s)",
            (event, emp_id, actor_name[:120], (details or "")[:255], request.remote_addr),
        )
    except mysql.connector.Error as err:
        # A logging problem should never stop the booking itself
        app.logger.warning("Could not write to activity_log: %s", err)


# Display brand defaults when the database still stores legacy placeholder values
BRAND_NAME = "Elfiki-hospital"
BRAND_EMAIL = "info@elfiki-hospital.sa"
BRAND_ADDRESS = "Shaqra, Saudi Arabia"


def get_hospital():
    """This hospital's name and contact details."""
    rows = run_query(
        "SELECT hospital_id, name AS hospital_name, phone, email, address "
        "FROM hospital WHERE hospital_id = %s",
        (HOSPITAL_ID,),
        fetch=True,
    )
    if not rows:
        return {"hospital_name": BRAND_NAME, "phone": "+966 11 000 0000", "email": BRAND_EMAIL, "address": BRAND_ADDRESS}
    info = dict(rows[0])
    # Replace legacy placeholder naming/city seamlessly without requiring a destructive DB migration
    if not info.get("hospital_name") or info["hospital_name"] == "projHospital":
        info["hospital_name"] = BRAND_NAME
    if not info.get("email") or info["email"] == "info@projhospital.example":
        info["email"] = BRAND_EMAIL
    if not info.get("address") or info["address"] == "Riyadh, Saudi Arabia":
        info["address"] = BRAND_ADDRESS
    return info


def get_doctors():
    """Doctors in the specialist clinics (the ones patients can book)."""
    return run_query(
        "SELECT e.emp_id, e.full_name, e.dept_id, d.name AS dept_name, m.specialty "
        "FROM employee e "
        "JOIN medical_staff m ON m.emp_id = e.emp_id "
        "JOIN department d    ON d.dept_id = e.dept_id "
        "WHERE d.hospital_id = %s AND d.type = 'Specialty' AND e.role = 'DOCTOR' AND e.is_active = 1 "
        "ORDER BY d.name, e.full_name",
        (HOSPITAL_ID,),
        fetch=True,
    )


# =====================================================
# LANGUAGE HELPERS
# =====================================================
def get_lang():
    """The visitor's language ('en' or 'ar'), saved in a cookie."""
    lang = request.cookies.get("lang", "en")
    return lang if lang in TRANSLATIONS else "en"


def t(key, **values):
    """Translate a text key. Example: t('hired', name='Ali', id=5, pw='pass123')."""
    text = TRANSLATIONS[get_lang()].get(key) or TRANSLATIONS["en"].get(key, key)
    return text.format(**values) if values else text


def tr(value):
    """Translate a value that comes from the database (department, specialty...)."""
    if value is None:
        return ""
    return DB_VALUES_AR.get(value, value) if get_lang() == "ar" else value


def hhmm(value):
    """MySQL gives TIME as timedelta and DATETIME as datetime. Turn either into 'HH:MM'."""
    if isinstance(value, timedelta):
        minutes = int(value.total_seconds()) // 60
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if isinstance(value, (datetime, time)):
        return value.strftime("%H:%M")
    return str(value)[:5]


def time_label(hm):
    """'13:30' -> '1:30 PM' (or '1:30 م' in Arabic)."""
    hour, minute = map(int, hm.split(":"))
    if get_lang() == "ar":
        suffix = "ص" if hour < 12 else "م"
    else:
        suffix = "AM" if hour < 12 else "PM"
    return f"{(hour % 12) or 12}:{minute:02d} {suffix}"


# =====================================================
# SMALL CHECKS
# =====================================================
def phone_ok(phone):
    """At least 10 digits (spaces, +, - and brackets are allowed)."""
    digits = re.sub(r"\D", "", phone)
    return bool(re.fullmatch(r"[0-9+\-\s()]+", phone)) and 10 <= len(digits) <= 15


def parse_day(value):
    """'2026-12-01' -> date, or None if it isn't a valid date."""
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def is_past(day, hm):
    """True if the time hm on that day has already passed."""
    return datetime.combine(day, time.fromisoformat(hm)) <= datetime.now()


def appointment_day_error(day):
    """The error message for an appointment date, or None if the date is fine."""
    if day < date.today():
        return t("past_date")
    if day > date.today() + timedelta(days=APPT_MAX_DAYS):
        return t("too_far", days=APPT_MAX_DAYS)
    if day.weekday() in CLINIC_CLOSED_DAYS:
        return t("clinic_closed")
    return None


def visit_day_error(day):
    """The error message for a visit date, or None if the date is fine."""
    if day < date.today():
        return t("past_date")
    if day > date.today() + timedelta(days=VISIT_MAX_DAYS):
        return t("too_far", days=VISIT_MAX_DAYS)
    return None


def js_weekdays(python_days):
    """Python counts Monday = 0, JavaScript counts Sunday = 0. Used by the calendar."""
    return ",".join(str((d + 1) % 7) for d in sorted(python_days))


# =====================================================
# SECURITY HELPERS
# =====================================================
def csrf_token():
    """
    A random code kept in the session and put in every form.
    A POST without the right code is refused, so another website
    can't send forms (like "kick employee") in a logged-in user's name.
    """
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


@app.before_request
def check_csrf():
    if request.method != "POST":
        return None
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    expected = session.get("csrf", "")
    if sent and expected and hmac.compare_digest(sent, expected):
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="csrf"), 400
    flash(t("csrf_failed"), "error")
    back = request.path if request.path in ("/appointment", "/visit") else url_for("employees")
    return redirect(back)


# Failed logins per address: {ip: [time of each failure]}. Kept in memory only.
LOGIN_FAILURES = {}


def login_locked():
    """True if this address had too many wrong passwords in the last few minutes."""
    since = datetime.now() - timedelta(minutes=LOGIN_LOCK_MINUTES)
    recent = [moment for moment in LOGIN_FAILURES.get(request.remote_addr, []) if moment > since]
    LOGIN_FAILURES[request.remote_addr] = recent
    return len(recent) >= MAX_LOGIN_FAILURES


def note_login_failure():
    LOGIN_FAILURES.setdefault(request.remote_addr, []).append(datetime.now())


def password_matches(password_hash, password):
    """Check a password. No hash saved yet means the employee still has the default password."""
    if password_hash:
        return check_password_hash(password_hash, password)
    return hmac.compare_digest(password.encode(), DEFAULT_PASSWORD.encode())


# =====================================================
# STAFF LOGIN HELPERS
# =====================================================
def current_user():
    """The logged-in employee, or None. Kicked employees are logged out automatically."""
    emp_id = session.get("emp_id")
    if not emp_id:
        return None
    rows = run_query(
        "SELECT e.emp_id, e.full_name, e.role, e.dept_id FROM employee e "
        "JOIN department d ON d.dept_id = e.dept_id "
        "WHERE e.emp_id = %s AND e.is_active = 1 AND d.hospital_id = %s",
        (emp_id, HOSPITAL_ID),
        fetch=True,
    )
    if not rows:
        session.clear()
        return None
    return rows[0]


def roles_required(*roles):
    """Put @roles_required('HR', 'CEO') above a route to allow only those roles."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                flash(t("login_required"), "error")
                return redirect(url_for("employees"))
            if user["role"] not in roles:
                flash(t("no_permission"), "error")
                return redirect(url_for("employees"))
            return view(user, *args, **kwargs)
        return wrapper
    return decorator


# -----------------------------------------------------
# Things every template can use: hospital info, t(), tr(), the language...
# -----------------------------------------------------
@app.context_processor
def template_helpers():
    try:
        hospital = get_hospital()
    except mysql.connector.Error:
        hospital = {"hospital_name": BRAND_NAME, "phone": "+966 11 000 0000", "email": BRAND_EMAIL, "address": BRAND_ADDRESS}
    return {
        "hospital": hospital,
        "t": t,
        "tr": tr,
        "lang": get_lang(),
        "hhmm": hhmm,
        "time_label": time_label,
        "js_strings": {key: t(key) for key in JS_KEYS},
        "csrf_token": csrf_token,
    }


# If MySQL can't be reached, show a clear page instead of a crash
@app.errorhandler(mysql.connector.Error)
def database_down(err):
    return render_template("db_error.html", error=err), 500


# =====================================================
# ROUTES (one function per page)
# =====================================================

# ---------- Patient photo galleries (free-licence photos, see static/img/gallery/credits.json) ----------
GALLERY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img", "gallery")


def load_gallery():
    """{department name: [photo, ...]} from credits.json; empty if the file is missing."""
    try:
        with open(os.path.join(GALLERY_DIR, "credits.json"), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


GALLERY = load_gallery()
LICENSE_NAMES = {"cc0": "CC0", "pdm": "Public domain", "by": "CC BY", "by-sa": "CC BY-SA"}


def license_label(photo):
    name = LICENSE_NAMES.get(photo["license"], photo["license"].upper())
    version = photo.get("license_version") or ""
    return f"{name} {version}".strip() if photo["license"] in ("by", "by-sa") else name


app.jinja_env.globals["license_label"] = license_label


@app.route("/credits")
def credits():
    """Every gallery photo with its title, photographer, licence and source (required by CC BY / BY-SA)."""
    return render_template("credits.html", gallery=GALLERY)


# ---------- Home page ----------
@app.route("/")
def index():
    # Surface live specialist clinics and physicians on the home page for instant booking
    try:
        doctors = get_doctors()
    except mysql.connector.Error:
        doctors = []
    clinics = []
    for doc in doctors:
        existing = next((c for c in clinics if c["dept_id"] == doc["dept_id"]), None)
        if existing:
            existing["doctors"].append(doc)
        else:
            clinics.append({
                "dept_id": doc["dept_id"],
                "name": doc["dept_name"],
                "specialty": doc["specialty"],
                "doctors": [doc],
            })
    return render_template("index.html", clinics=clinics, doctors=doctors, gallery=GALLERY)


# ---------- Language switch ----------
@app.route("/lang/<code>")
def set_language(code):
    # Go back to the page the visitor was on (only pages on this site)
    next_page = request.args.get("next", "/")
    if not next_page.startswith("/") or next_page.startswith("//"):
        next_page = "/"
    response = redirect(next_page)
    if code in TRANSLATIONS:
        response.set_cookie("lang", code, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return response


# ---------- Book an Appointment ----------
def appointment_slots(doctor_id, day):
    """Every appointment time for that doctor and day, marked free or booked. Past times are left out."""
    rows = run_query(
        "SELECT appt_time FROM appointment WHERE doctor_emp_id = %s AND appt_date = %s",
        (doctor_id, day),
        fetch=True,
    )
    booked = {hhmm(row["appt_time"]) for row in rows}
    return [
        {"time": slot, "label": time_label(slot), "available": slot not in booked, "reason": t("booked")}
        for slot in APPOINTMENT_SLOTS
        if not is_past(day, slot)
    ]


@app.route("/api/appointment-slots")
def api_appointment_slots():
    """Called by the page's JavaScript when a doctor and a date are chosen."""
    day = parse_day(request.args.get("date"))
    doctor_id = request.args.get("doctor_id", "")
    if not day:
        return jsonify(error=t("past_date")), 400
    day_error = appointment_day_error(day)
    if day_error:
        return jsonify(error=day_error), 400
    if not any(str(doc["emp_id"]) == doctor_id for doc in get_doctors()):
        return jsonify(error=t("doctor_mismatch")), 400
    reschedule_on_hold()   # patients on hold get free times before new bookings
    return jsonify(slots=appointment_slots(doctor_id, day))


@app.route("/appointment", methods=["GET", "POST"])
def appointment():
    if request.method == "POST":
        # Read each field from the form (the names match the HTML "name" attributes)
        patient_name = request.form.get("patient_name", "").strip()
        phone = request.form.get("phone", "").strip()
        dept_id = request.form.get("dept_id", "")
        doctor_id = request.form.get("doctor_id", "")
        day = parse_day(request.form.get("date"))
        slot = request.form.get("time", "")

        # Checks (the page checks these too, but never trust the browser alone)
        error = None
        if not all([patient_name, phone, dept_id, doctor_id, day, slot]):
            error = t("fill_all")
        elif not phone_ok(phone):
            error = t("phone_short")
        elif appointment_day_error(day):
            error = appointment_day_error(day)
        elif slot not in APPOINTMENT_SLOTS or is_past(day, slot):
            error = t("bad_time")

        doctor = None
        if not error:
            # The specialty is only used to check the choice; the appointment
            # stores the doctor, and the doctor's department is the specialty.
            doctor = next((d for d in get_doctors()
                           if str(d["emp_id"]) == doctor_id and str(d["dept_id"]) == dept_id), None)
            if not doctor:
                error = t("doctor_mismatch")

        if error:
            flash(error, "error")
            return redirect(url_for("appointment"))

        reschedule_on_hold()   # patients on hold get free times before new bookings

        # Find the patient (same name + phone) or add them as an outpatient,
        # then save the appointment. Both happen in ONE transaction.
        # The UNIQUE key stops double booking even if two people click at once.
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT patient_id FROM patient WHERE full_name = %s AND phone = %s "
                           "ORDER BY patient_id LIMIT 1", (patient_name, phone))
            row = cursor.fetchone()
            if row:
                patient_id = row[0]
            else:
                cursor.execute("INSERT INTO patient (full_name, patient_type, phone) "
                               "VALUES (%s, 'OUTPATIENT', %s)", (patient_name, phone))
                patient_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO appointment (patient_id, doctor_emp_id, appt_date, appt_time) "
                "VALUES (%s, %s, %s, %s)",
                (patient_id, doctor_id, day, slot),
            )
            conn.commit()
        except mysql.connector.Error as err:
            conn.rollback()
            flash(t("slot_taken") if err.errno == errorcode.ER_DUP_ENTRY else t("db_error", msg=err.msg), "error")
            return redirect(url_for("appointment"))
        finally:
            cursor.close()
            conn.close()

        log_event("APPOINTMENT", patient_name,
                  details=f"{doctor['full_name']} ({doctor['dept_name']}) on {day} at {slot}")
        flash(t("appt_ok"), "success")
        # Redirect after saving so refreshing the page doesn't submit the form twice
        return redirect(url_for("appointment"))

    # GET: show the form. The specialty list = clinics that have a doctor.
    doctors = get_doctors()
    departments = []
    for doc in doctors:
        if all(d["dept_id"] != doc["dept_id"] for d in departments):
            departments.append({"dept_id": doc["dept_id"], "name": doc["dept_name"]})
    selected_dept = request.args.get("dept", "").strip()
    selected_doctor = request.args.get("doctor", "").strip()
    # If a doctor link was followed without dept, infer the doctor's department automatically
    if selected_doctor and not selected_dept:
        matched = next((d for d in doctors if str(d["emp_id"]) == selected_doctor), None)
        if matched:
            selected_dept = str(matched["dept_id"])
    return render_template("appointment.html", departments=departments, doctors=doctors,
                           selected_dept=selected_dept, selected_doctor=selected_doctor,
                           max_days=APPT_MAX_DAYS, closed_days=js_weekdays(CLINIC_CLOSED_DAYS))


# ---------- Book a Visit ----------
# Admitted patients only: critical (ICU bed) or stable (ward). Outpatients can't be visited.
ADMITTED_SQL = ("patient_type IN ('CRITICAL', 'STABLE') "
                "AND (icu_bed IS NOT NULL OR ward IS NOT NULL)")


@app.route("/api/visit-lookup")
def api_visit_lookup():
    """
    Called by the page's JavaScript with a date and what the visitor typed.
    For privacy there is no list of patients: the visitor must type the patient's
    exact full name or room (ICU bed / ward). If they typed the room, the name isn't sent back.
    """
    day = parse_day(request.args.get("date"))
    query = request.args.get("q", "").strip()[:120]
    if not day:
        return jsonify(error=t("past_date")), 400
    day_error = visit_day_error(day)
    if day_error:
        return jsonify(error=day_error), 400
    if len(query) < 2:
        return jsonify(error=t("patient_not_found")), 404

    # Your v_patient_overview view gives each patient's room. The comparison ignores upper/lower case.
    patients = run_query(
        "SELECT patient_id, full_name, patient_type, icu_bed, ward FROM v_patient_overview "
        "WHERE " + ADMITTED_SQL + " AND (full_name = %s OR icu_bed = %s OR ward = %s) "
        "ORDER BY patient_id",
        (query, query, query),
        fetch=True,
    )
    if not patients:
        return jsonify(error=t("patient_not_found")), 404

    # Visits already booked on that day for these patients
    ids = [p["patient_id"] for p in patients]
    visits = run_query(
        "SELECT patient_id, visit_time FROM visit WHERE DATE(visit_time) = %s AND patient_id IN ("
        + ", ".join(["%s"] * len(ids)) + ")",
        (day, *ids),
        fetch=True,
    )
    times_by_patient = {}
    for v in visits:
        times_by_patient.setdefault(v["patient_id"], []).append(hhmm(v["visit_time"]))

    result = []
    for p in patients:
        times = sorted(times_by_patient.get(p["patient_id"], []))
        room = p["icu_bed"] or p["ward"]
        typed_room = query.casefold() == room.casefold()
        result.append({
            "id": p["patient_id"],
            "name": None if typed_room else p["full_name"],
            "critical": p["patient_type"] == "CRITICAL",
            "room": room,
            "visits": times,
            "visit_labels": [time_label(x) for x in times],
            "slots": [
                {"time": s, "label": time_label(s),
                 "available": times.count(s) < MAX_VISITORS_PER_SLOT, "reason": t("full")}
                for s in VISIT_SLOTS if not is_past(day, s)
            ],
        })
    return jsonify(patients=result)


@app.route("/visit", methods=["GET", "POST"])
def visit():
    if request.method == "POST":
        visitor_name = request.form.get("visitor_name", "").strip()
        phone = request.form.get("phone", "").strip()
        patient_id = request.form.get("patient_id", "")
        day = parse_day(request.form.get("date"))
        slot = request.form.get("visit_time", "")

        error = None
        if not all([visitor_name, phone, patient_id, day, slot]):
            error = "fill_all"
        elif not phone_ok(phone):
            error = "phone_short"
        elif visit_day_error(day):
            error = "bad_date"
        elif slot not in VISIT_SLOTS or is_past(day, slot):
            error = "bad_time"
        elif not patient_id.isdigit() or not run_query(
                "SELECT 1 FROM v_patient_overview WHERE patient_id = %s AND " + ADMITTED_SQL,
                (patient_id,), fetch=True):
            error = "pick_patient"
        if error:
            flash(visit_day_error(day) if error == "bad_date" else t(error), "error")
            return redirect(url_for("visit"))

        visit_datetime = f"{day} {slot}:00"

        # Two inserts (visitor + visit) inside ONE transaction: both are saved, or neither is.
        conn = get_db()
        cursor = conn.cursor()
        try:
            # At most 2 visitors per patient in the same time slot
            cursor.execute("SELECT COUNT(*) FROM visit WHERE patient_id = %s AND visit_time = %s",
                           (patient_id, visit_datetime))
            if cursor.fetchone()[0] >= MAX_VISITORS_PER_SLOT:
                flash(t("visit_full"), "error")
                return redirect(url_for("visit"))

            # Reuse the visitor if the same name + phone already exists
            cursor.execute("SELECT visitor_id FROM visitor WHERE name = %s AND phone = %s LIMIT 1",
                           (visitor_name, phone))
            row = cursor.fetchone()
            if row:
                visitor_id = row[0]
            else:
                cursor.execute("INSERT INTO visitor (name, phone) VALUES (%s, %s)", (visitor_name, phone))
                visitor_id = cursor.lastrowid

            # New visits start as PENDING. Your trigger trg_visit_bi rejects this for CRITICAL patients.
            cursor.execute("INSERT INTO visit (patient_id, visitor_id, visit_time) VALUES (%s, %s, %s)",
                           (patient_id, visitor_id, visit_datetime))
            conn.commit()
        except mysql.connector.Error as err:
            conn.rollback()
            if err.errno == errorcode.ER_DUP_ENTRY:
                flash(t("visit_dup"), "error")
            elif err.errno == 1644 and "Critical" in err.msg:  # message from your trigger
                flash(t("critical_visit"), "error")
            else:
                flash(t("db_error", msg=err.msg), "error")
            return redirect(url_for("visit"))
        finally:
            cursor.close()
            conn.close()

        log_event("VISIT", visitor_name, details=f"patient #{patient_id} on {day} at {slot}")
        flash(t("visit_ok"), "success")
        return redirect(url_for("visit"))

    return render_template("visit.html", max_days=VISIT_MAX_DAYS)


# ---------- Settings ----------
# All settings live in the browser (localStorage), so this page only needs to be shown.
@app.route("/settings")
def settings():
    return render_template("settings.html")


# ---------- Employees: login or dashboard ----------
@app.route("/employees")
def employees():
    user = current_user()
    if not user:
        return render_template("login.html")

    reschedule_on_hold()
    role = user["role"]
    data = {
        "user": user,
        "today": date.today(),
        "can_patients": role in ("DOCTOR", "CEO"),
        "can_hr": role in ("HR", "CEO"),
        "can_pharmacy": role in ("PHARMACIST", "CEO"),
        "can_log": role == "CEO",
        "default_pw": session.get("default_pw", False),
        "min_pw": MIN_PASSWORD_LENGTH,
    }

    # The menu at the top of the dashboard
    sections = []
    if data["can_patients"]:
        sections.append(("patients", "my_patients" if role == "DOCTOR" else "all_patients"))
    if data["can_hr"]:
        sections.append(("staff", "employees_tab"))
    if data["can_pharmacy"]:
        sections.append(("pharmacy", "pharmacy_tab"))
    if data["can_log"]:
        sections.append(("log", "log_tab"))
    data["has_sections"] = bool(sections)
    sections.append(("password", "pw_title"))   # everyone can change their own password
    data["sections"] = sections

    # ---- Doctors: their own patients. CEO: everyone's ----
    if data["can_patients"]:
        # Doctors see their own appointments + the ones on hold in their specialty
        only_mine = ("AND (a.doctor_emp_id = %s OR (a.status = 'ON_HOLD' AND e.dept_id = %s)) "
                     if role == "DOCTOR" else "")
        params = (HOSPITAL_ID, user["emp_id"], user["dept_id"]) if role == "DOCTOR" else (HOSPITAL_ID,)
        data["appointments"] = run_query(
            "SELECT a.appointment_id, a.doctor_emp_id, p.patient_id, p.patient_type, "
            "       p.full_name AS patient_name, p.phone, a.appt_date, a.appt_time, a.status, "
            "       e.full_name AS doctor, d.name AS dept "
            "FROM appointment a "
            "JOIN patient p    ON p.patient_id = a.patient_id "
            "JOIN employee e   ON e.emp_id = a.doctor_emp_id "
            "JOIN department d ON d.dept_id = e.dept_id "
            "WHERE d.hospital_id = %s " + only_mine +
            "ORDER BY a.status = 'ON_HOLD' DESC, a.appt_date, a.appt_time",
            params,
            fetch=True,
        )
        only_mine = "AND tr.emp_id = %s " if role == "DOCTOR" else ""
        params = (HOSPITAL_ID, user["emp_id"]) if role == "DOCTOR" else (HOSPITAL_ID,)
        data["treatments"] = run_query(
            "SELECT tr.patient_id, tr.emp_id, tr.start_date, v.full_name, v.patient_type, "
            "       COALESCE(v.icu_bed, v.ward) AS room, e.full_name AS doctor "
            "FROM treatment tr "
            "JOIN v_patient_overview v ON v.patient_id = tr.patient_id "
            "JOIN employee e           ON e.emp_id = tr.emp_id "
            "JOIN department d         ON d.dept_id = e.dept_id "
            "WHERE d.hospital_id = %s AND tr.end_date IS NULL " + only_mine +
            "ORDER BY tr.start_date DESC",
            params,
            fetch=True,
        )

    # ---- HR and CEO: all employees + hire form ----
    if data["can_hr"]:
        data["staff"] = run_query(
            "SELECT e.emp_id, e.full_name, e.role, e.phone, d.name AS department, "
            "       COALESCE(m.specialty, n.job_title) AS job_title "
            "FROM employee e "
            "JOIN department d             ON d.dept_id = e.dept_id "
            "LEFT JOIN medical_staff m     ON m.emp_id = e.emp_id "
            "LEFT JOIN non_medical_staff n ON n.emp_id = e.emp_id "
            "WHERE d.hospital_id = %s AND e.is_active = 1 "
            "ORDER BY e.emp_id",
            (HOSPITAL_ID,),
            fetch=True,
        )
        data["departments"] = run_query(
            "SELECT dept_id, name FROM department WHERE hospital_id = %s ORDER BY name",
            (HOSPITAL_ID,), fetch=True,
        )
        data["hire_types"] = list(HIRE_TYPES)

    # ---- Pharmacist and CEO: prescriptions + stock ----
    if data["can_pharmacy"]:
        # Medications given to patients (your dispense table)
        data["prescriptions"] = run_query(
            "SELECT ds.dispensed_at, p.full_name AS patient, m.name AS medication, ds.quantity, "
            "       d.name AS pharmacy "
            "FROM dispense ds "
            "JOIN patient p     ON p.patient_id = ds.patient_id "
            "JOIN medication m  ON m.med_id = ds.med_id "
            "JOIN pharmacy ph   ON ph.pharmacy_id = ds.pharmacy_id "
            "JOIN department d  ON d.dept_id = ph.dept_id "
            "WHERE d.hospital_id = %s "
            "ORDER BY ds.dispensed_at DESC",
            (HOSPITAL_ID,), fetch=True,
        )
        # Which warehouse supplies this hospital's pharmacy
        rows = run_query(
            "SELECT ph.warehouse_id FROM pharmacy ph JOIN department d ON d.dept_id = ph.dept_id "
            "WHERE d.hospital_id = %s LIMIT 1",
            (HOSPITAL_ID,), fetch=True,
        )
        pharmacy_wh = rows[0]["warehouse_id"] if rows else None
        warehouses = run_query("SELECT warehouse_id, location FROM warehouse ORDER BY warehouse_id", fetch=True)
        medications = run_query("SELECT med_id, name FROM medication ORDER BY name", fetch=True)
        stock = {(r["warehouse_id"], r["med_id"]): r["quantity"]
                 for r in run_query("SELECT warehouse_id, med_id, quantity FROM warehouse_stock", fetch=True)}

        # One row per medication: quantity in each warehouse + a status
        stock_rows = []
        for med in medications:
            per_wh = [stock.get((w["warehouse_id"], med["med_id"]), 0) for w in warehouses]
            in_pharmacy = stock.get((pharmacy_wh, med["med_id"]), 0)
            total = sum(per_wh)
            if in_pharmacy >= 50:
                status = "st_in"
            elif in_pharmacy > 0:
                status = "st_low"
            elif total > 0:
                status = "st_wh"
            else:
                status = "st_out"
            stock_rows.append({"name": med["name"], "per_wh": per_wh, "total": total, "status": status})
        data.update(warehouses=warehouses, pharmacy_wh=pharmacy_wh, stock_rows=stock_rows)

    # ---- CEO: activity log ----
    if data["can_log"]:
        data["log"] = run_query(
            "SELECT created_at, event_type, actor_name, details, ip_address "
            "FROM activity_log ORDER BY log_id DESC LIMIT 200",
            fetch=True,
        )

    return render_template("dashboard.html", **data)


@app.route("/employees/login", methods=["POST"])
def login():
    raw_id = request.form.get("emp_id", "").strip()
    password = request.form.get("password", "")

    if login_locked():
        flash(t("too_many_logins", minutes=LOGIN_LOCK_MINUTES), "error")
        return redirect(url_for("employees"))

    user = None
    if raw_id.isdigit():
        rows = run_query(
            "SELECT e.emp_id, e.full_name, e.role, e.password_hash FROM employee e "
            "JOIN department d ON d.dept_id = e.dept_id "
            "WHERE e.emp_id = %s AND e.is_active = 1 AND d.hospital_id = %s",
            (int(raw_id), HOSPITAL_ID),
            fetch=True,
        )
        if rows and password_matches(rows[0]["password_hash"], password):
            user = rows[0]
            if not user["password_hash"]:
                # No password saved yet = the default password. Save it as a secure hash.
                run_query("UPDATE employee SET password_hash = %s WHERE emp_id = %s",
                          (generate_password_hash(password), user["emp_id"]))

    if not user:
        note_login_failure()
        log_event("LOGIN_FAILED", f"ID {raw_id[:20]}")
        flash(t("login_failed"), "error")
        return redirect(url_for("employees"))

    session.clear()
    session["emp_id"] = user["emp_id"]
    # Remind people who still use pass123 to change it
    session["default_pw"] = hmac.compare_digest(password.encode(), DEFAULT_PASSWORD.encode())
    log_event("LOGIN", user["full_name"], user["emp_id"], details=user["role"])
    return redirect(url_for("employees"))


@app.route("/employees/logout", methods=["POST"])
def logout():
    user = current_user()
    if user:
        log_event("LOGOUT", user["full_name"], user["emp_id"])
    session.clear()
    flash(t("logged_out"), "success")
    return redirect(url_for("employees"))


@app.route("/employees/password", methods=["POST"])
def change_password():
    """Any logged-in employee can change their own password."""
    user = current_user()
    if not user:
        flash(t("login_required"), "error")
        return redirect(url_for("employees"))
    back = redirect(url_for("employees") + "#password")

    if login_locked():
        flash(t("too_many_logins", minutes=LOGIN_LOCK_MINUTES), "error")
        return back

    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    repeat = request.form.get("confirm_password", "")

    row = run_query("SELECT password_hash FROM employee WHERE emp_id = %s", (user["emp_id"],), fetch=True)[0]
    if not password_matches(row["password_hash"], current):
        note_login_failure()   # counts like a wrong login, so it can't be used to guess passwords
        flash(t("pw_wrong_current"), "error")
        return back
    if len(new) < MIN_PASSWORD_LENGTH:
        flash(t("pw_too_short", n=MIN_PASSWORD_LENGTH), "error")
        return back
    if new != repeat:
        flash(t("pw_mismatch"), "error")
        return back
    if new == current or new == DEFAULT_PASSWORD:
        flash(t("pw_same"), "error")
        return back

    run_query("UPDATE employee SET password_hash = %s WHERE emp_id = %s",
              (generate_password_hash(new), user["emp_id"]))
    session["default_pw"] = False
    log_event("PASSWORD", user["full_name"], user["emp_id"])
    flash(t("pw_changed"), "success")
    return back


# ---------- Doctors: admit an appointment patient / discharge an admitted patient ----------
@app.route("/employees/admit", methods=["POST"])
@roles_required("DOCTOR")
def admit(user):
    """
    Admit the patient of one of this doctor's appointments.
    Stable -> a ward (stable_patient), Critical -> an ICU bed (critical_patient),
    and a treatment row (this doctor, today). All in one transaction.
    """
    appointment_id = request.form.get("appointment_id", "")
    kind = request.form.get("patient_type", "")
    room = request.form.get("room", "").strip()
    back = redirect(url_for("employees") + "#patients")

    if kind not in ("STABLE", "CRITICAL") or not room or not appointment_id.isdigit():
        flash(t("admit_fields"), "error")
        return back
    if len(room) > (20 if kind == "CRITICAL" else 50):
        flash(t("room_too_long"), "error")
        return back

    rows = run_query(
        "SELECT p.patient_id, p.full_name, p.patient_type FROM appointment a "
        "JOIN patient p ON p.patient_id = a.patient_id "
        "WHERE a.appointment_id = %s AND a.doctor_emp_id = %s AND a.status = 'BOOKED'",
        (appointment_id, user["emp_id"]), fetch=True,
    )
    if not rows:
        flash(t("no_permission"), "error")
        return back
    patient = rows[0]
    if patient["patient_type"] != "OUTPATIENT":
        flash(t("already_admitted", name=patient["full_name"]), "error")
        return back

    conn = get_db()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        # Order matters for your triggers: set the type first, then add the matching subtype row
        cursor.execute("UPDATE patient SET patient_type = %s WHERE patient_id = %s AND patient_type = 'OUTPATIENT'",
                       (kind, patient["patient_id"]))
        if cursor.rowcount != 1:
            raise mysql.connector.Error(msg="already admitted")
        if kind == "CRITICAL":
            cursor.execute("INSERT INTO critical_patient (patient_id, icu_bed) VALUES (%s, %s)",
                           (patient["patient_id"], room))
        else:
            cursor.execute("INSERT INTO stable_patient (patient_id, ward) VALUES (%s, %s)",
                           (patient["patient_id"], room))
        # Re-admitted by the same doctor on the same day: reopen that treatment
        cursor.execute(
            "INSERT INTO treatment (emp_id, patient_id, start_date) VALUES (%s, %s, CURDATE()) "
            "ON DUPLICATE KEY UPDATE end_date = NULL",
            (user["emp_id"], patient["patient_id"]),
        )
        conn.commit()
    except mysql.connector.Error as err:
        conn.rollback()
        if err.errno == errorcode.ER_DUP_ENTRY:          # icu_bed is UNIQUE
            flash(t("bed_taken", room=room), "error")
        else:
            flash(t("db_error", msg=err.msg), "error")
        return back
    finally:
        cursor.close()
        conn.close()

    label = "ICU" if kind == "CRITICAL" else "ward"
    log_event("ADMIT", user["full_name"], user["emp_id"],
              details=f"{patient['full_name']} -> {kind} ({label} {room})")
    flash(t("admitted_ok", name=patient["full_name"], room=room), "success")
    return back


@app.route("/employees/discharge/<int:patient_id>", methods=["POST"])
@roles_required("DOCTOR")
def discharge(user, patient_id):
    """
    End the treatment of one of this doctor's admitted patients: they walk free.
    History stays (treatment gets an end_date); the bed/ward row is removed,
    the patient becomes an OUTPATIENT again, and their upcoming visits are cancelled.
    """
    back = redirect(url_for("employees") + "#patients")
    rows = run_query(
        "SELECT p.full_name FROM treatment tr JOIN patient p ON p.patient_id = tr.patient_id "
        "WHERE tr.patient_id = %s AND tr.emp_id = %s AND tr.end_date IS NULL",
        (patient_id, user["emp_id"]), fetch=True,
    )
    if not rows:
        flash(t("no_permission"), "error")
        return back
    name = rows[0]["full_name"]

    conn = get_db()
    cursor = conn.cursor()
    try:
        conn.start_transaction()
        # Ends every open treatment of this patient (all doctors): the patient leaves the hospital
        cursor.execute("UPDATE treatment SET end_date = CURDATE() WHERE patient_id = %s AND end_date IS NULL",
                       (patient_id,))
        # Your trg_patient_bu trigger needs the subtype row removed before the type changes
        cursor.execute("DELETE FROM critical_patient WHERE patient_id = %s", (patient_id,))
        cursor.execute("DELETE FROM stable_patient WHERE patient_id = %s", (patient_id,))
        cursor.execute("UPDATE patient SET patient_type = 'OUTPATIENT' WHERE patient_id = %s", (patient_id,))
        cursor.execute("DELETE FROM visit WHERE patient_id = %s AND visit_time > NOW()", (patient_id,))
        cancelled = cursor.rowcount
        conn.commit()
    except mysql.connector.Error as err:
        conn.rollback()
        flash(t("db_error", msg=err.msg), "error")
        return back
    finally:
        cursor.close()
        conn.close()

    log_event("DISCHARGE", user["full_name"], user["emp_id"],
              details=f"{name}" + (f", {cancelled} upcoming visit(s) cancelled" if cancelled else ""))
    flash(t("discharged_ok", name=name), "success")
    return back


@app.route("/employees/hire", methods=["POST"])
@roles_required("HR", "CEO")
def hire(user):
    name = request.form.get("name", "").strip()
    kind = request.form.get("hire_type", "")
    job_title = request.form.get("job_title", "").strip()
    dept_id = request.form.get("dept_id", "")
    phone = request.form.get("phone", "").strip()

    if not all([name, kind, job_title, dept_id]) or kind not in HIRE_TYPES:
        flash(t("hire_fields"), "error")
        return redirect(url_for("employees") + "#staff")
    if phone and not phone_ok(phone):
        flash(t("phone_short"), "error")
        return redirect(url_for("employees") + "#staff")
    if not run_query("SELECT 1 FROM department WHERE dept_id = %s AND hospital_id = %s",
                     (dept_id, HOSPITAL_ID), fetch=True):
        flash(t("hire_fields"), "error")
        return redirect(url_for("employees") + "#staff")

    emp_type, role = HIRE_TYPES[kind]
    conn = get_db()
    cursor = conn.cursor()
    try:
        # Your stored procedure creates the employee row and the medical/non-medical row together.
        # Arguments: name, dept, type, specialty/job title, net pay, period, OUT emp_id
        result = cursor.callproc("sp_hire_employee", (name, dept_id, emp_type, job_title, None, None, 0))
        new_id = result[6]
        cursor.execute(
            "UPDATE employee SET phone = %s, role = %s, password_hash = %s WHERE emp_id = %s",
            (phone or None, role, generate_password_hash(DEFAULT_PASSWORD), new_id),
        )
        conn.commit()
    except mysql.connector.Error as err:
        conn.rollback()
        flash(t("db_error", msg=err.msg), "error")
        return redirect(url_for("employees") + "#staff")
    finally:
        cursor.close()
        conn.close()

    log_event("HIRE", user["full_name"], user["emp_id"], details=f"{name} (ID {new_id}, {role})")
    reschedule_on_hold()   # a new doctor may have time for patients on hold
    flash(t("hired", name=name, id=new_id, pw=DEFAULT_PASSWORD), "success")
    return redirect(url_for("employees") + "#staff")


@app.route("/employees/kick/<int:emp_id>", methods=["POST"])
@roles_required("HR", "CEO")
def kick(user, emp_id):
    rows = run_query(
        "SELECT e.emp_id, e.full_name, e.role FROM employee e JOIN department d ON d.dept_id = e.dept_id "
        "WHERE e.emp_id = %s AND e.is_active = 1 AND d.hospital_id = %s",
        (emp_id, HOSPITAL_ID), fetch=True,
    )
    if not rows:
        flash(t("not_found"), "error")
    elif rows[0]["role"] == "CEO":
        flash(t("cant_kick_ceo"), "error")
    elif emp_id == user["emp_id"]:
        flash(t("cant_kick_self"), "error")
    else:
        name = rows[0]["full_name"]
        try:
            same_time, new_time, on_hold = kick_and_move_appointments(emp_id)
        except mysql.connector.Error as err:
            flash(t("db_error", msg=err.msg), "error")
            return redirect(url_for("employees") + "#staff")

        details = f"{name} (ID {emp_id})"
        if same_time or new_time or on_hold:
            details += f", appointments: {same_time} same time, {new_time} new time, {on_hold} on hold"
        log_event("KICK", user["full_name"], user["emp_id"], details=details)
        flash(t("kicked", name=name), "success")
        if same_time or new_time or on_hold:
            flash(t("kick_appts", same=same_time, moved=new_time, hold=on_hold), "success")
    return redirect(url_for("employees") + "#staff")


# =====================================================
# MOVING APPOINTMENTS (when a doctor is kicked) AND THE "ON HOLD" LIST
# =====================================================
def first_free_slot(cursor, doctors, start):
    """
    The earliest free appointment time at or after `start` (a datetime) with any of
    `doctors`, looking up to APPT_MAX_DAYS ahead. Clinic days and hours only.
    If several doctors are free at that time, the one with the fewest appointments
    that day is chosen. Returns (doctor_id, day, "HH:MM") or None if everything is full.
    """
    if not doctors:
        return None
    start = max(start, datetime.now())
    last_day = max(date.today() + timedelta(days=APPT_MAX_DAYS), start.date())
    marks = ", ".join(["%s"] * len(doctors))
    day = start.date()
    while day <= last_day:
        if day.weekday() not in CLINIC_CLOSED_DAYS:
            cursor.execute(
                "SELECT doctor_emp_id, appt_time FROM appointment "
                "WHERE appt_date = %s AND doctor_emp_id IN (" + marks + ")",
                (day, *doctors),
            )
            booked = {}
            for row in cursor.fetchall():
                booked.setdefault(row["doctor_emp_id"], set()).add(hhmm(row["appt_time"]))
            for slot in APPOINTMENT_SLOTS:
                if datetime.combine(day, time.fromisoformat(slot)) < start:
                    continue
                free = [doc for doc in doctors if slot not in booked.get(doc, set())]
                if free:
                    best = min(free, key=lambda doc: len(booked.get(doc, set())))
                    return best, day, slot
        day += timedelta(days=1)
    return None


def other_doctors(cursor, dept_id, except_id=None):
    """Active doctors of a department (specialty), except one."""
    cursor.execute(
        "SELECT e.emp_id FROM employee e JOIN medical_staff m ON m.emp_id = e.emp_id "
        "WHERE e.dept_id = %s AND e.role = 'DOCTOR' AND e.is_active = 1 AND e.emp_id <> %s "
        "ORDER BY e.emp_id FOR UPDATE",
        (dept_id, except_id or 0),
    )
    return [row["emp_id"] for row in cursor.fetchall()]


def kick_and_move_appointments(emp_id):
    """
    "Kick" = mark the employee as inactive. They can't log in any more and disappear
    from the lists, but their payroll, visits and other history stay in the database.

    Each upcoming appointment of a kicked doctor goes to another active doctor of the
    same department (specialty):
      1. same date and time, if one of them is free then;
      2. otherwise the next free time after it;
      3. if everything is full, the appointment is put ON_HOLD. reschedule_on_hold()
         books it as soon as a doctor has a free time.
    Everything happens in one transaction. Returns (same_time, new_time, on_hold).
    """
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    same_time = new_time = on_hold = 0
    try:
        conn.start_transaction()
        cursor.execute("SELECT dept_id FROM employee WHERE emp_id = %s FOR UPDATE", (emp_id,))
        dept_id = cursor.fetchone()["dept_id"]
        cursor.execute(
            "SELECT appointment_id, appt_date, appt_time FROM appointment "
            "WHERE doctor_emp_id = %s AND status = 'BOOKED' AND TIMESTAMP(appt_date, appt_time) > NOW() "
            "ORDER BY appt_date, appt_time FOR UPDATE",
            (emp_id,),
        )
        upcoming = cursor.fetchall()
        doctors = other_doctors(cursor, dept_id, emp_id)

        for appt in upcoming:
            slot = hhmm(appt["appt_time"])
            wanted = datetime.combine(appt["appt_date"], time.fromisoformat(slot))
            found = first_free_slot(cursor, doctors, wanted)
            if found:
                doctor, day, new_slot = found
                cursor.execute(
                    "UPDATE appointment SET doctor_emp_id = %s, appt_date = %s, appt_time = %s "
                    "WHERE appointment_id = %s",
                    (doctor, day, new_slot, appt["appointment_id"]),
                )
                if (day, new_slot) == (appt["appt_date"], slot):
                    same_time += 1
                else:
                    new_time += 1
            else:
                # Keeps the kicked doctor as "last doctor": that tells us the specialty
                cursor.execute("UPDATE appointment SET status = 'ON_HOLD' WHERE appointment_id = %s",
                               (appt["appointment_id"],))
                on_hold += 1

        cursor.execute("UPDATE employee SET is_active = 0 WHERE emp_id = %s", (emp_id,))
        conn.commit()
        return same_time, new_time, on_hold
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def reschedule_on_hold():
    """
    Give every ON_HOLD appointment the first free time with an active doctor of its
    specialty (oldest first). Called before anyone books and when staff open the
    dashboard or hire someone, so patients on hold always get free times first.
    """
    if not run_query("SELECT 1 FROM appointment WHERE status = 'ON_HOLD' LIMIT 1", fetch=True):
        return
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    booked = []
    try:
        conn.start_transaction()
        cursor.execute(
            "SELECT a.appointment_id, e.dept_id, p.full_name FROM appointment a "
            "JOIN employee e ON e.emp_id = a.doctor_emp_id "
            "JOIN patient p  ON p.patient_id = a.patient_id "
            "WHERE a.status = 'ON_HOLD' ORDER BY a.appointment_id FOR UPDATE"
        )
        waiting = cursor.fetchall()
        doctors_by_dept = {}
        for appt in waiting:
            dept = appt["dept_id"]
            if dept not in doctors_by_dept:
                doctors_by_dept[dept] = other_doctors(cursor, dept)
            found = first_free_slot(cursor, doctors_by_dept[dept], datetime.now())
            if not found:
                continue
            doctor, day, slot = found
            cursor.execute(
                "UPDATE appointment SET doctor_emp_id = %s, appt_date = %s, appt_time = %s, status = 'BOOKED' "
                "WHERE appointment_id = %s",
                (doctor, day, slot, appt["appointment_id"]),
            )
            booked.append((appt["full_name"], doctor, day, slot))
        conn.commit()
    except mysql.connector.Error as err:
        conn.rollback()
        app.logger.warning("Could not book the on-hold appointments: %s", err)
        return
    finally:
        cursor.close()
        conn.close()
    for patient_name, doctor, day, slot in booked:
        log_event("REBOOKED", patient_name, details=f"from on hold to doctor ID {doctor} on {day} at {slot}")

# ---------- AI reader (ElevenLabs text-to-speech) ----------
TTS_CACHE = {}  # saves audio we already made, so the same text doesn't use ElevenLabs credits twice


@app.route("/api/tts", methods=["POST"])
def tts():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()[:800]
    if not text:
        return jsonify(error="empty"), 400
    if not ELEVENLABS_API_KEY:
        # 503 tells the page to use the browser's own voice instead
        return jsonify(error="no_key"), 503

    key = hashlib.sha256(text.encode()).hexdigest()
    if key not in TTS_CACHE:
        api_request = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}?output_format=mp3_44100_128",
            data=json.dumps({"text": text, "model_id": ELEVENLABS_MODEL}).encode(),
            headers={"xi-api-key": ELEVENLABS_API_KEY, "Content-Type": "application/json",
                     "Accept": "audio/mpeg"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(api_request, timeout=30) as reply:
                audio = reply.read()
        except urllib.error.URLError as err:
            app.logger.warning("ElevenLabs request failed: %s", err)
            return jsonify(error="tts_failed"), 502
        if len(TTS_CACHE) > 200:
            TTS_CACHE.clear()
        TTS_CACHE[key] = audio
    return Response(TTS_CACHE[key], mimetype="audio/mpeg")


# -----------------------------------------------------
# Start the development server
# Debug mode is OFF by default, because its error page lets anyone run code
# on the server. Only while you develop on your own computer:
#   FLASK_DEBUG=1 python app.py
# -----------------------------------------------------
if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
