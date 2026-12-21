"""Exercise the process boundary without downloading a model or requiring CUDA."""
import io
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

from tracking.contracts import CameraFrame, timestamp
from tracking.yolo_detector import YoloDetector, application_root
from tracking.yolo_protocol import read_message, write_message
from tracking.yolo_worker import predict_objects


FAKE_WORKER = r'''
import os, sys, time
from tracking.yolo_protocol import read_message, write_message
mode = os.environ.get("TEST_YOLO_MODE", "normal")
if mode == "startup_error":
    write_message(sys.stdout.buffer, {"type":"error", "message":"model unavailable"})
    raise SystemExit(1)
write_message(sys.stdout.buffer, {"type":"ready", "classes":["cup"], "device":"test"})
if mode == "not_reading":
    time.sleep(30)
while True:
    try:
        header, payload = read_message(sys.stdin.buffer)
    except EOFError:
        break
    if header.get("type") == "close":
        break
    if mode == "slow":
        time.sleep(30)
    write_message(sys.stdout.buffer, {"type":"detections", "request_id":header["request_id"],
                  "detections":[{"class_name":"cup", "confidence":.9, "bbox":[-2,3,9999,9999]}]})
'''


def worker(tmp_path, monkeypatch, mode="normal", timeout=1):
    monkeypatch.setenv("TEST_YOLO_MODE", mode)
    model = tmp_path / "model.pt"
    model.write_bytes(b"local fixture, not a torch checkpoint")
    backend = str(Path(__file__).resolve().parents[1])
    command = [sys.executable, "-u", "-c", "import sys;sys.path.insert(0," + repr(backend) + ");" + FAKE_WORKER]
    return YoloDetector(model, command=command, timeout=timeout)


def frame():
    return CameraFrame("frame-1", "camera-1", "test-room", timestamp(), 640, 360,
                       "test", np.zeros((360, 640, 3), dtype=np.uint8))


def test_yolo_process_preserves_frame_contract_and_clips_boxes(tmp_path, monkeypatch):
    detector = worker(tmp_path, monkeypatch)
    process = detector._process
    try:
        assert detector.available and not detector.simulated and detector.class_names == ("cup",)
        f = frame()
        event = detector.detect(f, {"confidence_threshold": .25})[0]
        assert (event.frame_id, event.camera_id, event.room, event.captured_at) == (
            f.frame_id, f.camera_id, f.room, f.captured_at)
        assert event.bbox == [0., 3., 640., 360.]
        assert event.raw_image_path == "" and event.annotated_image_path == ""
        assert event.model_version == detector.model_version
        assert detector._process is process  # Repeated calls reuse the loaded process.
        detector.detect(f, {})
    finally:
        detector.close()
    assert process.poll() == 0 and not detector.available
    detector.close()


@pytest.mark.parametrize("mode", ["slow", "not_reading"])
def test_yolo_timeout_also_covers_blocked_pipe_writes(tmp_path, monkeypatch, mode):
    detector = worker(tmp_path, monkeypatch, mode, timeout=.2)
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        detector.detect(frame(), {})
    assert time.monotonic() - start < 3
    assert detector._process.poll() is not None and not detector.available


def test_yolo_startup_failure_is_explicit(tmp_path, monkeypatch):
    with pytest.raises(RuntimeError, match="model unavailable"):
        worker(tmp_path, monkeypatch, "startup_error")


def test_model_prediction_receives_settings_and_returns_original_pixel_boxes():
    calls = []
    box = SimpleNamespace(cls=[0], conf=[.8], xyxy=np.array([[1, 2, 10, 20]]))
    model = SimpleNamespace(names={0: "cup", 1: "book"})
    def predict(**kwargs):
        calls.append(kwargs)
        return [SimpleNamespace(boxes=[box])]
    model.predict = predict
    settings = {"selected_classes": ["cup"], "confidence_threshold": .4, "input_size": 320}
    image = frame().image
    detections = predict_objects(model, image, settings, "cpu")
    assert calls[0]["source"] is image and calls[0]["classes"] == [0]
    assert calls[0]["conf"] == .4 and calls[0]["imgsz"] == 320 and not calls[0]["save"]
    assert detections[0]["bbox"] == [1., 2., 10., 20.]
    assert predict_objects(model, image, {**settings, "selected_classes": ["unknown"]}, "cpu") == []
    assert len(calls) == 1


def test_binary_protocol_round_trip_and_truncation():
    stream = io.BytesIO()
    write_message(stream, {"type": "frame"}, b"\0\xff\n")
    stream.seek(0)
    header, payload = read_message(stream)
    assert header["type"] == "frame" and payload == b"\0\xff\n"
    with pytest.raises(EOFError):
        read_message(io.BytesIO(b"\0\0"))


def test_packaged_backend_resolves_model_and_worker_from_desktop_root(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "runtime" / "ItemTrackingBackend" / "ItemTrackingBackend.exe"))
    assert application_root() == tmp_path
