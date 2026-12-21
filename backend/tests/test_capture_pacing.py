"""Live streams must be drained at their own rate to avoid queued old frames."""
from tracking.adapters import MockCamera, OpenCVCamera
from tracking.app_factory import create_app
from conftest import wait_for


def test_only_network_video_sources_supply_their_own_pacing():
    for source in ("http://camera/video", "https://camera/video", "rtsp://camera/live"):
        assert OpenCVCamera(source).paces_reads
    for source in (0, "0", "recording.mp4"):
        assert not OpenCVCamera(source).paces_reads


def test_live_source_is_not_limited_by_mock_capture_rate(tmp_path):
    import time

    class LiveCamera(MockCamera):
        paces_reads = True

        def read(self):
            time.sleep(.01)
            return super().read()

    app = create_app({"DATA_DIR": tmp_path, "TESTING": True, "CAPTURE_FPS": 1}, camera=LiveCamera())
    runtime = app.extensions["runtime"]
    try:
        runtime.start()
        wait_for(lambda: runtime.status()["captured_frames"] >= 5, timeout=1)
    finally:
        runtime.shutdown()
