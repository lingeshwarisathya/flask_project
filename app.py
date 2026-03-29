from flask import Flask, render_template, request, redirect, session, flash, jsonify
import sqlite3, random, smtplib, os
from email.message import EmailMessage
from werkzeug.utils import secure_filename
import imagehash
from PIL import Image

# GPS IMAGE IMPORTS
import base64
from datetime import datetime
from PIL import Image
import piexif
import io

app = Flask(__name__)
app.secret_key = "pims_secret"

# ---------------- EMAIL CONFIG ----------------
SYSTEM_EMAIL = "lingeshwarisathya2005@gmail.com"
SYSTEM_PASSWORD = "uhcj mmop mbpd mzso"

# ---------------- FILE UPLOAD ----------------
UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# ---------------- DATABASE ----------------
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    departments = [
    "water",
    "food",
    "road",
    "sanitation",
    "eb",
    "school",
    "hospital",
    "police",
    "other"
]


    for dept in departments:
        cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {dept}_complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT,
            tracking_id TEXT,
            title TEXT,
            description TEXT,
            evidence TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TEXT
        )
        """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT
    )
    """)

    cur.execute("SELECT * FROM admin")
    if cur.fetchone() is None:
        cur.execute(
            "INSERT INTO admin (username, password) VALUES (?, ?)",
            ("admin", "admin123")
        )

    conn.commit()
    conn.close()

init_db()

# ---------------- GPS HELPER ----------------
@app.route("/")
def home():
    return render_template("home.html")

def deg_to_dms_rational(deg):
    d = int(deg)
    m = int((deg - d) * 60)
    s = float((deg - d - m / 60) * 3600)
    return [(d, 1), (m, 1), (int(s * 100), 100)]

# ---------------- USER LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        otp = str(random.randint(100000, 999999))

        session["otp"] = otp
        session["email"] = email

        msg = EmailMessage()
        msg["Subject"] = "OTP Verification"
        msg["From"] = SYSTEM_EMAIL
        msg["To"] = email
        msg.set_content(f"Your OTP is: {otp}")

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(SYSTEM_EMAIL, SYSTEM_PASSWORD)
            server.send_message(msg)

        return redirect("/verify")

    return render_template("login.html")

# ---------------- OTP VERIFY ----------------
@app.route("/verify", methods=["GET", "POST"])
def verify():
    if request.method == "POST":
        if request.form["otp"] == session.get("otp"):
            session.pop("otp")
            return redirect("/dashboard")
        flash("Invalid OTP")
    return render_template("verify.html")

# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    if "email" not in session:
        return redirect("/login")

    email = session["email"]

    departments = [
        "water",
        "food",
        "road",
        "sanitation",
        "eb",
        "school",
        "hospital",
        "police",
        "other"
    ]

    total = 0
    resolved = 0
    pending = 0

    conn = get_db()
    cur = conn.cursor()

    all_complaints = []
    for dept in departments:
        cur.execute(f"SELECT * FROM {dept}_complaints WHERE email=?", (email,))
        rows = cur.fetchall()   # 👈 inga irukanum

        for row in rows:
            total += 1
            if row["status"].lower() == "resolved":
                resolved += 1
            else:
                
                pending += 1

        all_complaints.extend(rows)

    conn.close()

    return render_template(
        "dashboard.html",
        total=total,
        resolved=resolved,
        pending=pending,
        complaints=all_complaints
    )
    
    # ---------------- PENDING PAGE ----------------
@app.route("/pending")
def pending_page():
    if "email" not in session:
        return redirect("/")

    email = session["email"]

    departments = [
        "water","food","road","sanitation",
        "eb","school","hospital","police","other"
    ]

    conn = get_db()
    cur = conn.cursor()

    pending_list = []

    for dept in departments:
        cur.execute(f"""
        SELECT * FROM {dept}_complaints 
        WHERE email=? AND status='Pending'
        """, (email,))
        rows = cur.fetchall()
        pending_list.extend(rows)

    conn.close()

    return render_template("pending.html", complaints=pending_list)


# ---------------- RESOLVED PAGE ----------------
@app.route("/resolved")
def resolved_page():
    if "email" not in session:
        return redirect("/")

    email = session["email"]

    departments = [
        "water","food","road","sanitation",
        "eb","school","hospital","police","other"
    ]

    conn = get_db()
    cur = conn.cursor()

    resolved_list = []

    for dept in departments:
        cur.execute(f"""
        SELECT * FROM {dept}_complaints 
        WHERE email=? AND status='Resolved'
        """, (email,))
        rows = cur.fetchall()
        resolved_list.extend(rows)

    conn.close()

    return render_template("resolved.html", complaints=resolved_list)

