import os
from datetime import datetime

from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import mysql.connector
import numpy as np
from PIL import Image

from tensorflow.keras.models import load_model
from tensorflow.keras.preprocessing import image as kimage
from tensorflow.keras.applications.efficientnet import preprocess_input
from sklearn.preprocessing import MinMaxScaler

# -----------------------
# Configuration
# -----------------------
UPLOAD_DIR = "uploads"
MODEL_DIR = "models"
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "root",         # change if needed
    "password": "",         # change if needed
    "database": "weather_db",
    "port": 3306,
}

MODEL_PATHS = {
    "temp": os.path.join(MODEL_DIR, "temp_predictor.h5"),
    "rain": os.path.join(MODEL_DIR, "rain_predictor.h5"),
    "cloud": os.path.join(MODEL_DIR, "cloud_classifier.h5"),
}

SEQ_LEN = 36
FEATURE_ORDER = ["tempC", "humidity", "pressure", "ldr", "rain", "cloudcover"]

CLOUD_LABELS = [
    "High Cumuliform",
    "Cumulus",
    "Cirriform",
    "Stratocumulus",
    "Clear Sky",
    "Stratiform",
    "Cumulonimbus",
]

CLOUDCOVER_MAP = {
    "Clear Sky": 0,
    "Cirriform": 2,
    "High Cumuliform": 3,
    "Cumulus": 4,
    "Stratocumulus": 5,
    "Stratiform": 6,
    "Cumulonimbus": 8,
}

os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="static", static_url_path="/static")

# -----------------------
# DB helper
# -----------------------
def get_db():
    return mysql.connector.connect(**DB_CONFIG)


def allowed_file(fname: str) -> bool:
    return "." in fname and fname.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def ts_to_local_string(dt):
    """Convert datetime to 'YYYY-MM-DD HH:MM:SS' string for JS local parsing."""
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# -----------------------
# Load models
# -----------------------
print("Loading models...")
temp_model = load_model(MODEL_PATHS["temp"], compile=False)
rain_model = load_model(MODEL_PATHS["rain"], compile=False)
cloud_model = load_model(MODEL_PATHS["cloud"], compile=False)
print("Models loaded.")

scaler = MinMaxScaler()

# -----------------------
# Helper: fetch last N readings
# -----------------------
def fetch_last_n_readings(n=SEQ_LEN):
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM sensor_data ORDER BY ts DESC LIMIT %s", (n,))
    rows = cur.fetchall()
    conn.close()
    # newest -> oldest  -> reverse -> oldest -> newest
    return list(reversed(rows))


# -----------------------
# Helper: multi-step forecast (1,2,3 hours)
# -----------------------
def forecast_multi_step():
    rows = fetch_last_n_readings(SEQ_LEN)
    if len(rows) < SEQ_LEN:
        return None, f"Need {SEQ_LEN - len(rows)} more readings"

    mat = []
    for r in rows:
        mat.append(
            [
                r["tempC"],
                r["humidity"],
                r["pressure"],
                r["ldr"],
                r["rain"],
                r["cloudcover"],
            ]
        )
    X = np.array(mat, dtype=float)
    Xs = scaler.fit_transform(X)
    Xs = Xs.reshape(1, Xs.shape[0], Xs.shape[1])

    forecasts = []
    # simple: run the same input and label horizons as 1/2/3h
    for h in range(1, 4):
        p_temp = float(temp_model.predict(Xs, verbose=0)[0][0])
        p_rain = float(rain_model.predict(Xs, verbose=0)[0][0])
        forecasts.append(
            {
                "horizon_hours": h,
                "temp": p_temp,
                "rain_prob": p_rain,
            }
        )

    return forecasts, None


