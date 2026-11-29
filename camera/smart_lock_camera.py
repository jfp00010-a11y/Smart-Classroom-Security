#!/usr/bin/env python3
"""Live person detection for Raspberry Pi / Picamera2.

For local setup and laptop viewing, see the repository README.

The HTTP server binds only to Raspberry Pi loopback, so the camera stream
is not broadcast to other devices on the hotspot.
"""

import json
import re
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import cv2
from picamera2 import Picamera2

BASE = Path(__file__).resolve().parent
MODEL_CONFIG = BASE / "deploy.prototxt"
MODEL_WEIGHTS = BASE / "mobilenet_iter_73000.caffemodel"
WIDTH, HEIGHT = 640, 480
STREAM_FPS = 10  # Browser refresh target; actual throughput may be lower.
DETECT_INTERVAL = 0.35  # Start a new inference no more often than this.
CONFIDENCE = 0.35
PORT = 8000
PHOTO_DIR = BASE / "detections"
# Save one photo at most every 2 seconds while a person is detected.
PHOTO_INTERVAL_SECONDS = 2.0
PHOTO_JPEG_QUALITY = 90
GALLERY_LIMIT = 30  # Show only 30 recent photos; older files remain on disk.
PHOTO_NAME = re.compile(r"person_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_\d{6}\.jpg\Z")
photo_lock = threading.Lock()
photo_history = deque(maxlen=GALLERY_LIMIT)

# Keep CPU usage reasonable on the Raspberry Pi 3 B+.
cv2.setNumThreads(2)

frame_lock = threading.Lock()
latest_frame = None
latest_frame_number = 0
latest_boxes = []  # (x1, y1, x2, y2, score)
last_detection_at = 0.0
stop_event = threading.Event()


def capture_frames(camera):
    global latest_frame, latest_frame_number
    while not stop_event.is_set():
        try:
            frame = camera.capture_array()
            # On this Picamera2 image, RGB888 is in BGR order for OpenCV.
            # The camera is physically upside down in this prototype.
            frame = cv2.rotate(frame, cv2.ROTATE_180)
            with frame_lock:
                latest_frame = frame
                latest_frame_number += 1
        except Exception as exc:
            print(f"Camera capture failed: {exc}", flush=True)
            stop_event.set()
            break


