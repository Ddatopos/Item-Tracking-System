"""Record one physical network disconnect/recovery without controlling hardware."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import ProxyHandler, build_opener


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seconds", type=float, default=300)
    parser.add_argument("--scenario", choices=("network_disconnect", "service_restart"), default="network_disconnect")
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    opener = build_opener(ProxyHandler({}))
    start = time.monotonic()
    offline_at = recovered_at = None
    had_online = False
    recovered_frames = None
    recovered_start = None
    with output.open("x", encoding="utf-8") as log:
        while time.monotonic() - start < args.seconds:
            elapsed = round(time.monotonic() - start, 3)
            try:
                with opener.open(args.base.rstrip("/") + "/api/status", timeout=3) as reply:
                    status = json.load(reply)
                row = {"elapsed_seconds": elapsed, "status": status}
                online = status["camera_state"] == "online" and status.get("frame_id") is not None
                if online:
                    had_online = True
                if had_online and not online and offline_at is None:
                    offline_at = elapsed
                    print("Camera offline observed", flush=True)
                if offline_at is not None and online and recovered_start is None:
                    recovered_start = elapsed
                    recovered_frames = status["captured_frames"]
                if recovered_start is not None:
                    if not online:
                        recovered_start = recovered_frames = None
                    elif elapsed - recovered_start >= 5 and status["captured_frames"] > recovered_frames:
                        recovered_at = recovered_start
            except Exception as exc:
                row = {"elapsed_seconds": elapsed, "request_error": str(exc)}
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            if recovered_at is not None:
                break
            time.sleep(1)
    summary = {"scenario": args.scenario + ", real Raspberry Pi video, no detector",
               "passed": recovered_at is not None, "offline_observed_at_seconds": offline_at,
               "online_again_at_seconds": recovered_at,
               "observed_outage_seconds": None if recovered_at is None else round(recovered_at - offline_at, 3),
               "elapsed_seconds": round(time.monotonic() - start, 3),
               "note": "Timing is based on polling observations; physical disconnection includes the user's cable handling time."}
    with output.with_suffix(".summary.json").open("x", encoding="utf-8") as report:
        json.dump(summary, report, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
