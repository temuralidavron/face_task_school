import threading
import time
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from django.conf import settings

from legacy_data.models import CameraRoi, FaceData
from legacy_data.services.arcface_face_embeddings import ArcFaceEmbeddingExtractor
from legacy_data.services.face_tracking import (
    FaceTrackManager,
    RecognitionVote,
)
from legacy_data.services.live_attendance_writer import LiveAttendanceWriter
from legacy_data.services.opencv_face_embeddings import OpenCvFaceEmbeddingExtractor
from legacy_data.services.student_photo_matcher import CYRILLIC_TO_LATIN


EXTRACTOR_BY_BACKEND = {
    "arcface": ArcFaceEmbeddingExtractor,
    "sface": OpenCvFaceEmbeddingExtractor,
}


@dataclass(frozen=True)
class RecognitionBackendInfo:
    backend: str
    model_name: str
    threshold: float
    embedding_field: str


@dataclass(frozen=True)
class GalleryEntry:
    student_id: int
    pinfl: str
    full_name: str
    embedding: np.ndarray


@dataclass(frozen=True)
class DetectionRegion:
    x: int
    y: int
    width: int
    height: int
    frame_width: int | None = None
    frame_height: int | None = None


@dataclass
class CachedBrowserPipeline:
    pipeline: "LiveFaceRecognitionPipeline"
    backend: str
    last_used_monotonic: float


_BROWSER_PIPELINE_LOCK = threading.Lock()
_BROWSER_PIPELINE_TTL_SECONDS = 90.0
_BROWSER_PIPELINES: dict[str, CachedBrowserPipeline] = {}


class StudentEmbeddingGallery:
    def __init__(self, extractor: Any) -> None:
        self.embedding_field = extractor.embedding_field
        self.embedding_size = extractor.embedding_size
        self.entries: list[GalleryEntry] = []
        self.matrix = np.empty((0, self.embedding_size), dtype=np.float32)
        self.last_loaded_monotonic = 0.0
        self.reload()

    def reload(self) -> None:
        self.entries = self._load_entries()
        self.matrix = (
            np.stack([entry.embedding for entry in self.entries]).astype(np.float32)
            if self.entries
            else np.empty((0, self.embedding_size), dtype=np.float32)
        )
        self.last_loaded_monotonic = time.monotonic()

    def search(self, embedding: np.ndarray) -> tuple[GalleryEntry | None, float]:
        if self.matrix.size == 0:
            return None, 0.0

        embedding_vector = np.asarray(embedding, dtype=np.float32)
        similarities = self.matrix @ embedding_vector
        best_index = int(np.argmax(similarities))
        return self.entries[best_index], float(similarities[best_index])

    def _load_entries(self) -> list[GalleryEntry]:
        grouped_embeddings: dict[int, list[np.ndarray]] = {}
        student_payload: dict[int, tuple[str, str]] = {}

        queryset = (
            FaceData.objects.filter(student__isnull=False)
            .exclude(**{f"{self.embedding_field}__isnull": True})
            .select_related("student")
            .order_by("student_id", "id")
        )
        for face_data in queryset:
            raw_embedding = getattr(face_data, self.embedding_field)
            if not raw_embedding:
                continue

            embedding = np.array(raw_embedding, dtype=np.float32)
            if embedding.size != self.embedding_size:
                continue

            norm = np.linalg.norm(embedding)
            if norm == 0:
                continue

            student_id = int(face_data.student_id)
            grouped_embeddings.setdefault(student_id, []).append(embedding / norm)
            student_payload[student_id] = (
                face_data.student.student_id_number or "",
                face_data.student.full_name or "",
            )

        entries: list[GalleryEntry] = []
        for student_id, embeddings in grouped_embeddings.items():
            mean_embedding = np.mean(np.stack(embeddings), axis=0)
            mean_norm = np.linalg.norm(mean_embedding)
            if mean_norm == 0:
                continue

            pinfl, full_name = student_payload[student_id]
            entries.append(
                GalleryEntry(
                    student_id=student_id,
                    pinfl=pinfl,
                    full_name=full_name,
                    embedding=(mean_embedding / mean_norm).astype(np.float32),
                )
            )

        return entries


