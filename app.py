#!/usr/bin/env python3
import time
import os
import json
import io
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, Response, jsonify
from sense_hat import SenseHat
from picamera2 import Picamera2
from PIL import Image

import paho.mqtt.client as mqtt
from cloudinary_uploader import upload_image, delete_image


# mqtt details
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_TOPIC = "/lovelyg/event/fastfit"

mqtt_client = mqtt.Client()
mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
mqtt_client.loop_start()


# project folders
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
STATE_DIR = os.path.join(BASE_DIR, "state")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(STATE_DIR, exist_ok=True)

STATE_PATH = os.path.join(STATE_DIR, "fastfit.json")
PHOTOS_PATH = os.path.join(STATE_DIR, "photos.json")
HISTORY_PATH = os.path.join(STATE_DIR, "history.json")


# sense hat setup
sense = SenseHat()
sense.clear()


# camera setup
picam2 = Picamera2()
picam2.configure(picam2.create_video_configuration(main={"size": (1280, 720)}))
picam2.start()
time.sleep(0.3)


# flask app
app = Flask(__name__)


@app.route("/debug/routes")
def debug_routes():
    return "<br>".join(sorted([str(r) for r in app.url_map.iter_rules()]))


# create json files if they do not exist
def init_files():
    if not os.path.exists(STATE_PATH):
        with open(STATE_PATH, "w") as f:
            json.dump(
                {
                    "fast_hours": 0,
                    "exercise_done": False,
                    "label": "IDLE",
                    "last_image": None,
                    "iso": None
                },
                f,
                indent=2
            )

    if not os.path.exists(PHOTOS_PATH):
        with open(PHOTOS_PATH, "w") as f:
            json.dump([], f, indent=2)

    if not os.path.exists(HISTORY_PATH):
        with open(HISTORY_PATH, "w") as f:
            json.dump([], f, indent=2)


# load current state
def load_state():
    with open(STATE_PATH, "r") as f:
        return json.load(f)


# save state with timestamp
def save_state(state):
    state["iso"] = datetime.now().isoformat(timespec="seconds")
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)
    return state


# save photo url + public_id
def save_photo(url, public_id):
    with open(PHOTOS_PATH, "r") as f:
        photos = json.load(f)

    photos.insert(0, {
        "url": url,
        "public_id": public_id,
        "iso": datetime.now().isoformat(timespec="seconds")
    })

    with open(PHOTOS_PATH, "w") as f:
        json.dump(photos, f, indent=2)


# log history entry
def log_history(event, state, image_url=None):
    entry = {
        "date": datetime.now().date().isoformat(),
        "iso": datetime.now().isoformat(timespec="seconds"),
        "event": event,
        "fast_hours": state["fast_hours"],
        "exercise_done": state["exercise_done"],
        "label": state["label"],
        "image": image_url
    }

    with open(HISTORY_PATH, "r") as f:
        history = json.load(f)

    history.append(entry)

    with open(HISTORY_PATH, "w") as f:
        json.dump(history, f, indent=2)


# load recent photos
def load_photos(limit=30):
    with open(PHOTOS_PATH, "r") as f:
        return json.load(f)[:limit]


# load today's history
def load_today_history(limit=10):
    today = datetime.now().date().isoformat()
    with open(HISTORY_PATH, "r") as f:
        history = json.load(f)

    return [h for h in reversed(history) if h["date"] == today][:limit]


# blink leds
def blink(r, g, b, times=4):
    for _ in range(times):
        sense.clear(r, g, b)
        time.sleep(0.25)
        sense.clear()
        time.sleep(0.25)


