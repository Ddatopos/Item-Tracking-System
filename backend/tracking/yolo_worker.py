"""Run the existing Ultralytics environment without camera or storage ownership."""
import contextlib
import os
from pathlib import Path
import sys

# Also supports direct script execution by an older Python environment.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracking.yolo_protocol import read_message, write_message


def predict_objects(model, image, settings, device):
    names = {int(key): value for key, value in model.names.items()}
    selected = settings.get("selected_classes", [])
    class_ids = [key for key, name in names.items() if name in selected] if selected else None
    if selected and not class_ids:
        return []
    results = model.predict(source=image, conf=settings["confidence_threshold"],
                            imgsz=settings["input_size"], classes=class_ids, device=device,
                            save=False, verbose=False)
    detections = []
    for result in results:
        if result.boxes is None:
            continue
        for box in result.boxes:
            detections.append({"class_name": names[int(box.cls[0])],
                               "confidence": float(box.conf[0]),
                               "bbox": [float(v) for v in box.xyxy[0].tolist()]})
    return detections


def main():
    input_stream, output_stream = sys.stdin.buffer, sys.stdout.buffer
    # Keep all dependency progress/log output away from the binary protocol.
    with contextlib.redirect_stdout(sys.stderr):
        try:
            import numpy as np
            import torch
            from ultralytics import YOLO
            model_path = Path(os.environ["TRACKING_MODEL_PATH"]).resolve()
            if not model_path.is_file():
                raise FileNotFoundError("configured model does not exist")
            device = os.environ.get("TRACKING_YOLO_DEVICE", "auto")
            if device == "auto":
                device = "0" if torch.cuda.is_available() else "cpu"
            model = YOLO(str(model_path))
            if model.task != "detect":
                raise ValueError("this adapter requires an object detection model")
            # Load kernels and initialize the predictor before the HTTP server starts.
            model.predict(source=np.zeros((640, 640, 3), dtype=np.uint8),
                          imgsz=640, device=device, save=False, verbose=False)
            write_message(output_stream, {"type": "ready", "device": device,
                          "classes": [model.names[key] for key in sorted(model.names)],
                          "ultralytics_version": __import__("ultralytics").__version__,
                          "torch_version": torch.__version__})
        except Exception as exc:
            write_message(output_stream, {"type": "error", "message": str(exc)})
            return 1
        while True:
            try:
                header, payload = read_message(input_stream)
            except EOFError:
                return 0
            if header.get("type") == "close":
                return 0
            try:
                shape = header["shape"]
                if (len(shape) != 3 or shape[2] != 3 or
                        any(type(v) is not int or v <= 0 for v in shape) or
                        shape[0] * shape[1] * shape[2] != len(payload)):
                    raise ValueError("invalid BGR frame")
                image = np.frombuffer(payload, dtype=np.uint8).reshape(shape)
                detections = predict_objects(model, image, header["settings"], device)
                write_message(output_stream, {"type": "detections", "request_id": header["request_id"],
                                              "detections": detections})
            except Exception as exc:
                write_message(output_stream, {"type": "error", "message": str(exc)})


if __name__ == "__main__":
    raise SystemExit(main())