class LiveFaceRecognitionPipeline:
    def __init__(
        self,
        backend: str | None = None,
        source: str | int = "",
        camera_id: int | None = None,
        attendance_enabled: bool = True,
    ) -> None:
        self.backend_info = resolve_backend_info(backend)
        extractor_class = EXTRACTOR_BY_BACKEND[self.backend_info.backend]
        self.extractor = extractor_class()
        self.gallery = StudentEmbeddingGallery(self.extractor)
        self.similarity_threshold = self.backend_info.threshold
        self.gallery_refresh_seconds = float(
            getattr(settings, "FACE_RECOGNITION_GALLERY_REFRESH_SECONDS", 120)
        )
        self.draw_camera_roi = bool(
            getattr(settings, "FACE_RECOGNITION_DRAW_CAMERA_ROI", True)
        )
        self.attendance_enabled = attendance_enabled
        self.camera_roi = self._load_camera_roi(camera_id)
        self.frame_index = 0
        self.attendance_writer = LiveAttendanceWriter(
            backend=self.backend_info.backend,
            source=source,
            camera_id=camera_id,
        )
        self.tracker = FaceTrackManager(
            max_missed_frames=int(
                getattr(settings, "FACE_TRACKING_MAX_MISSED_FRAMES", 12)
            ),
            iou_threshold=float(getattr(settings, "FACE_TRACKING_IOU_THRESHOLD", 0.25)),
            vote_window=int(getattr(settings, "FACE_TRACKING_VOTE_WINDOW", 12)),
            min_votes=int(getattr(settings, "FACE_TRACKING_MIN_VOTES", 3)),
            recognition_interval=int(
                getattr(settings, "FACE_TRACKING_RECOGNITION_INTERVAL", 3)
            ),
        )

    def annotate_frame(self, frame: np.ndarray) -> np.ndarray:
        self.frame_index += 1
        self._maybe_refresh_gallery()
        display_frame = self.extractor.prepare_frame(frame)
        detection_frame, roi_offset = self._crop_for_detection(display_frame)
        faces = self.extractor.detect_faces(detection_frame)
        if roi_offset != (0, 0):
            faces = self._offset_faces(faces, roi_offset)
        tracked_faces = self.tracker.update(faces)

        for tracked_face in tracked_faces:
            track = tracked_face.track
            face = tracked_face.face

            if self.tracker.should_refresh_identity(track, self.frame_index):
                vote = RecognitionVote(
                    student_id=None,
                    pinfl="",
                    full_name="",
                    similarity=0.0,
                )
                embedding = self.extractor.extract_face_embedding(display_frame, face)
                if embedding is not None:
                    entry, similarity = self.gallery.search(embedding)
                    if entry is not None and similarity >= self.similarity_threshold:
                        vote = RecognitionVote(
                            student_id=entry.student_id,
                            pinfl=entry.pinfl,
                            full_name=entry.full_name,
                            similarity=similarity,
                        )

                self.tracker.push_vote(
                    track=track,
                    vote=vote,
                    threshold=self.similarity_threshold,
                    frame_index=self.frame_index,
                )

            if self.attendance_enabled:
                self.attendance_writer.record_vote(
                    track.stable_vote,
                    frame=display_frame,
                    bbox=track.bbox,
                )
            self._draw_track(display_frame, track.bbox, track.stable_vote, track.track_id)

        if self.camera_roi is not None and self.draw_camera_roi:
            self._draw_roi(display_frame, self.camera_roi)

        return display_frame

    def _maybe_refresh_gallery(self) -> None:
        if self.gallery_refresh_seconds <= 0:
            return
        if (
            time.monotonic() - self.gallery.last_loaded_monotonic
        ) < self.gallery_refresh_seconds:
            return
        self.gallery.reload()

    def _load_camera_roi(self, camera_id: int | None) -> DetectionRegion | None:
        if not camera_id or not getattr(settings, "FACE_RECOGNITION_USE_CAMERA_ROI", True):
            return None

        roi = CameraRoi.objects.filter(camera_id=camera_id).first()
        if roi is None:
            return None
        if roi.roi_width <= 0 or roi.roi_height <= 0:
            return None
        return DetectionRegion(
            x=max(0, int(roi.roi_x)),
            y=max(0, int(roi.roi_y)),
            width=max(1, int(roi.roi_width)),
            height=max(1, int(roi.roi_height)),
            frame_width=int(roi.frame_width) if roi.frame_width else None,
            frame_height=int(roi.frame_height) if roi.frame_height else None,
        )

    def _crop_for_detection(
        self,
        frame: np.ndarray,
    ) -> tuple[np.ndarray, tuple[int, int]]:
        if self.camera_roi is None:
            return frame, (0, 0)

        frame_height, frame_width = frame.shape[:2]
        scale_x = (
            frame_width / self.camera_roi.frame_width
            if self.camera_roi.frame_width
            else 1.0
        )
        scale_y = (
            frame_height / self.camera_roi.frame_height
            if self.camera_roi.frame_height
            else 1.0
        )
        x1 = min(frame_width, max(0, int(round(self.camera_roi.x * scale_x))))
        y1 = min(frame_height, max(0, int(round(self.camera_roi.y * scale_y))))
        roi_width = max(1, int(round(self.camera_roi.width * scale_x)))
        roi_height = max(1, int(round(self.camera_roi.height * scale_y)))
        x2 = min(frame_width, x1 + roi_width)
        y2 = min(frame_height, y1 + roi_height)
        if x2 <= x1 or y2 <= y1:
            return frame, (0, 0)

        cropped = frame[y1:y2, x1:x2]
        if cropped.size == 0:
            return frame, (0, 0)
        return cropped, (x1, y1)

    @staticmethod
    def _offset_faces(
        faces: np.ndarray,
        offset: tuple[int, int],
    ) -> np.ndarray:
        if faces.size == 0:
            return faces

        offset_x, offset_y = offset
        translated = faces.copy()
        for index in (0, 4, 6, 8, 10, 12):
            translated[:, index] += offset_x
        for index in (1, 5, 7, 9, 11, 13):
            translated[:, index] += offset_y
        return translated

    @staticmethod
    def _draw_roi(frame: np.ndarray, roi: DetectionRegion) -> None:
        frame_height, frame_width = frame.shape[:2]
        scale_x = frame_width / roi.frame_width if roi.frame_width else 1.0
        scale_y = frame_height / roi.frame_height if roi.frame_height else 1.0
        x1 = int(round(roi.x * scale_x))
        y1 = int(round(roi.y * scale_y))
        x2 = x1 + int(round(roi.width * scale_x))
        y2 = y1 + int(round(roi.height * scale_y))
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 200, 255), 2)
        cv2.putText(
            frame,
            "ROI",
            (x1 + 6, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 200, 255),
            2,
            cv2.LINE_AA,
        )

    def _draw_track(
        self,
        frame: np.ndarray,
        bbox: tuple[int, int, int, int],
        vote: RecognitionVote | None,
        track_id: int,
    ) -> None:
        x, y, w, h = bbox
        is_known = vote is not None and vote.student_id is not None
        color = (0, 180, 0) if is_known else (0, 0, 255)
        label = f"ID {track_id} | Unknown"
        if is_known:
            label = (
                f"ID {track_id} | {vote.pinfl} | "
                f"{to_display_name(vote.full_name)} | {vote.similarity * 100:.1f}%"
            )

        cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
        cv2.rectangle(
            frame,
            (x, max(0, y - 32)),
            (x + max(260, w), y),
            color,
            -1,
        )
        cv2.putText(
            frame,
            label,
            (x + 6, max(22, y - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )


class LatestFrameReader:
    def __init__(self, source: str | int) -> None:
        self.source = source
        self.capture: cv2.VideoCapture | None = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._latest_frame: np.ndarray | None = None
        self._sequence = 0
        self._error = ""
        self._consecutive_failures = 0
        self._retry_seconds = float(
            getattr(settings, "FACE_RECOGNITION_CAPTURE_RETRY_SECONDS", 1.5)
        )

        if not self._open_capture():
            self._error = f"Stream ochilmadi: {source}"
            return

        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def read_latest(
        self,
        previous_sequence: int,
        timeout_seconds: float = 1.0,
    ) -> tuple[int, np.ndarray | None, str]:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline and not self._stop_event.is_set():
            with self._lock:
                if self._sequence > previous_sequence and self._latest_frame is not None:
                    return self._sequence, self._latest_frame.copy(), self._error
                if self._error and self._latest_frame is None:
                    return self._sequence, None, self._error
            time.sleep(0.01)

        with self._lock:
            frame = None
            if not self._error and self._latest_frame is not None:
                frame = self._latest_frame.copy()
            return self._sequence, frame, self._error

    def close(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        if self.capture is not None:
            self.capture.release()

    def _open_capture(self) -> bool:
        if self.capture is not None:
            self.capture.release()
        self.capture = cv2.VideoCapture(self.source)
        self.capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return bool(self.capture.isOpened())

    def _reopen_capture(self) -> None:
        with self._lock:
            self._error = f"Stream qayta ulanmoqda: {self.source}"
        time.sleep(self._retry_seconds)
        if not self._stop_event.is_set() and self._open_capture():
            with self._lock:
                self._error = ""
            self._consecutive_failures = 0

    def _read_loop(self) -> None:
        while not self._stop_event.is_set():
            if self.capture is None or not self.capture.isOpened():
                self._reopen_capture()
                continue

            success, frame = self.capture.read()
            if not success or frame is None:
                self._consecutive_failures += 1
                with self._lock:
                    self._error = f"Frame o'qib bo'lmadi: {self.source}"
                if self._consecutive_failures >= 15:
                    self._reopen_capture()
                    continue
                time.sleep(0.05)
                continue

            self._consecutive_failures = 0
            with self._lock:
                self._latest_frame = frame
                self._sequence += 1
                self._error = ""


def mjpeg_stream_frames(
    source: str | int,
    backend: str | None = None,
    camera_id: int | None = None,
):
    try:
        pipeline = LiveFaceRecognitionPipeline(
            backend=backend,
            source=source,
            camera_id=camera_id,
        )
    except Exception as exc:
        while True:
            yield encode_status_frame("Recognition pipeline ochilmadi", str(exc))
            time.sleep(1)

    reader = LatestFrameReader(source)
    last_sequence = 0
    output_fps = float(getattr(settings, "FACE_RECOGNITION_OUTPUT_FPS", 12.0))
    frame_interval = 0.0 if output_fps <= 0 else 1.0 / output_fps
    last_yield_at = 0.0
    try:
        while True:
            sequence, frame, error = reader.read_latest(last_sequence)
            last_sequence = sequence

            if frame is None:
                yield encode_status_frame(
                    error or f"Frame kutilmoqda: {source}",
                    (
                        f"Backend: {pipeline.backend_info.backend} | "
                        f"Gallery students: {len(pipeline.gallery.entries)}"
                    ),
                )
                time.sleep(0.1)
                continue

            try:
                annotated_frame = pipeline.annotate_frame(frame)
            except Exception as exc:
                yield encode_status_frame("Frame processing xatosi", str(exc))
                time.sleep(0.2)
                continue

            ok, buffer = cv2.imencode(
                ".jpg",
                annotated_frame,
                [cv2.IMWRITE_JPEG_QUALITY, 80],
            )
            if not ok:
                continue

            if frame_interval > 0:
                remaining = (last_yield_at + frame_interval) - time.monotonic()
                if remaining > 0:
                    time.sleep(remaining)

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
            )
            last_yield_at = time.monotonic()
    finally:
        reader.close()


def annotate_uploaded_frame(
    frame_bytes: bytes,
    cache_key: str,
    backend: str | None = None,
) -> bytes:
    if not frame_bytes:
        raise ValueError("Bo'sh frame yuborildi.")

    np_buffer = np.frombuffer(frame_bytes, dtype=np.uint8)
    frame = cv2.imdecode(np_buffer, cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("Frame decode bo'lmadi.")

    pipeline = _get_browser_pipeline(cache_key=cache_key, backend=backend)
    annotated_frame = pipeline.annotate_frame(frame)
    ok, buffer = cv2.imencode(
        ".jpg",
        annotated_frame,
        [cv2.IMWRITE_JPEG_QUALITY, 82],
    )
    if not ok:
        raise ValueError("Annotatsiyalangan frame encode bo'lmadi.")
    return buffer.tobytes()


def _get_browser_pipeline(
    cache_key: str,
    backend: str | None = None,
) -> LiveFaceRecognitionPipeline:
    selected_backend = parse_recognition_backend(backend)
    now_monotonic = time.monotonic()

    with _BROWSER_PIPELINE_LOCK:
        stale_keys = [
            key
            for key, cached in _BROWSER_PIPELINES.items()
            if (now_monotonic - cached.last_used_monotonic) > _BROWSER_PIPELINE_TTL_SECONDS
        ]
        for stale_key in stale_keys:
            _BROWSER_PIPELINES.pop(stale_key, None)

        cached = _BROWSER_PIPELINES.get(cache_key)
        if cached is None or cached.backend != selected_backend:
            pipeline = LiveFaceRecognitionPipeline(
                backend=selected_backend,
                source="browser-live-preview",
                camera_id=None,
                attendance_enabled=False,
            )
            _BROWSER_PIPELINES[cache_key] = CachedBrowserPipeline(
                pipeline=pipeline,
                backend=selected_backend,
                last_used_monotonic=now_monotonic,
            )
            return pipeline

        cached.last_used_monotonic = now_monotonic
        return cached.pipeline


def encode_status_frame(title: str, subtitle: str):
    frame = np.zeros((480, 854, 3), dtype=np.uint8)
    cv2.putText(
        frame,
        title,
        (30, 220),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        subtitle,
        (30, 270),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (200, 200, 200),
        2,
        cv2.LINE_AA,
    )
    _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return (
        b"--frame\r\n"
        b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
    )


def parse_stream_source(source: str | None):
    if source in {None, ""}:
        return getattr(settings, "FACE_RECOGNITION_STREAM_URL", "")
    if source == "webcam":
        return 0
    if source.isdigit():
        return int(source)
    return source


def parse_camera_id(camera_id: str | None) -> int | None:
    if camera_id in {None, ""}:
        return getattr(settings, "FACE_RECOGNITION_CAMERA_ID", None)
    if camera_id.isdigit():
        return int(camera_id)
    return getattr(settings, "FACE_RECOGNITION_CAMERA_ID", None)


def parse_recognition_backend(backend: str | None) -> str:
    if backend in EXTRACTOR_BY_BACKEND:
        return backend
    default_backend = getattr(settings, "FACE_RECOGNITION_BACKEND", "arcface")
    if default_backend in EXTRACTOR_BY_BACKEND:
        return default_backend
    return "arcface"


def resolve_backend_info(backend: str | None = None) -> RecognitionBackendInfo:
    selected_backend = parse_recognition_backend(backend)
    extractor_class = EXTRACTOR_BY_BACKEND[selected_backend]
    thresholds = getattr(
        settings,
        "FACE_RECOGNITION_BACKEND_THRESHOLDS",
        {
            "arcface": 0.35,
            "sface": 0.45,
        },
    )
    return RecognitionBackendInfo(
        backend=selected_backend,
        model_name=extractor_class.model_name,
        threshold=float(thresholds.get(selected_backend, 0.45)),
        embedding_field=extractor_class.embedding_field,
    )


def to_display_name(full_name: str) -> str:
    normalized = (
        full_name.replace("`", "")
        .replace("‘", "")
        .replace("’", "")
        .replace("ʼ", "")
        .replace("ʻ", "")
        .replace("'", "")
        .lower()
    )
    return "".join(CYRILLIC_TO_LATIN.get(char, char) for char in normalized).upper()
