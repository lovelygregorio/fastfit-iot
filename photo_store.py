import json
import os
from datetime import datetime

DB_PATH = "data/photos.json"

def ensure_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if not os.path.exists(DB_PATH):
        with open(DB_PATH, "w") as f:
            json.dump([], f)

def add_photo(url: str, public_id: str):
    ensure_db()
    with open(DB_PATH, "r") as f:
        photos = json.load(f)

    photos.insert(0, {
        "url": url,
        "public_id": public_id,
        "timestamp": datetime.now().isoformat(timespec="seconds")
    })

    with open(DB_PATH, "w") as f:
        json.dump(photos, f, indent=2)

def get_photos(limit: int = 30):
    ensure_db()
    with open(DB_PATH, "r") as f:
        photos = json.load(f)
    return photos[:limit]

def delete_photo(public_id: str):
    ensure_db()

    with open(DB_PATH, "r") as f:
        photos = json.load(f)

    updated_photos = [
        photo for photo in photos
        if photo.get("public_id") != public_id
    ]

    with open(DB_PATH, "w") as f:
        json.dump(updated_photos, f, indent=2)

    return len(photos) != len(updated_photos)
