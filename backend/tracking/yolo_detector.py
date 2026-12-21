"""DetectorService adapter for a locally owned Ultralytics worker process."""
import hashlib
import logging
import math
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import uuid

from .contracts import DetectionEvent
from .yolo_protocol import read_message, write_message

LOG = logging.getLogger("tracking.yolo")


def application_root():
    return Path(sys.executable).resolve().parents[2] if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]


class YoloDetector:
    simulated = False

    def __init__(self, model_path, python_executable=None, device="auto", timeout=3,
                 startup_timeout=60, command=None):
        self.available = False
        self.class_names = ()
        self._process = None
        self._lock = threading.RLock()
        self._responses = queue.Queue(maxsize=2)
        self.timeout = float(timeout)
        self._closed = False
        self._ready = False
        self._inflight = False
        model_path = Path(model_path).expanduser().resolve()
        if not model_path.is_file():
            raise FileNotFoundError(f"YOLO model not found: {model_path}")
        digest = hashlib.sha256(model_path.read_bytes()).hexdigest()[:12]
        self.model_version = f"{model_path.name}@{digest}"
        root = application_root()
        config_dir = root / "runtime-config" / "ultralytics"
        (config_dir / "Ultralytics").mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, TRACKING_MODEL_PATH=str(model_path), TRACKING_YOLO_DEVICE=str(device),
                   YOLO_CONFIG_DIR=str(config_dir), YOLO_AUTOINSTALL="false", PYTHONIOENCODING="utf-8")
        # Python 3.12 backend dependencies must not leak into a Python 3.9 worker.
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        worker = Path(__file__).with_name("yolo_worker.py")
        executable = str(python_executable or sys.executable)
        bundled_worker = root / "runtime" / "ItemTrackingYolo" / "ItemTrackingYolo.exe"
        worker_command = command or ([str(bundled_worker)] if bundled_worker.is_file() and not python_executable
                                     else [executable, "-u", str(worker)])
        try:
            self._process = subprocess.Popen(worker_command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             stderr=None, env=env, cwd=root,
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self._reader = threading.Thread(target=self._read_responses, name="yolo-output", daemon=True)
            self._reader.start()
            ready = self._receive(startup_timeout)
            if ready.get("type") != "ready":
                raise RuntimeError("YOLO worker failed: " + ready.get("message", "invalid handshake"))
            names = ready["classes"]
            if not isinstance(names, list) or not names or any(not isinstance(n, str) or not n for n in names):
                raise ValueError("YOLO worker returned invalid model classes")
            self.class_names = tuple(names)
            self.device = ready["device"]
            self.available = True
            self._ready = True
            LOG.info("Loaded %s, classes=%s, device=%s, ultralytics=%s, torch=%s", self.model_version,
                     len(names), self.device, ready.get("ultralytics_version"), ready.get("torch_version"))
        except Exception:
            self.close()
            raise

    def _read_responses(self):
        try:
            while not self._closed:
                header, payload = read_message(self._process.stdout)
                if payload:
                    raise ValueError("unexpected YOLO response payload")
                self._responses.put_nowait(header)
        except Exception as exc:
            try:
                self._responses.put_nowait(exc)
            except queue.Full:
                pass

    def _receive(self, timeout):
        try:
            reply = self._responses.get(timeout=timeout)
        except queue.Empty as exc:
            raise TimeoutError("YOLO worker did not respond within the configured timeout") from exc
        if isinstance(reply, Exception):
            raise RuntimeError("YOLO worker connection ended") from reply
        return reply

    def detect(self, frame, settings):
        with self._lock:
            if self._closed or not self.available:
                raise RuntimeError("YOLO detector is closed; restart backend to reload")
            self._inflight = True
            try:
                request_id = uuid.uuid4().hex
                deadline = time.monotonic() + self.timeout
                sent, write_errors = threading.Event(), []

                def send():
                    try:
                        write_message(self._process.stdin, {"type": "detect", "request_id": request_id,
                                      "shape": list(frame.image.shape), "settings": settings}, frame.image.tobytes())
                    except Exception as exc:
                        write_errors.append(exc)
                    finally:
                        sent.set()

                threading.Thread(target=send, name="yolo-input", daemon=True).start()
                if not sent.wait(self.timeout):
                    raise TimeoutError("YOLO worker stopped accepting frames")
                if write_errors:
                    raise RuntimeError("failed to send YOLO frame") from write_errors[0]
                reply = self._receive(max(.001, deadline - time.monotonic()))
                if reply.get("type") != "detections" or reply.get("request_id") != request_id:
                    raise RuntimeError("YOLO inference failed: " + reply.get("message", "invalid response"))
                events = []
                for detection in reply["detections"]:
                    coords = detection["bbox"]
                    if len(coords) != 4 or not all(math.isfinite(v) for v in coords):
                        raise ValueError("invalid YOLO bounding box")
                    x1, y1, x2, y2 = [max(0., min(float(v), bound)) for v, bound in
                                      zip(coords, (frame.width, frame.height, frame.width, frame.height))]
                    if x2 <= x1 or y2 <= y1:
                        continue
                    if detection["class_name"] not in self.class_names:
                        raise ValueError("YOLO returned a class outside its model catalog")
                    event = DetectionEvent(uuid.uuid4().hex, frame.frame_id, frame.camera_id, frame.room,
                                           detection["class_name"], float(detection["confidence"]),
                                           [x1, y1, x2, y2], frame.captured_at, self.model_version)
                    event.validate()
                    events.append(event)
                return events
            except Exception:
                self.close()
                raise
            finally:
                self._inflight = False

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self.available = False
            process = self._process
            if process is not None:
                if process.poll() is None and self._ready and not self._inflight:
                    try:
                        write_message(process.stdin, {"type": "close"})
                        process.wait(timeout=2)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=.5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=.5)
                for pipe in (process.stdin, process.stdout):
                    if pipe:
                        try:
                            pipe.close()
                        except OSError:
                            pass


def create_yolo_detector():
    model = os.environ.get("TRACKING_MODEL_PATH", str(application_root() / "models" / "yolov8n.pt"))
    return YoloDetector(model, os.environ.get("TRACKING_YOLO_PYTHON"),
                        device=os.environ.get("TRACKING_YOLO_DEVICE", "auto"))
