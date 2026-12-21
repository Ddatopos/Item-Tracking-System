"""Offline package regression with disposable mock data, never user history."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import time
from unittest.mock import patch
from urllib.request import ProxyHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import desktop.bridge as bridge


def main():
    global bridge
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--bundled-controller", action="store_true")
    args = parser.parse_args()
    package, output = Path(args.package).resolve(), Path(args.output).resolve()
    if args.bundled_controller:
        from PyInstaller.archive.readers import CArchiveReader
        from types import ModuleType
        archive = CArchiveReader(str(package / "ItemTrackingSystem.exe"))
        code = archive.open_embedded_archive("PYZ.pyz").extract("desktop.bridge")
        bundled_bridge = ModuleType("bundled_desktop_bridge_check")
        bundled_bridge.__file__ = str(package / "desktop" / "bridge.py")
        exec(code, bundled_bridge.__dict__)
        bridge = bundled_bridge
    output.mkdir(parents=True, exist_ok=False)
    original, pending = output / "original-data", output / "next-data"
    original.mkdir()
    pending.mkdir()
    os.environ.update(TRACKING_CAMERA_KIND="mock", TRACKING_DATA_DIR=str(original),
                      LOCALAPPDATA=str(output / "appdata"))
    os.environ.pop("TRACKING_DETECTOR_FACTORY", None)
    os.environ.pop("TRACKING_CAMERA_SOURCE", None)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    bridge.APP_ROOT, bridge.BACKEND_PORT = package, port
    controller = bridge.DesktopController(
        preferences_path=output / "preferences.json", backend_url=f"http://127.0.0.1:{port}",
        backend_command=[str(package / "runtime/ItemTrackingBackend/ItemTrackingBackend.exe")],
        launch_log_path=output / "backend.log")
    controller._default_maintenance_command = lambda: [str(package / "runtime/ItemTrackingMaintenance/ItemTrackingMaintenance.exe")]
    opener = build_opener(ProxyHandler({}))

    def get(path, raw=False):
        with opener.open(controller.backend_url + path, timeout=5) as response:
            data = response.read()
        return data if raw else json.loads(data)

    result = {"passed": False, "hardware_required": False, "native_save_dialog_tested": False,
              "bundled_controller": args.bundled_controller}
    try:
        started = controller.start()
        assert started["ok"], started
        deadline = time.monotonic() + 10
        while not get("/api/events?envelope=1&limit=1")["events"]:
            if time.monotonic() > deadline:
                raise TimeoutError("mock events missing")
            time.sleep(.1)
        event_id = get("/api/events?envelope=1&limit=1")["events"][0]["event_id"]
        assert get("/api/model/classes")["simulated"]
        assert b"<html" in get("/ui/", raw=True).lower()
        csv_data = get("/api/events/export", raw=True)
        assert csv_data.startswith(b"\xef\xbb\xbf")
        (output / "events.csv").write_bytes(csv_data)
        assert controller.set_data_dir(str(pending))["ok"]
        with patch.object(bridge.os, "startfile", create=True) as opened:
            assert controller.open_data_dir()["ok"]
            opened.assert_called_once_with(str(original))
        exported = controller.export_logs(str(output / "logs.zip"))
        assert exported["ok"], exported
        assert controller._current_data_dir() == original
        assert any(row["event_id"] == event_id for row in get("/api/events?envelope=1&limit=100")["events"])
        assert not list(pending.iterdir()), "maintenance unexpectedly activated pending directory"
        assert controller.stop()["ok"]
        assert controller.start()["ok"]
        assert controller._current_data_dir() == pending
        if args.bundled_controller:
            assert controller.stop()["ok"]
            os.environ.pop("TRACKING_CAMERA_KIND", None)
            saved = controller.set_camera_source("http://camera-check.test:8080/video")
            assert saved["ok"], saved
            restored = bridge.DesktopController(preferences_path=controller.preferences_path)
            assert restored.get_camera_config()["data"]["camera_source"] == "http://camera-check.test:8080/video"
            assert not restored.set_camera_source("file:///C:/not-a-camera")["ok"]
            result["bundled_camera_preferences_persisted"] = True
        result.update(passed=True, csv_api=True, open_uses_current_directory=True,
                      logs_preserve_current_directory=True, history_preserved=True,
                      manual_restart_applies_pending_directory=True)
    except Exception as error:
        result["error"] = str(error)
    finally:
        result["shutdown"] = controller.stop()
        result["passed"] = result["passed"] and result["shutdown"]["ok"]
        (output / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
