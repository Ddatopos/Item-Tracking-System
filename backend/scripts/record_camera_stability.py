"""Measure the running real camera backend without restarting it or inferring."""
import argparse
import json
from pathlib import Path
import statistics
import time
from urllib.request import ProxyHandler, build_opener


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seconds", type=float, default=1800)
    args = parser.parse_args()
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    opener = build_opener(ProxyHandler({}))
    errors, rates, latencies = [], [], []
    first = last = None
    start = time.monotonic()
    snapshot_count = 0
    with path.open("x", encoding="utf-8") as log:
        while True:
            elapsed = time.monotonic() - start
            tick = time.monotonic()
            try:
                with opener.open(args.base.rstrip("/") + "/api/status", timeout=4) as reply:
                    status = json.load(reply)
                latencies.append((time.monotonic() - tick) * 1000)
                if first is None:
                    first = status
                last = status
                rates.append(status["capture_fps"])
                if status["camera_state"] != "online" or status.get("frame_id") is None:
                    errors.append({"elapsed_seconds": round(elapsed, 3), "error": "camera not fresh/online"})
                if status["camera_simulated"]:
                    errors.append({"elapsed_seconds": round(elapsed, 3), "error": "camera is simulated"})
                if len(rates) % 12 == 1:
                    with opener.open(args.base.rstrip("/") + "/api/snapshot", timeout=4) as reply:
                        image = reply.read()
                    if not image.startswith(b"\xff\xd8"):
                        raise ValueError("invalid JPEG snapshot")
                    snapshot_count += 1
                row = {"elapsed_seconds": round(elapsed, 3), "status": status}
            except Exception as exc:
                row = {"elapsed_seconds": round(elapsed, 3), "error": str(exc)}
                errors.append(row)
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            if len(rates) % 12 == 1:
                print(json.dumps({"elapsed_seconds": round(elapsed), "samples": len(rates), "errors": len(errors)}), flush=True)
            if elapsed >= args.seconds:
                break
            time.sleep(min(5, max(0, args.seconds - (time.monotonic() - start))))
    new_errors = None if first is None or last is None else last["camera_errors"] - first["camera_errors"]
    if new_errors:
        errors.append({"error": "camera errors increased", "count": new_errors})
    summary = {"scenario": "real Raspberry Pi video to PC, no detector",
               "requested_seconds": args.seconds, "elapsed_seconds": round(time.monotonic() - start, 3),
               "samples": len(rates), "snapshots_checked": snapshot_count,
               "capture_fps_min": min(rates) if rates else None,
               "capture_fps_median": statistics.median(rates) if rates else None,
               "status_latency_ms_median": round(statistics.median(latencies), 3) if latencies else None,
               "new_camera_errors": new_errors, "errors": errors,
               "passed": bool(first and last and not errors and last["captured_frames"] > first["captured_frames"])}
    with path.with_suffix(".summary.json").open("x", encoding="utf-8") as report:
        json.dump(summary, report, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