# ---------------- CATEGORIES ----------------
@app.route("/categories")
def categories():
    if "email" not in session:
        return redirect("/")
    return render_template("categories.html")

# ---------------- EB USER ----------------
@app.route("/eb")
def eb_user():
    if "email" not in session:
        return redirect("/")

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM eb_complaints WHERE email=?", (session["email"],))
    eb = cur.fetchall()
    conn.close()

    return render_template("eb.html", eb=eb)

from difflib import SequenceMatcher

def is_similar(a, b):
    return SequenceMatcher(None, a, b).ratio()
def get_phash(filepath):
    image = Image.open(filepath)
    return str(imagehash.phash(image))


@app.route("/complaint/<category>", methods=["GET", "POST"])
def complaint_form(category):

    if "email" not in session:
        return redirect("/")

    allowed_categories = [
        "water","food","road","sanitation",
        "eb","school","hospital","police","other"
    ]

    if category not in allowed_categories:
        return redirect("/dashboard")

    if request.method == "POST":
        title = request.form["title"].strip().lower()
        description = request.form["description"].strip().lower()
        tracking_id = "CMP" + str(random.randint(1000,9999))

        conn = get_db()
        cur = conn.cursor()

        # 🔴 DUPLICATE CHECK
        cur.execute(f"""
        SELECT * FROM {category}_complaints 
        WHERE email=? AND title=? AND description=?
        """, (session["email"], title, description))

        if cur.fetchone():
            conn.close()
            return "⚠️ You already submitted this complaint!"

        # 🔴 SIMILARITY CHECK
        cur.execute(f"SELECT title, description FROM {category}_complaints")
        rows = cur.fetchall()

        similar_found = False
        for old_title, old_desc in rows:
            if is_similar(title + description, old_title + old_desc) > 0.8:
                similar_found = True
                break

        # 🔴 SPAM CHECK
        cur.execute(f"""
        SELECT COUNT(*) FROM {category}_complaints 
        WHERE email=? AND created_at >= datetime('now', '-1 minute')
        """, (session["email"],))

        spam_count = cur.fetchone()[0]

        if spam_count >= 3 and similar_found:
            conn.close()
            return "🚫 Fake complaint detected!"

        # 📸 FILE UPLOAD
        filename = ""

        captured_image = request.form.get("captured_image")
        if captured_image:
            image_data = base64.b64decode(captured_image.split(",")[1])
            filename = f"capture_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
            with open(os.path.join(app.config["UPLOAD_FOLDER"], filename), "wb") as f:
                f.write(image_data)

        file = request.files.get("evidence")
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            # 🔥 AI IMAGE HASH
        phash = ""
        if filename:
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            phash = get_phash(filepath)
            cur.execute(f"SELECT phash FROM {category}_complaints")
            rows = cur.fetchall()
            for row in rows:
                old_hash = row["phash"]
                if old_hash and phash:
                    diff = imagehash.hex_to_hash(old_hash) - imagehash.hex_to_hash(phash)
                    if diff < 5:
                        conn.close()
                        return "⚠️ Similar image detected (AI)!"

            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # ✅ INSERT
        cur.execute(f"""
        INSERT INTO {category}_complaints 
        (email,tracking_id,title,description,evidence,created_at, phash)
        VALUES (?,?,?,?,?,?)
        """, (session["email"], tracking_id, title, description, filename, now, phash))

        conn.commit()
        conn.close()

        # ✅ SEND MAIL (correct place)
        user_email = session["email"]

        msg = EmailMessage()
        msg["Subject"] = "Complaint Received - Public Issue Management System"
        msg["From"] = SYSTEM_EMAIL
        msg["To"] = user_email

        msg.set_content("""
Dear Citizen,

Your complaint has been successfully registered in our system.

Please don't worry. Your complaint is important to us and we will definitely take action soon.

Thank you for helping us improve public services.

Public Issue Management System
""")

        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(SYSTEM_EMAIL, SYSTEM_PASSWORD)
            server.send_message(msg)

        flash(f"Complaint Submitted! Tracking ID: {tracking_id}")
        return redirect("/dashboard")

    return render_template("complaint_form.html", category=category)

