"""Smoke-test bundled backend/YOLO/maintenance, independently of Python ML envs."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import time
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import desktop.bridge as bridge


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    package, report = Path(args.package).resolve(), Path(args.report).resolve()
    if report.exists():
        raise ValueError("choose a new report filename")
    report.parent.mkdir(parents=True, exist_ok=True)
    for key in ("TRACKING_YOLO_PYTHON", "TRACKING_MODEL_PATH", "TRACKING_DETECTOR_FACTORY",
                "TRACKING_CAMERA_KIND", "TRACKING_CAMERA_SOURCE"):
        os.environ.pop(key, None)
    os.environ["TRACKING_DATA_DIR"] = str(report.parent / (report.stem + "-data"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = "http://127.0.0.1:" + str(port)
    bridge.APP_ROOT, bridge.BACKEND_PORT = package, port
    controller = bridge.DesktopController(
        preferences_path=report.parent / (report.stem + "-preferences.json"), backend_url=base,
        backend_command=[str(package / "runtime" / "ItemTrackingBackend" / "ItemTrackingBackend.exe")],
        launch_log_path=report.with_suffix(".launch.log"))
    controller._default_maintenance_command = lambda: [str(package / "runtime" / "ItemTrackingMaintenance" / "ItemTrackingMaintenance.exe")]
    opener = build_opener(ProxyHandler({}))

    def call(path, method="GET", body=None, raw=False):
        request = Request(base + path, method=method,
                          data=json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None),
                          headers={"Content-Type": "application/json"} if body is not None else {})
        with opener.open(request, timeout=5) as reply:
            data = reply.read()
        return data if raw else json.loads(data)

    result = {"scenario": "bundled real camera, bundled YOLO and maintenance; GUI not tested", "passed": False}
    try:
        started = controller.start()
        if not started["ok"]:
            raise RuntimeError(started["message"])
        model = call("/api/model/classes")
        assert model["available"] and not model["simulated"] and len(model["classes"]) == 80
        assert b"<html" in call("/ui/", raw=True).lower()
        deadline = time.monotonic() + 15
        while True:
            status = call("/api/status")
            events = call("/api/events?envelope=1&limit=5")["events"]
            if events and status["camera_state"] == "online" and status["inference_calls"] >= 3:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError("no real detection event was produced")
            time.sleep(.5)
        event = events[0]
        assert call(event["annotated_image_url"], raw=True).startswith(b"\xff\xd8")
        assert call("/api/events/export", raw=True).startswith(b"\xef\xbb\xbf")
        call("/api/inference/stop", "POST")
        before = call("/api/status")
        time.sleep(2)
        stopped = call("/api/status")
        assert stopped["captured_frames"] > before["captured_frames"]
        assert stopped["inference_calls"] == before["inference_calls"]
        call("/api/inference/start", "POST")
        assert not call("/api/inference/start", "POST")["changed"]
        final = call("/api/status")
        logs = controller.export_logs(str(report.with_suffix(".logs.zip")))
        assert logs["ok"], logs["message"]
        assert call("/api/model/classes")["model_version"] == model["model_version"]
        assert call("/api/events?envelope=1&limit=1")["total"] > 0
        result.update(passed=True, model_version=model["model_version"], class_count=len(model["classes"]),
                      real_camera=not status["camera_simulated"], real_detector=not status["detector_simulated"],
                      detected_classes=sorted({e["class_name"] for e in events}), capture_fps=final["capture_fps"],
                      inference_errors=final["inference_errors"], log_export=True, data_persisted_after_restart=True)
    except Exception as exc:
        result["error"] = str(exc)
    finally:
        result["shutdown"] = controller.stop()
        result["passed"] = result["passed"] and result["shutdown"]["ok"]
        report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