def detect_people():
    global latest_boxes, last_detection_at
    net = cv2.dnn.readNetFromCaffe(str(MODEL_CONFIG), str(MODEL_WEIGHTS))
    seen_frame_number = -1
    next_detection = 0.0
    last_photo_at = -float("inf")

    while not stop_event.is_set():
        now = time.monotonic()
        if now < next_detection:
            stop_event.wait(min(0.1, next_detection - now))
            continue

        with frame_lock:
            if latest_frame is None or latest_frame_number == seen_frame_number:
                frame = None
            else:
                frame = latest_frame.copy()
                seen_frame_number = latest_frame_number

        if frame is None:
            stop_event.wait(0.05)
            continue

        # Detection runs in a separate thread so it does not block capture.
        blob = cv2.dnn.blobFromImage(
            frame, 0.007843, (300, 300), (127.5, 127.5, 127.5),
            swapRB=False, crop=False
        )
        net.setInput(blob)
        results = net.forward()
        boxes = []
        frame_h, frame_w = frame.shape[:2]
        for i in range(results.shape[2]):
            label_id = int(results[0, 0, i, 1])
            score = float(results[0, 0, i, 2])
            if label_id != 15 or score < CONFIDENCE:
                continue
            x1, y1, x2, y2 = (
                results[0, 0, i, 3:7] *
                [frame_w, frame_h, frame_w, frame_h]
            ).astype(int)
            x1 = max(0, min(int(x1), frame_w - 1))
            y1 = max(0, min(int(y1), frame_h - 1))
            x2 = max(0, min(int(x2), frame_w))
            y2 = max(0, min(int(y2), frame_h))
            if x2 > x1 and y2 > y1:
                boxes.append((x1, y1, x2, y2, score))

        # Save an annotated photo approximately every 2 seconds while
        # at least one person is detected; no photos when nobody is visible.
        # Runs in the detection thread, independent of the MJPEG web stream.
        detection_time = time.monotonic()
        if boxes and detection_time - last_photo_at >= PHOTO_INTERVAL_SECONDS:
            photo = frame.copy()
            for x1, y1, x2, y2, score in boxes:
                cv2.rectangle(photo, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(photo, f"Person {score:.2f}",
                            (x1, max(22, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
            stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
            path = PHOTO_DIR / f"person_{stamp}.jpg"
            try:
                saved = cv2.imwrite(
                    str(path), photo,
                    [int(cv2.IMWRITE_JPEG_QUALITY), PHOTO_JPEG_QUALITY]
                )
            except (OSError, cv2.error) as exc:
                saved = False
                print(f"Could not save photo: {exc}", flush=True)
            if saved:
                last_photo_at = detection_time
                with photo_lock:
                    photo_history.append(path.name)
                print(f"PHOTO SAVED: {path}", flush=True)
            else:
                print("Could not save photo. Check disk space.", flush=True)

        with frame_lock:
            latest_boxes = boxes
            last_detection_at = detection_time
        print(f"People detected: {len(boxes)}", flush=True)
        next_detection = time.monotonic() + DETECT_INTERVAL


HTML = b"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Capstone - Live Camera & Photo Gallery</title>
<style>
  *{box-sizing:border-box}
  body{margin:0;background:#101720;color:#e9eef5;font-family:system-ui,Arial,sans-serif}
  main{width:min(1080px,96vw);margin:0 auto;padding:18px 0 44px}
  header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-bottom:18px}
  h1{font-size:clamp(21px,3vw,30px);margin:0}
  h2{margin:0;font-size:19px}
  .pill{border:1px solid #365c4a;border-radius:20px;padding:5px 12px;color:#9af2ba;font-size:13px}
  .panel{padding:14px;border:1px solid #2c394a;border-radius:14px;background:#192330;margin-bottom:20px}
  .sub{color:#b3c1cf;font-size:14px;line-height:1.5}
  .stream{display:block;max-width:960px;width:100%;height:auto;min-height:160px;margin:12px auto 8px;border-radius:10px;background:#0b0e12}
  .gallery-head{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}
  #gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}
  .shot{display:block;overflow:hidden;text-decoration:none;color:inherit;border-radius:10px;border:1px solid #364557;background:#101720}
  .shot:hover{border-color:#82b6ff}
  .shot img{width:100%;aspect-ratio:4/3;object-fit:cover;display:block;background:#202a36}
  .shot span{display:block;padding:8px 10px;color:#b3c1cf;font-size:13px}
  #empty{color:#b3c1cf;font-size:14px}
  a:focus-visible{outline:3px solid #82b6ff}
</style>
</head>
<body>
<main>
  <header><h1>Smart Lock - Camera System</h1><span class="pill">Live + automatic photos</span></header>
  <section class="panel">
    <h2>Live Camera</h2>
    <img class="stream" src="/stream.mjpg" alt="Live camera with person detection">
    <div class="sub">Person detection with MobileNet SSD. One photo approximately every 2 seconds while a person is detected.</div>
  </section>
  <section class="panel">
    <div class="gallery-head"><h2>Detection Photos</h2><span id="count" class="sub">Loading...</span></div>
    <div id="gallery" aria-live="off"></div>
    <p id="empty">Loading photos...</p>
    <p class="sub">Showing the 30 most recent photos from this session. Photos are stored on the Raspberry Pi in the detections folder alongside the script and automatically deleted when the program starts again. Click a photo to view it full size.</p>
  </section>
  <p class="sub">Experimental prototype. This camera does not control the door lock.</p>
</main>
<script>
const gallery = document.getElementById('gallery');
const empty = document.getElementById('empty');
const count = document.getElementById('count');
let previousNames = '';
async function updateGallery() {
  try {
    const response = await fetch('/api/photos', {cache: 'no-store'});
    if (!response.ok) throw Error('HTTP ' + response.status);
    const data = await response.json();
    const photos = data.photos;
    count.textContent = photos.length + ' recent photos';
    empty.textContent = photos.length ? '' : 'No photos yet. Step in front of the camera to start capturing.';
    empty.hidden = photos.length > 0;
    const names = photos.map(p => p.name).join('|');
    if (names === previousNames) return;
    previousNames = names;
    const fragment = document.createDocumentFragment();
    for (const photo of photos) {
      const item = document.createElement('a');
      item.className = 'shot';
      item.href = photo.url;
      item.target = '_blank';
      item.rel = 'noopener';
      item.title = 'View full-size photo';
      const img = document.createElement('img');
      img.src = photo.url;
      img.alt = 'Person detected: ' + photo.time;
      img.loading = 'lazy';
      const label = document.createElement('span');
      label.textContent = photo.time;
      item.append(img, label);
      fragment.append(item);
    }
    gallery.replaceChildren(fragment);
  } catch (error) {
    count.textContent = 'Gallery unavailable';
    if (!gallery.children.length) {
      empty.hidden = false;
      empty.textContent = 'Could not load photos. Check your connection.';
    }
  }
}
updateGallery();
setInterval(updateGallery, 3000);
</script>
</body></html>"""


def get_recent_photos():
    # Newest first; list is updated by detector, so browsing never scans
    # a growing directory on the Raspberry Pi.
    with photo_lock:
        names = list(reversed(photo_history))
    items = []
    for name in names:
        if not PHOTO_NAME.fullmatch(name):
            continue
        try:
            timestamp = datetime.strptime(name, "person_%Y-%m-%d_%H-%M-%S_%f.jpg")
        except ValueError:
            continue
        items.append({
            "name": name,
            "time": timestamp.strftime("%b %d, %Y %I:%M:%S %p"),
            "url": "/photos/" + quote(name),
        })
    return items


class CameraHandler(BaseHTTPRequestHandler):
    def log_message(self, format_string, *args):
        # Avoid printing a log for every browser/video request.
        pass

    def respond_bytes(self, payload, content_type, cache_control="no-store"):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        # Allow links with query params (including browser/ChatGPT UTM params).
        request_path = urlsplit(self.path).path
        if request_path in ("/", "/index.html"):
            try:
                self.respond_bytes(HTML, "text/html; charset=utf-8")
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if request_path == "/api/photos":
            payload = json.dumps({"photos": get_recent_photos()}).encode("utf-8")
            try:
                self.respond_bytes(payload, "application/json; charset=utf-8")
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if request_path.startswith("/photos/"):
            name = unquote(request_path[len("/photos/"):])
            # Only serve files created by this detector, never arbitrary paths.
            if not PHOTO_NAME.fullmatch(name):
                self.send_error(404, "Not Found")
                return
            path = PHOTO_DIR / name
            try:
                with path.open("rb") as fp:
                    data = fp.read()
            except OSError:
                self.send_error(404, "Not Found")
                return
            try:
                self.respond_bytes(data, "image/jpeg", "private, max-age=86400")
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if request_path != "/stream.mjpg":
            self.send_error(404, "Not Found")
            return

        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        frame_interval = 1.0 / STREAM_FPS

        while not stop_event.is_set():
            loop_start = time.monotonic()
            with frame_lock:
                frame = None if latest_frame is None else latest_frame.copy()
                boxes = list(latest_boxes)
                age = time.monotonic() - last_detection_at

            if frame is None:
                stop_event.wait(0.08)
                continue

            # Stale detections must not remain visible indefinitely.
            if age > 4.0:
                boxes = []
                text = "Analyzing..."
            else:
                text = f"People: {len(boxes)}"
            for x1, y1, x2, y2, score in boxes:
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(frame, f"Person {score:.2f}",
                            (x1, max(22, y1 - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
            cv2.putText(frame, text, (12, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

            success, encoded = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 65]
            )
            if not success:
                continue
            payload = encoded.tobytes()
            try:
                self.wfile.write(
                    b"--frame\r\nContent-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
                    + payload + b"\r\n"
                )
            except (BrokenPipeError, ConnectionResetError, OSError):
                break
            stop_event.wait(max(0, frame_interval - (time.monotonic() - loop_start)))


def clear_previous_photos():
    """Remove only photos created by this app, at the start of each session.

    Do not delete unrelated images, other files, directories or symlinks.
    """
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    deleted = 0
    for path in PHOTO_DIR.iterdir():
        if not PHOTO_NAME.fullmatch(path.name):
            continue
        if path.is_symlink() or not path.is_file():
            continue
        try:
            path.unlink()
            deleted += 1
        except OSError as exc:
            raise RuntimeError(f"Could not remove old photo: {path}: {exc}") from exc

    with photo_lock:
        photo_history.clear()
    print(f"New camera session: deleted {deleted} old photos from {PHOTO_DIR}", flush=True)


def main():
    for file in (MODEL_CONFIG, MODEL_WEIGHTS):
        if not file.is_file():
            raise SystemExit(f"Missing model file: {file}")

    # New session: start with an empty gallery and detections directory.
    # Photos are removed ONLY when this program is launched, not on browser refresh.
    clear_previous_photos()
    print(f"Automatic photos will be saved in: {PHOTO_DIR}", flush=True)

    camera = Picamera2()
    camera.configure(camera.create_video_configuration(
        main={"size": (WIDTH, HEIGHT), "format": "RGB888"},
        controls={"FrameRate": 15}
    ))
    camera.start()
    time.sleep(1)

    threading.Thread(target=capture_frames, args=(camera,), daemon=True).start()
    threading.Thread(target=detect_people, daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", PORT), CameraHandler)
    server.daemon_threads = True
    print(f"Camera + photo gallery live on Raspberry Pi port {PORT}.", flush=True)
    print("From Windows, use the existing SSH tunnel and open http://127.0.0.1:8001/")
    print("Press Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print("Stopping...", flush=True)
    finally:
        stop_event.set()
        server.server_close()
        camera.stop()
        camera.close()


if __name__ == "__main__":
    main()
