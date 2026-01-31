# =====================================================
# IMPORTS
# =====================================================
import threading
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, redirect,url_for
import joblib
import csv
import os
import random
import json
import sqlite3
import threading
import time


# ================= CONFIG =================
DATA_FILE = "dataset.csv"
PLANTS = []   # runtime plant list
# ==========================================

# =====================================================
# DATABASE HELPERS
# =====================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, "phytonet.db")

def get_db():
    return sqlite3.connect(DB_NAME)

def insert_board_data(plant_id, data):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO boards
        (plant_id, temperature, humidity, soil, light,
         soil_ph, nitrogen, phosphorus, potassium, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        plant_id,
        data.get("temperature"),
        data.get("humidity"),
        data.get("soil"),
        data.get("light"),
        data.get("soil_ph"),
        data.get("nitrogen"),
        data.get("phosphorus"),
        data.get("potassium"),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    conn.commit()
    conn.close()

# =====================================================
# FLASK APP CONFIG
# =====================================================
app = Flask(
    __name__,
    template_folder="../Web/templates",
    static_folder="../Web/static"
)

# =====================================================
# LOAD ML MODEL
# =====================================================
MODEL_PATH = "plant_health_model.pkl"
model = joblib.load(MODEL_PATH) if os.path.exists(MODEL_PATH) else None

# =====================================================
# GLOBAL STATUS
# =====================================================
DEVICE_STATUS = {
    "connected": False,
    "ip": None,
    "rssi": None,
    "last_seen": None
}

DATA_FILE = "dataset.csv"
WIFI_FILE = "wifi_config.json"

LATEST_SENSOR = {
    "temperature": None,
    "humidity": None,
    "soil": None,
    "light": None
}

LATEST_NPK = {
    "nitrogen": None,
    "phosphorus": None,
    "potassium": None
}


# =====================================================
# HOME PAGE (FETCH PLANTS FROM DB)
# =====================================================
@app.route("/")
def home():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM plants WHERE status != 'deleted'")

    plants = cur.fetchall()
    conn.close()
    return render_template("index.html", plants=plants)

# =====================================================
# SAVE PLANT (DB)
# =====================================================
@app.route("/save-plant", methods=["POST"])
def save_plant():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO plants
        (name, type, soil_ph, age, soil, location, duration, interval, created_at, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        request.form.get("plant_name"),
        request.form.get("plant_type"),
        request.form.get("soil_ph"),
        request.form.get("plant_age"),
        request.form.get("soil_type"),
        request.form.get("location"),
        request.form.get("duration"),
        request.form.get("interval"),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "running"
    ))

    conn.commit()

    # 🔑 IMPORTANT: get plant_id just inserted
    plant_id = cur.lastrowid
    conn.close()

    # ---------- START LOGGING THREAD ----------
    plant = {
        "plant_id": plant_id,
        "interval": int(request.form.get("interval")),
        "status": "running"
    }

    PLANTS.append(plant)

    t = threading.Thread(
        target=log_plant_data,
        args=(plant,),
        daemon=True
    )
    t.start()

    return redirect("/")

# =====================================================
# DASHBOARD (PLANT + BOARD)
# =====================================================
@app.route("/dashboard/<int:plant_id>")
def dashboard(plant_id):
    conn = get_db()
    cur = conn.cursor()

    # 1️⃣ Fetch plant
    cur.execute("SELECT * FROM plants WHERE id = ?", (plant_id,))
    plant = cur.fetchone()

    # 2️⃣ Fetch latest board data
    cur.execute("""
        SELECT * FROM boards
        WHERE plant_id=?
        ORDER BY created_at DESC
        LIMIT 1
    """, (plant_id,))
    last_data = cur.fetchone()

    conn.close()

    # 3️⃣ ML Prediction ✅ (YAHI MISSING THA)
    prediction = None
    if last_data and model:
        prediction = predict_from_board(last_data)

    # 4️⃣ Send to dashboard
    return render_template(
        "dashboard.html",
        plant=plant,
        last_data=last_data,
        prediction=prediction
    )
