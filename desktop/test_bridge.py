import json
from unittest.mock import Mock, MagicMock
import sys
from types import SimpleNamespace
import pytest

from desktop import app
from desktop.bridge import DesktopBridge, DesktopController


@pytest.fixture(autouse=True)
def isolated_desktop_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    for key in ("TRACKING_DATA_DIR", "TRACKING_CAMERA_KIND", "TRACKING_CAMERA_SOURCE", "TRACKING_DETECTOR_FACTORY"):
        monkeypatch.delenv(key, raising=False)


def test_connection_file_is_configurable_and_environment_can_override(tmp_path, monkeypatch):
    monkeypatch.setattr("desktop.bridge.APP_ROOT", tmp_path)
    monkeypatch.delenv("TRACKING_CAMERA_KIND", raising=False)
    monkeypatch.delenv("TRACKING_CAMERA_SOURCE", raising=False)
    (tmp_path / "connection.json").write_text(json.dumps({
        "camera_kind": "opencv", "camera_source": "http://camera.test/video",
    }), encoding="utf-8")
    assert DesktopController._camera_options() == ("opencv", "http://camera.test/video")
    monkeypatch.setenv("TRACKING_CAMERA_SOURCE", "http://other.test/video")
    assert DesktopController._camera_options()[1] == "http://other.test/video"