# ---------------- GPS IMAGE CAPTURE ----------------
@app.route("/capture", methods=["POST"])
def capture():
    data = request.json
    image_data = data["image"]
    lat = float(data["latitude"])
    lon = float(data["longitude"])

    image_bytes = base64.b64decode(image_data.split(",")[1])
    image = Image.open(io.BytesIO(image_bytes))

    gps_ifd = {
        piexif.GPSIFD.GPSLatitudeRef: "N" if lat >= 0 else "S",
        piexif.GPSIFD.GPSLatitude: deg_to_dms_rational(abs(lat)),
        piexif.GPSIFD.GPSLongitudeRef: "E" if lon >= 0 else "W",
        piexif.GPSIFD.GPSLongitude: deg_to_dms_rational(abs(lon)),
    }

    exif_dict = {"GPS": gps_ifd}
    exif_bytes = piexif.dump(exif_dict)

    filename = datetime.now().strftime("IMG_%Y%m%d_%H%M%S.jpg")
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    image.save(path, "jpeg", exif=exif_bytes)

    return jsonify({"status": "success", "file": filename})

# ---------------- ADMIN LOGIN ----------------
@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM admin WHERE username=? AND password=?", (username, password))
        admin = cur.fetchone()
        conn.close()

        if admin:
            session["admin"] = username
            return redirect("/admin/dashboard")
        flash("Invalid admin login")

    return render_template("admin_login.html")

# ---------------- ADMIN DASHBOARD ----------------
@app.route("/admin/dashboard")
def admin_dashboard():
    if "admin" not in session:
        return redirect("/admin")

    departments = [
        "water", "food", "road", "sanitation",
        "eb", "school", "hospital", "police", "other"
    ]

    conn = get_db()
    cur = conn.cursor()

    total = 0
    pending = 0
    solved = 0
    complaints = []

    for dept in departments:

        # Count all complaints
        cur.execute(f"SELECT * FROM {dept}_complaints")
        rows = cur.fetchall()

        for row in rows:
            total += 1
            if row["status"] == "Resolved":
                solved += 1
            else:
                pending += 1

        # Get latest 2 complaints
        cur.execute(f"""
            SELECT id, email, tracking_id, title, description, status,
            '{dept}' AS category
            FROM {dept}_complaints
            ORDER BY id DESC LIMIT 2
        """)
        complaints.extend(cur.fetchall())

    conn.close()

    return render_template(
        "admin_dashboard.html",
        total=total,
        pending=pending,
        solved=solved,
        complaints=complaints
    )
@app.route("/admin/view/<int:id>/<category>")
def view_complaint(id, category):

    if "admin" not in session:
        return redirect("/admin")

    conn = get_db()
    cur = conn.cursor()

    cur.execute(f"SELECT * FROM {category}_complaints WHERE id=?", (id,))
    complaint = cur.fetchone()

    conn.close()
    complaint = dict(complaint)        # row → dict
    complaint["category"] = category
    return render_template("admin_view.html", c=complaint)
@app.route("/admin/<dept>")
def admin_department(dept):
    if "admin" not in session:
        return redirect("/admin")

    departments = [
        "water", "food", "road", "sanitation",
        "eb", "school", "hospital", "police", "other"
    ]

    if dept not in departments:
        return redirect("/admin/dashboard")

    conn = get_db()
    cur = conn.cursor()

    cur.execute(f"SELECT * FROM {dept}_complaints")
    complaints = cur.fetchall()

    conn.close()

    return render_template(
        "admin_complaints.html",
        complaints=complaints,
        dept=dept.capitalize()
    )
@app.route("/image_metadata/<filename>")
def image_metadata(filename):
    filepath = os.path.join("static/uploads", filename)

    exif_dict = piexif.load(filepath)
    gps = exif_dict.get("GPS", {})

    def dms_to_deg(dms):
        d = dms[0][0] / dms[0][1]
        m = dms[1][0] / dms[1][1]
        s = dms[2][0] / dms[2][1]
        return d + (m / 60) + (s / 3600)

    if gps:
        lat = dms_to_deg(gps[piexif.GPSIFD.GPSLatitude])
        lon = dms_to_deg(gps[piexif.GPSIFD.GPSLongitude])

        if gps.get(piexif.GPSIFD.GPSLatitudeRef) == b'S':
            lat = -lat
        if gps.get(piexif.GPSIFD.GPSLongitudeRef) == b'W':
            lon = -lon
    else:
        lat, lon = None, None

    return {
        "latitude": lat,
        "longitude": lon
    }


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)