# =====================================================
# ANALYTICS & ML PAGES
# =====================================================
@app.route("/analytics")
def analytics():
    return render_template("analytics.html")

@app.route("/ml")
def ml():
    return render_template("ml.html")

# =====================================================
# DEVICE STATUS & WIFI
# =====================================================
@app.route("/device")
def device_page():
    return render_template("device_status.html")

@app.route("/device-heartbeat", methods=["POST"])
def device_heartbeat():
    data = request.json or {}
    DEVICE_STATUS["connected"] = True
    DEVICE_STATUS["ip"] = data.get("ip")
    DEVICE_STATUS["rssi"] = data.get("rssi")
    DEVICE_STATUS["last_seen"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return jsonify({"ok": True})

@app.route("/device-status")
def device_status():
    if DEVICE_STATUS["last_seen"]:
        last = datetime.strptime(DEVICE_STATUS["last_seen"], "%Y-%m-%d %H:%M:%S")
        if datetime.now() - last > timedelta(seconds=10):
            DEVICE_STATUS["connected"] = False
    return jsonify(DEVICE_STATUS)

@app.route("/wifi")
def wifi_page():
    return render_template("wifi.html")

@app.route("/wifi-config", methods=["POST"])
def wifi_config():
    data = request.json or {}
    with open(WIFI_FILE, "w") as f:
        json.dump(data, f)
    return jsonify({"saved": True})

# =====================================================
# SENSOR & NPK
# =====================================================
@app.route("/sensor")
def sensors():
    return render_template("sensor.html")

@app.route("/sensor-data", methods=["POST"])
def sensor_data():
    data = request.json or {}
    for k in LATEST_SENSOR:
        if k in data:
            LATEST_SENSOR[k] = data[k]
    return jsonify({"ok": True})

@app.route("/npk-data", methods=["POST"])
def receive_npk():
    data = request.json or {}
    for k in LATEST_NPK:
        if k in data:
            LATEST_NPK[k] = data[k]
    return jsonify({"ok": True})

# =====================================================
# ML PREDICTION (USING DB DATA)
# =====================================================
def predict_from_board(board_row):
    features = [[
        board_row[2],  # temperature
        board_row[3],  # humidity
        board_row[4],  # soil
        board_row[5]   # light
    ]]
    pred = model.predict(features)[0]
    conf = max(model.predict_proba(features)[0]) * 100
    return pred, round(conf, 2)




@app.route("/predict/<int:plant_id>")
def predict_health(plant_id):
    if not model:
        return jsonify({"error": "Model not loaded"}), 500

    conn = get_db()
    cur = conn.cursor()

    # Get latest board row
    cur.execute("""
        SELECT * FROM boards
        WHERE plant_id=?
        ORDER BY created_at DESC
        LIMIT 1
    """, (plant_id,))
    last_data = cur.fetchone()

    conn.close()

    if not last_data:
        return jsonify({"error": "No sensor data available"}), 404

    # ML Prediction
    status, confidence = predict_from_board(last_data)

    return jsonify({
        "plant_id": plant_id,
        "prediction": status,
        "confidence": confidence
    })
    
# =====================================================
# STATUS UPDATE (Pause / Continue / Stop)
# =====================================================
@app.route("/status/<int:plant_id>/<state>")
def update_status(plant_id, state):
    if state not in ["running", "paused", "stopped"]:
       return "Invalid status", 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE plants SET status=? WHERE id=?", (state, plant_id))
    conn.commit()
    conn.close()
    return redirect("/")
# =====================================================
# SERVER ROUTE – EDIT PLANT
# =====================================================
@app.route("/edit/<int:plant_id>")
def edit_plant(plant_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT * FROM plants WHERE id = ?", (plant_id,))
    plant = cur.fetchone()

    cur.execute("SELECT * FROM plants ORDER BY id DESC")
    plants = cur.fetchall()

    conn.close()

    return render_template(
        "index.html",
        plants=plants,
        edit_plant=plant
    )
# =====================================================
# UPDATE ROUTE
# =====================================================
@app.route("/update-plant", methods=["POST"])
def update_plant():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        UPDATE plants SET
        name=?, type=?, soil_ph=?, age=?, soil=?,
        location=?, duration=?, interval=?
        WHERE id=?
    """, (
        request.form["plant_name"],
        request.form["plant_type"],
        request.form["soil_ph"],
        request.form["plant_age"],
        request.form["soil_type"],
        request.form["location"],
        request.form["duration"],
        request.form["interval"],
        request.form["plant_id"]
    ))

    conn.commit()
    conn.close()
    return redirect("/")

# =====================================================
#Dasboard data
# =====================================================
def insert_board_data(plant_id, data):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO boards
        (plant_id, temperature, humidity, soil, light,
         soil_ph, nitrogen, phosphorus, potassium, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        plant_id,
       data.get("temperature"),   # ✅ SAFE
        data.get("humidity"),
        data.get("soil"),
        data.get("light"),
        data.get("soil_ph"),
        data.get("nitrogen"),
        data.get("phosphorus"),
        data.get("potassium"),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ))

    conn.commit()
    conn.close()
# =====================================================
# Scheduler thread
# =====================================================
def background_scheduler():
    while True:
        conn = get_db()
        cur = conn.cursor()

        cur.execute("""
            SELECT id, interval, duration, created_at, status
            FROM plants
            WHERE status = 'running'
        """)
        plants = cur.fetchall()

        for plant in plants:
            plant_id, interval, duration, created_at, status = plant

            created_time = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
            end_time = created_time + timedelta(days=duration)

            # ⛔ Auto stop after duration
            if datetime.now() > end_time:
                cur.execute(
                    "UPDATE plants SET status='stopped' WHERE id=?",
                    (plant_id,)
                )
                conn.commit()
                continue

            # ⏱ Interval logic
            cur.execute("""
                SELECT created_at FROM boards
                WHERE plant_id=?
                ORDER BY created_at DESC LIMIT 1
            """, (plant_id,))
            last = cur.fetchone()

            should_log = False

            if not last:
                should_log = True
            else:
                last_time = datetime.strptime(last[0], "%Y-%m-%d %H:%M:%S")
                if datetime.now() - last_time >= timedelta(minutes=interval):
                    should_log = True
#random after real data come from sensor
            if should_log:
                dummy_data = {
                    "temperature": random.randint(20, 35),
                    "humidity": random.randint(40, 70),
                    "soil": random.randint(200, 600),
                    "light": random.randint(300, 900),
                    "soil_ph": random.uniform(5.5, 7.5),
                    "nitrogen": random.randint(10, 60),
                    "phosphorus": random.randint(10, 60),
                    "potassium": random.randint(10, 60)
                }

                insert_board_data(plant_id, dummy_data)

        conn.commit()
        conn.close()

        time.sleep(30)  # scheduler tick
# ===============================
# START BACKGROUND SCHEDULER
# ===============================
threading.Thread(
    target=background_scheduler,
    daemon=True
).start()
# =====================================================
# SENSOR DATA GENERATOR (Dummy / Replace with real board later)
# =====================================================
def read_sensor_data(plant):
    return {
        "temperature": round(random.uniform(20, 35), 2),
        "humidity": round(random.uniform(40, 80), 2),
        "soil": round(random.uniform(200, 600), 2),
        "light": round(random.uniform(300, 900), 2),
        "soil_ph": plant[3],   # manual pH from plant config
        "nitrogen": round(random.uniform(10, 40), 2),
        "phosphorus": round(random.uniform(10, 40), 2),
        "potassium": round(random.uniform(10, 40), 2),
    }
# =====================================================
# BACKGROUND SCHEDULER
# =====================================================
def background_scheduler():
    while True:
        conn = get_db()
        cur = conn.cursor()

        # Only running plants
        cur.execute("SELECT * FROM plants WHERE status='running'")
        plants = cur.fetchall()

        now = datetime.now()

        for plant in plants:
            plant_id = plant[0]
            interval = plant[8] * 60  # minutes → seconds
            duration_days = plant[7]

            created_at = datetime.strptime(plant[9], "%Y-%m-%d %H:%M:%S")
            end_time = created_at + timedelta(days=duration_days)

            # AUTO STOP
            if now >= end_time:
                cur.execute(
                    "UPDATE plants SET status='stopped' WHERE id=?",
                    (plant_id,)
                )
                conn.commit()
                continue

            # CHECK LAST INSERT
            cur.execute("""
                SELECT created_at FROM boards
                WHERE plant_id=?
                ORDER BY created_at DESC LIMIT 1
            """, (plant_id,))
            last = cur.fetchone()

            allow_insert = False
            if not last:
                allow_insert = True
            else:
                last_time = datetime.strptime(last[0], "%Y-%m-%d %H:%M:%S")
                if (now - last_time).total_seconds() >= interval:
                    allow_insert = True

            if allow_insert:
                sensor_data = read_sensor_data(plant)
                insert_board_data(plant_id, sensor_data)

        conn.close()
        time.sleep(5)


@app.route("/predict", methods=["POST"])
def predict():
    data = request.json
    return jsonify({
        "prediction": "NORMAL",
        "confidence": 0.82,
        "inference_time_ms": 45
    })


# -------- CSV INIT --------
def init_csv():
    if not os.path.exists(DATA_FILE):
        with open(DATA_FILE, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "timestamp",
                "plant_id",
                "temperature_c",
                "humidity_percent",
                "soil_moisture",
                "leaf_moisture_percent",
                "light_intensity",
                "soil_ph",
                "nitrogen",
                "phosphorus",
                "potassium"
            ])


# -------- DUMMY SENSOR READ --------
def read_sensors(plant_id):
    # Abhi dummy, baad me real sensors
    return {
        "temperature_c": 28 + plant_id,
        "humidity_percent": 65,
        "soil_moisture": 420,
        "leaf_moisture_percent": 55,
        "light_intensity": 300,
        "soil_ph": 6.8,
        "nitrogen": 45,
        "phosphorus": 32,
        "potassium": 28
    }


# -------- LOGGING LOOP --------
def log_plant_data(plant):
    while True:
        if plant["status"] != "running":
            time.sleep(5)
            continue

        sensor = read_sensors(plant["plant_id"])
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open(DATA_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                timestamp,
                plant["plant_id"],
                sensor["temperature_c"],
                sensor["humidity_percent"],
                sensor["soil_moisture"],
                sensor["leaf_moisture_percent"],
                sensor["light_intensity"],
                sensor["soil_ph"],
                sensor["nitrogen"],
                sensor["phosphorus"],
                sensor["potassium"]
            ])

        print(f"Logged plant {plant['plant_id']} at {timestamp}")
        time.sleep(plant["interval"] * 60)

# -------- START MONITORING --------
@app.route("/start-monitoring")
def start_monitoring():
    for plant in PLANTS:
        plant["status"] = "running"
    return redirect(url_for("home"))
@app.route("/delete/<int:plant_id>")
def delete_plant_ui(plant_id):

    # 1️⃣ Update status in DB (NO DELETE)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE plants SET status = 'deleted' WHERE id = ?",
        (plant_id,)
    )
    conn.commit()
    conn.close()

    # 2️⃣ Stop background logging (memory)
    for plant in PLANTS[:]:
        if plant["plant_id"] == plant_id:
            plant["status"] = "stopped"
            PLANTS.remove(plant)
            break

    return redirect("/")


# =====================================================
# RUN SERVER
# =====================================================
if __name__ == "__main__":
    #start background_scheduler
    threading.Thread(target=background_scheduler, daemon=True).start()

    #start flask server
    app.run(host="0.0.0.0", port=5000, debug=True)
