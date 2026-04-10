import time
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings

from legacy_data.services.live_face_recognition import encode_status_frame


def _preview_dir() -> Path:
    directory = Path(getattr(settings, "BASE_DIR", ".")) / ".runtime_worker_previews"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _preview_path(camera_id: int) -> Path:
    return _preview_dir() / f"camera_{int(camera_id)}.jpg"


def save_worker_preview(camera_id: int | None, frame: np.ndarray | None) -> None:
    if not camera_id or frame is None:
        return

    ok, buffer = cv2.imencode(
        ".jpg",
        frame,
        [cv2.IMWRITE_JPEG_QUALITY, 80],
    )
    if not ok:
        return

    target_path = _preview_path(int(camera_id))
    temp_path = target_path.with_suffix(".tmp")
    temp_path.write_bytes(buffer.tobytes())
    temp_path.replace(target_path)


def mjpeg_worker_preview_frames(camera_id: int | None):
    if camera_id is None:
        while True:
            yield encode_status_frame(
                "AI worker topilmadi",
                "camera_id yuborilmadi.",
            )
            time.sleep(0.7)

    while True:
        preview_path = _preview_path(int(camera_id))
        if not preview_path.exists():
            yield encode_status_frame(
                "AI preview kutilmoqda",
                f"camera_id={camera_id} worker hali frame yubormadi.",
            )
            time.sleep(0.35)
            continue

        try:
            frame_bytes = preview_path.read_bytes()
        except OSError as exc:
            yield encode_status_frame(
                "AI preview o'qilmadi",
                str(exc),
            )
            time.sleep(0.35)
            continue

        if not frame_bytes:
            yield encode_status_frame(
                "AI preview bo'sh",
                f"camera_id={camera_id}",
            )
            time.sleep(0.35)
            continue

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
        )
        time.sleep(0.18)