# -----------------------
# API: sensor data from ESP32
# -----------------------
@app.route("/api/sensor", methods=["POST"])
def api_sensor():
    """
    JSON from ESP32 sensor:
    {
      "node_id": "esp32-sensor-1",
      "tempC": ...,
      "humidity": ...,
      "pressure": ...,
      "ldr": ...,
      "rain": ...,
      "cloudcover": ...
      // timestamp from board is ignored, we use laptop time
    }
    """
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400

    try:
        node_id = data.get("node_id", "esp32")
        # use laptop local time
        ts = datetime.now()

        vals = {
            "tempC": float(data.get("tempC", 0.0)),
            "humidity": float(data.get("humidity", 0.0)),
            "pressure": float(data.get("pressure", 0.0)),
            "ldr": float(data.get("ldr", 0.0)),
            "rain": float(data.get("rain", 0.0)),
            "cloudcover": int(data.get("cloudcover", 0)),
        }
    except Exception as e:
        return jsonify({"error": "Bad payload", "detail": str(e)}), 400

    conn = get_db()
    cur = conn.cursor()
    insert_sql = (
        "INSERT INTO sensor_data (node_id, ts, tempC, humidity, pressure, ldr, rain, cloudcover) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    cur.execute(
        insert_sql,
        (
            node_id,
            ts,
            vals["tempC"],
            vals["humidity"],
            vals["pressure"],
            vals["ldr"],
            vals["rain"],
            vals["cloudcover"],
        ),
    )
    sensor_id = cur.lastrowid
    conn.commit()
    conn.close()

    # run multi-step forecast (1,2,3 hours)
    forecasts, err = forecast_multi_step()
    if err is not None:
        return jsonify({"status": "OK", "sensor_id": sensor_id, "message": err})

    # store predictions in DB (optional)
    conn = get_db()
    cur = conn.cursor()
    pred_sql = (
        "INSERT INTO predictions (sensor_id, image_id, ts, horizon_hours, "
        "predicted_temp, rain_probability, cloud_type, cloudcover_used) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    now_ts = datetime.now()
    for f in forecasts:
        cur.execute(
            pred_sql,
            (
                sensor_id,
                None,
                now_ts,
                f["horizon_hours"],
                f["temp"],
                f["rain_prob"],
                None,
                vals["cloudcover"],
            ),
        )
    conn.commit()
    conn.close()

    return jsonify(
        {
            "status": "OK",
            "sensor_id": sensor_id,
            "forecasts": [
                {
                    "horizon_hours": f["horizon_hours"],
                    "temp": float(f["temp"]),
                    "rain_prob": float(f["rain_prob"]),
                }
                for f in forecasts
            ],
        }
    )


# -----------------------
# API: cloud image from ESP32-CAM
# -----------------------
@app.route("/api/cloud", methods=["POST"])
def api_cloud():
    """
    multipart/form-data:
      - image: file

    We use laptop local time for ts and filename.
    """
    if "image" not in request.files:
        return jsonify({"error": "No 'image' field"}), 400

    file = request.files["image"]
    if file.filename == "" or not allowed_file(file.filename):
        return jsonify({"error": "Invalid filename"}), 400

    # Laptop local time for filename and DB ts
    now = datetime.now()
    # 12-hour in name so it's human-readable, but DB keeps full datetime
    ts_for_name = now.strftime("%Y%m%d_%I%M%S%p")
    safe_name = secure_filename(file.filename)
    fname = f"{ts_for_name}_{safe_name}"
    save_path = os.path.join(UPLOAD_DIR, fname)
    file.save(save_path)

    ts = now  # DB timestamp

    # classify image
    img = Image.open(save_path).convert("RGB").resize((224, 224))
    arr = kimage.img_to_array(img)
    arr = np.expand_dims(arr, axis=0)
    arr = preprocess_input(arr)
    preds = cloud_model.predict(arr, verbose=0)[0]
    idx = int(np.argmax(preds))
    cloud_type = CLOUD_LABELS[idx] if idx < len(CLOUD_LABELS) else "Unknown"
    confidence = float(preds[idx])
    cloudcover_est = CLOUDCOVER_MAP.get(cloud_type, 4)

    # insert into images table
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO images (filename, ts, cloud_type, confidence) "
        "VALUES (%s,%s,%s,%s)",
        (fname, ts, cloud_type, confidence),
    )
    image_id = cur.lastrowid
    conn.commit()

    # find nearest sensor_data row within ±5 minutes and store predictions combining both
    cur.execute(
        """
        SELECT id
        FROM sensor_data
        WHERE ABS(TIMESTAMPDIFF(SECOND, ts, %s)) <= 300
        ORDER BY ABS(TIMESTAMPDIFF(SECOND, ts, %s))
        LIMIT 1
        """,
        (ts, ts),
    )
    row = cur.fetchone()
    sensor_id = row[0] if row else None

    forecasts, err = forecast_multi_step()
    if forecasts is not None and sensor_id is not None:
        pred_sql = (
            "INSERT INTO predictions (sensor_id, image_id, ts, horizon_hours, "
            "predicted_temp, rain_probability, cloud_type, cloudcover_used) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)"
        )
        now_ts = datetime.now()
        for f in forecasts:
            cur.execute(
                pred_sql,
                (
                    sensor_id,
                    image_id,
                    now_ts,
                    f["horizon_hours"],
                    f["temp"],
                    f["rain_prob"],
                    cloud_type,
                    cloudcover_est,
                ),
            )
        conn.commit()

    conn.close()

    return jsonify(
        {
            "status": "OK",
            "filename": fname,
            "cloud_type": cloud_type,
            "confidence": round(confidence, 3),
            "cloudcover_estimate": cloudcover_est,
            "linked_sensor_id": sensor_id,
        }
    )


# -----------------------
# Endpoint: fetch latest + last 10 records (for UI)
# -----------------------
@app.route("/latest", methods=["GET"])
def latest():
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    # last sensor row
    cur.execute("SELECT * FROM sensor_data ORDER BY ts DESC LIMIT 1")
    last_sensor = cur.fetchone()

    # last 10 sensor rows for table
    cur.execute(
        """
        SELECT
            id AS sensor_id,
            ts,
            tempC,
            humidity,
            pressure,
            ldr,
            rain,
            cloudcover
        FROM sensor_data
        ORDER BY ts DESC
        LIMIT 10
        """
    )
    last10 = cur.fetchall()

    # last image
    cur.execute(
        "SELECT id, filename, ts, cloud_type, confidence "
        "FROM images ORDER BY ts DESC LIMIT 1"
    )
    last_image = cur.fetchone()

    conn.close()

    # build predictions freshly from history
    forecasts, err = forecast_multi_step()
    predictions = forecasts if forecasts is not None else []

    # format timestamps so JS treats them as local time
    if last_sensor and "ts" in last_sensor:
        last_sensor["ts"] = ts_to_local_string(last_sensor["ts"])

    for r in last10:
        if "ts" in r:
            r["ts"] = ts_to_local_string(r["ts"])

    if last_image and "ts" in last_image:
        last_image["ts"] = ts_to_local_string(last_image["ts"])

    return jsonify(
        {
            "last_sensor": last_sensor,
            "predictions": predictions,
            "last_image": last_image,
            "last10": last10,
        }
    )


# -----------------------
# Serve uploaded images
# -----------------------
@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


# -----------------------
# Serve frontend (index.html in static)
# -----------------------
@app.route("/")
def index():
    return app.send_static_file("index.html")


if __name__ == "__main__":
    # run on all interfaces so ESP32/ESP32-CAM can reach it
    app.run(host="0.0.0.0", port=5000, debug=True)