def test_packaged_real_camera_uses_bundled_yolo_worker(tmp_path, monkeypatch):
    monkeypatch.setattr("desktop.bridge.APP_ROOT", tmp_path)
    monkeypatch.delenv("TRACKING_CAMERA_KIND", raising=False)
    monkeypatch.delenv("TRACKING_CAMERA_SOURCE", raising=False)
    monkeypatch.delenv("TRACKING_DETECTOR_FACTORY", raising=False)
    executable = tmp_path / "backend.exe"
    executable.write_bytes(b"fixture")
    worker = tmp_path / "runtime" / "ItemTrackingYolo" / "ItemTrackingYolo.exe"
    worker.parent.mkdir(parents=True)
    worker.write_bytes(b"fixture")
    (tmp_path / "connection.json").write_text(json.dumps({
        "camera_kind": "opencv", "camera_source": "http://camera.test/video",
    }), encoding="utf-8")
    launched = []
    process = Mock(pid=1234)
    process.poll.return_value = None
    monkeypatch.setattr("desktop.bridge.subprocess.Popen", lambda command, **kwargs: launched.append(command) or process)
    controller = DesktopController(preferences_path=tmp_path / "settings.json", backend_command=[str(executable)],
                                   launch_log_path=tmp_path / "launch.log")
    monkeypatch.setattr(controller, "_saved_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(controller, "_wait_until_ready", lambda: (True, ""))
    assert controller.start()["ok"]
    assert "--demo" not in launched[0] and "--infer" in launched[0]
    assert launched[0][launched[0].index("--detector-factory") + 1] == "tracking.yolo_detector:create_yolo_detector"


def test_set_data_dir_persists_for_the_next_launcher_start(tmp_path):
    preferences = tmp_path / "settings" / "desktop.json"
    selected_directory = tmp_path / "chosen-data"
    selected_directory.mkdir()
    controller = DesktopController(preferences_path=preferences)

    response = controller.set_data_dir(str(selected_directory))

    assert response == {
        "ok": True,
        "message": "数据目录已保存，将在统一启动器下次启动后端时生效。",
        "data": {"path": str(selected_directory.resolve()), "restart_required": True},
    }
    assert json.loads(preferences.read_text(encoding="utf-8"))["data_dir"] == str(
        selected_directory.resolve()
    )
    assert controller._saved_data_dir() == selected_directory.resolve()


def test_development_mode_does_not_claim_to_manage_external_processes(tmp_path):
    controller = DesktopController(preferences_path=tmp_path / "desktop.json")

    response = controller.start()
    assert response["ok"] is False
    assert "开发模式" in response["message"]
    assert controller.stop()["ok"] is True


def test_start_tracks_the_backend_process_it_created(tmp_path, monkeypatch):
    executable = tmp_path / "ItemTrackingBackend.exe"
    executable.write_bytes(b"test")
    (tmp_path / "frontend").mkdir()
    process = Mock()
    process.poll.return_value = None
    process.pid = 1234
    launched = {}

    def fake_popen(command, **_kwargs):
        launched["command"] = command
        return process

    monkeypatch.setattr("desktop.bridge.subprocess.Popen", fake_popen)
    monkeypatch.setattr("desktop.bridge.APP_ROOT", tmp_path)
    controller = DesktopController(
        preferences_path=tmp_path / "desktop.json",
        backend_command=[str(executable)],
        launch_log_path=tmp_path / "backend-launch.log",
    )
    monkeypatch.setattr(controller, "_wait_until_ready", lambda: (True, ""))

    response = controller.start()

    assert response["ok"] is True
    assert response["data"]["pid"] == 1234
    process.poll.assert_not_called()
    frontend_index = launched["command"].index("--frontend-dir")
    assert launched["command"][frontend_index + 1] == str(tmp_path / "frontend")


def test_source_mode_desktop_uses_the_react_build_directory(tmp_path, monkeypatch):
    frontend_root = tmp_path / "frontend" / "build"
    frontend_root.mkdir(parents=True)
    (frontend_root / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(app, "APP_ROOT", tmp_path)
    monkeypatch.setattr(app.sys, "frozen", False, raising=False)

    resolved = app.frontend_directory()

    assert resolved == frontend_root
    assert (resolved / "index.html").is_file()


def test_stop_sends_shutdown_only_to_the_owned_process(tmp_path, monkeypatch):
    executable = tmp_path / "ItemTrackingBackend.exe"
    executable.write_bytes(b"test")
    process = Mock()
    process.poll.return_value = None
    process.pid = 1234
    process.wait.return_value = 0
    monkeypatch.setattr("desktop.bridge.subprocess.Popen", lambda *args, **kwargs: process)
    controller = DesktopController(
        preferences_path=tmp_path / "desktop.json",
        backend_command=[str(executable)],
    )
    monkeypatch.setattr(controller, "_wait_until_ready", lambda: (True, ""))
    controller.start()

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"ok": true}'

    request_mock = Mock(return_value=Response())
    monkeypatch.setattr("desktop.bridge.urlopen", request_mock)
    response = controller.stop()

    assert response["ok"] is True
    request_mock.assert_called_once()
    process.wait.assert_called_once_with(timeout=10)
    process.terminate.assert_not_called()


def test_export_logs_surfaces_data_lock_failure(tmp_path, monkeypatch):
    data_directory = tmp_path / "data"
    data_directory.mkdir()
    preferences = tmp_path / "desktop.json"
    preferences.write_text(json.dumps({"data_dir": str(data_directory)}), encoding="utf-8")
    destination = tmp_path / "logs.zip"
    completed = Mock(returncode=1, stderr="data directory is locked", stdout="")
    monkeypatch.setattr("desktop.bridge.subprocess.run", lambda *args, **kwargs: completed)

    response = DesktopController(preferences_path=preferences).export_logs(str(destination))

    assert response["ok"] is False
    assert "data directory is locked" in response["message"]


def test_bridge_forwards_the_six_controller_methods_and_shutdown_is_idempotent():
    controller = Mock()
    controller.start.return_value = {"ok": True, "message": "started", "data": None}
    controller.stop.return_value = {"ok": True, "message": "stopped", "data": None}
    controller.open_data_dir.return_value = {"ok": True, "message": "opened", "data": None}
    controller.export_logs.return_value = {"ok": True, "message": "exported", "data": None}
    controller.set_data_dir.return_value = {"ok": True, "message": "saved", "data": None}
    controller.shutdown.return_value = {"ok": True, "message": "closed", "data": None}
    bridge = DesktopBridge(controller)

    assert bridge.start()["ok"]
    assert bridge.stop()["ok"]
    assert bridge.open_data_dir()["ok"]
    assert bridge.export_logs("logs.zip")["ok"]
    assert bridge.set_data_dir("data")["ok"]
    assert bridge.shutdown()["ok"]
    assert bridge.shutdown()["ok"]

    controller.start.assert_called_once_with()
    controller.stop.assert_called_once_with()
    controller.open_data_dir.assert_called_once_with()
    controller.export_logs.assert_called_once_with("logs.zip")
    controller.set_data_dir.assert_called_once_with("data")
    controller.shutdown.assert_called_once_with()


def test_running_directory_stays_active_during_open_export_and_maintenance_restart(tmp_path, monkeypatch):
    old_directory, new_directory = tmp_path / "old", tmp_path / "new"
    old_directory.mkdir()
    new_directory.mkdir()
    preferences = tmp_path / "desktop.json"
    preferences.write_text(json.dumps({"data_dir": str(old_directory)}), encoding="utf-8")
    executable = tmp_path / "backend.exe"
    executable.write_bytes(b"fixture")
    monkeypatch.setattr("desktop.bridge.APP_ROOT", tmp_path)
    (tmp_path / "connection.json").write_text(json.dumps({
        "camera_kind": "opencv", "camera_source": "http://old-camera.test/video",
    }), encoding="utf-8")
    commands = []
    def launch(command, **kwargs):
        commands.append(command)
        process = Mock(pid=4321)
        process.poll.return_value = None
        return process
    monkeypatch.setattr("desktop.bridge.subprocess.Popen", launch)
    controller = DesktopController(preferences_path=preferences, backend_command=[str(executable)],
                                   launch_log_path=tmp_path / "launch.log")
    monkeypatch.setattr(controller, "_wait_until_ready", lambda: (True, ""))
    response = MagicMock()
    monkeypatch.setattr("desktop.bridge.urlopen", Mock(return_value=response))
    opened = Mock()
    monkeypatch.setattr("desktop.bridge.os.startfile", opened, raising=False)
    maintenance = Mock(return_value=Mock(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr("desktop.bridge.subprocess.run", maintenance)
    assert controller.start()["ok"]
    assert controller.set_data_dir(str(new_directory))["ok"]
    assert controller.set_camera_source("http://next-camera.test:8080/video")["ok"]
    config = controller.get_camera_config()["data"]
    assert config["active_source"] == "http://old-camera.test/video"
    assert config["camera_source"] == "http://next-camera.test:8080/video"
    assert config["restart_required"] is True
    assert controller._saved_data_dir() == new_directory.resolve()
    assert controller.open_data_dir()["ok"]
    opened.assert_called_once_with(str(old_directory))
    assert controller.export_logs(str(tmp_path / "logs.zip"))["ok"]
    exported_command = maintenance.call_args.args[0]
    assert exported_command[exported_command.index("--data-dir") + 1] == str(old_directory)
    assert len(commands) == 2
    assert commands[-1][commands[-1].index("--data-dir") + 1] == str(old_directory)
    assert commands[-1][commands[-1].index("--source") + 1] == "http://old-camera.test/video"
    assert controller._current_data_dir() == old_directory
    assert controller.stop()["ok"]
    assert controller.start()["ok"]
    assert commands[-1][commands[-1].index("--data-dir") + 1] == str(new_directory.resolve())
    assert commands[-1][commands[-1].index("--source") + 1] == "http://next-camera.test:8080/video"
    assert controller.get_camera_config()["data"]["restart_required"] is False


def test_desktop_enables_csv_download_before_starting_webview(tmp_path, monkeypatch):
    root = tmp_path / "frontend" / "build"
    root.mkdir(parents=True)
    (root / "index.html").write_text("<html></html>", encoding="utf-8")
    window = MagicMock()
    webview = SimpleNamespace(settings={"ALLOW_DOWNLOADS": False},
                              create_window=Mock(return_value=window), start=Mock())
    controller = Mock()
    monkeypatch.setitem(sys.modules, "webview", webview)
    monkeypatch.setattr(app, "APP_ROOT", tmp_path)
    monkeypatch.setattr(app.sys, "frozen", False, raising=False)
    monkeypatch.setattr(app, "wait_for_backend", lambda: None)
    monkeypatch.setattr(app, "DesktopBridge", lambda: controller)
    webview.start.side_effect = lambda **kwargs: webview.settings["ALLOW_DOWNLOADS"] or (_ for _ in ()).throw(AssertionError())
    app.main()
    assert webview.settings["ALLOW_DOWNLOADS"] is True
    webview.start.assert_called_once_with(debug=False)
    controller.shutdown.assert_called_once()


@pytest.mark.parametrize("address", ["http://camera.example.test:8080/video", "https://camera.test/live", "rtsp://camera.test:554/live"])
def test_camera_source_is_saved_separately_without_touching_data_or_package(tmp_path, monkeypatch, address):
    monkeypatch.setattr("desktop.bridge.APP_ROOT", tmp_path)
    bundled = tmp_path / "connection.json"
    bundled.write_text(json.dumps({"camera_kind": "opencv", "camera_source": "http://old.test/video"}), encoding="utf-8")
    preferences = tmp_path / "preferences" / "desktop.json"
    preferences.parent.mkdir()
    preferences.write_text(json.dumps({"data_dir": str(tmp_path / "data")}), encoding="utf-8")
    old_bundle, old_preferences = bundled.read_bytes(), preferences.read_bytes()
    controller = DesktopController(preferences_path=preferences)
    assert controller.set_camera_source("  " + address + "  ")["ok"]
    assert bundled.read_bytes() == old_bundle
    assert preferences.read_bytes() == old_preferences
    restarted = DesktopController(preferences_path=preferences)
    assert restarted.get_camera_config()["data"]["camera_source"] == address
    assert restarted.get_camera_config()["data"]["camera_kind"] == "opencv"
    assert controller._process is None


@pytest.mark.parametrize("address", ["", "ftp://camera.test/video", "file:///C:/test.mp4", "http:///video", "http://x:70000/video", "http://x:0/video", "http://x:bad/video", "http://x/a b", "http://x/\nvideo", "http://user:secret@camera.test/video", 1, "http://x/" + "a" * 2048])
def test_invalid_camera_source_does_not_replace_a_valid_configuration(tmp_path, monkeypatch, address):
    monkeypatch.setattr("desktop.bridge.APP_ROOT", tmp_path)
    controller = DesktopController(preferences_path=tmp_path / "desktop.json")
    assert controller.set_camera_source("http://camera.test/video")["ok"]
    before = controller._camera_preferences_path().read_bytes()
    assert not controller.set_camera_source(address)["ok"]
    assert controller._camera_preferences_path().read_bytes() == before


def test_camera_source_respects_explicit_environment_override(tmp_path, monkeypatch):
    controller = DesktopController(preferences_path=tmp_path / "desktop.json")
    monkeypatch.setenv("TRACKING_CAMERA_SOURCE", "http://env.test/video")
    assert controller.get_camera_config()["data"]["environment_override"] is True
    assert not controller.set_camera_source("http://new.test/video")["ok"]
    assert not controller._camera_preferences_path().exists()


def test_bridge_exposes_camera_configuration_methods():
    controller = Mock()
    bridge = DesktopBridge(controller)
    assert bridge.get_camera_config() is controller.get_camera_config.return_value
    assert bridge.set_camera_source("http://camera.test/video") is controller.set_camera_source.return_value
    controller.set_camera_source.assert_called_once_with("http://camera.test/video")