# apply logic and update sense hat
def apply_rules(state, silent=False, trigger=None):
    fast = int(state.get("fast_hours", 0))
    exercise = bool(state.get("exercise_done", False))

    if fast == 0 and not exercise:
        label = "IDLE"
    elif fast >= 16 and exercise:
        label = "FASTED FIT"
    elif fast >= 24:
        label = "GOAL!"
    elif fast >= 16:
        label = "FAST"
    elif exercise:
        label = "FIT"
    else:
        label = "IDLE"

    state["label"] = label

    if silent:
        return state

    if trigger == "CAPTURE":
        blink(0, 0, 255)
        sense.show_message("CAPTURE", scroll_speed=0.07)
        sense.clear()
        return state

    if label == "IDLE":
        blink(255, 0, 0)
        sense.show_message("FAT", text_colour=[255, 0, 0], scroll_speed=0.07)
    elif label == "FAST":
        blink(255, 255, 255)
        sense.show_message("Good Job!", scroll_speed=0.07)
    elif label == "FIT":
        sense.show_message("FIT", text_colour=[0, 255, 0], scroll_speed=0.07)
    elif label == "FASTED FIT":
        sense.show_message("FASTED FIT", text_colour=[255, 255, 0], scroll_speed=0.07)
    elif label == "GOAL!":
        blink(0, 0, 255)
        sense.show_message("GOAL!", text_colour=[0, 0, 255], scroll_speed=0.07)

    sense.clear()
    return state


# main dashboard
@app.route("/")
def index():
    return render_template(
        "index.html",
        state=load_state(),
        photos=load_photos(),
        today_history=load_today_history()
    )


# delete photo using cloudinary public_id (supports folder paths)
@app.route("/photo/delete/<path:public_id>", methods=["POST"])
def delete_photo_route(public_id):
    with open(PHOTOS_PATH, "r") as f:
        photos = json.load(f)

    # find and remove matching photo
    deleted = None
    updated = []
    for p in photos:
        if p.get("public_id") == public_id and deleted is None:
            deleted = p
        else:
            updated.append(p)

    if deleted is None:
        return "not found", 404

    with open(PHOTOS_PATH, "w") as f:
        json.dump(updated, f, indent=2)

    # delete from cloudinary too (best effort)
    try:
        delete_image(public_id)
    except Exception as e:
        print("cloudinary delete failed:", e)

    state = load_state()
    log_history("PHOTO_DELETE", state, image_url=deleted.get("url"))

    return redirect(url_for("index"))


# camera stream generator
def generate_stream():
    while True:
        frame = picam2.capture_array()
        img = Image.fromarray(frame).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + buf.getvalue() +
            b"\r\n"
        )
        time.sleep(0.15)


# camera stream route
@app.route("/stream.mjpg")
def stream():
    return Response(generate_stream(), mimetype="multipart/x-mixed-replace; boundary=frame")


# quick action buttons
@app.route("/quick", methods=["POST"])
def quick():
    state = load_state()
    action = request.form.get("action")

    if action == "FAST16":
        state["fast_hours"] = 16
        state["exercise_done"] = False
    elif action == "FAST24":
        state["fast_hours"] = 24
        state["exercise_done"] = False
    elif action == "FIT":
        state["exercise_done"] = True
    elif action == "RESET":
        state["fast_hours"] = 0
        state["exercise_done"] = False
    elif action == "NONE":
        state["fast_hours"] = 0
        state["exercise_done"] = False

    state = apply_rules(state, trigger=action)
    save_state(state)
    log_history(action, state)
    mqtt_client.publish(MQTT_TOPIC, json.dumps(state))

    return redirect(url_for("index"))


# capture photo
@app.route("/capture", methods=["POST"])
def capture():
    filename = f"progress_{int(time.time())}.jpg"
    local_path = os.path.join(STATIC_DIR, filename)

    picam2.capture_file(local_path)

    # upload to cloudinary and store both url + public_id
    secure_url, public_id = upload_image(local_path)

    state = load_state()
    state["last_image"] = secure_url

    state = apply_rules(state, trigger="CAPTURE")
    save_state(state)
    save_photo(secure_url, public_id)
    log_history("CAPTURE", state, image_url=secure_url)

    mqtt_client.publish(MQTT_TOPIC, json.dumps(state))
    return redirect(url_for("index"))


# api endpoint
@app.route("/api/state")
def api_state():
    return jsonify(load_state())


# start app
if __name__ == "__main__":
    init_files()
    sense.show_message("FASTFIT IoT", scroll_speed=0.07)
    sense.clear()

    state = apply_rules(load_state(), silent=True)
    save_state(state)

    try:
        app.run(host="0.0.0.0", port=5002, debug=False, threaded=True)
    finally:
        picam2.stop()
        sense.clear()
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
