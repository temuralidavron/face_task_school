from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlencode

from django.conf import settings
from django.urls import reverse

from legacy_data.models import AiAttendanceFinal, Auditorium, AuditoriumCamera, Camera
from legacy_data.services.live_face_recognition import (
    parse_camera_id,
    parse_recognition_backend,
    resolve_backend_info,
)


@dataclass(frozen=True)
class CameraChoice:
    id: int
    name: str
    auditorium_name: str
    source_url: str
    preview_url: str
    detail_url: str
    monitor_url: str


@dataclass(frozen=True)
class CameraMonitorContext:
    backend: str
    model_name: str
    threshold: float
    selected_camera_id: int | None
    selected_camera_name: str
    selected_auditorium_name: str
    selected_source: str
    selected_preview_url: str
    selected_detail_url: str
    available_cameras: list[dict[str, object]]
    recent_attendance: list[dict[str, object]]

    def as_dict(self) -> dict[str, object]:
        return {
            "backend": self.backend,
            "model_name": self.model_name,
            "threshold": self.threshold,
            "selected_camera_id": self.selected_camera_id,
            "selected_camera_name": self.selected_camera_name,
            "selected_auditorium_name": self.selected_auditorium_name,
            "selected_source": self.selected_source,
            "selected_preview_url": self.selected_preview_url,
            "selected_detail_url": self.selected_detail_url,
            "available_cameras": self.available_cameras,
            "recent_attendance": self.recent_attendance,
        }


@dataclass(frozen=True)
class CameraPageContext:
    source: str
    backend: str
    model_name: str
    threshold: float
    camera_id: int | None
    camera_name: str
    auditorium_name: str
    available_cameras: list[dict[str, object]]

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "backend": self.backend,
            "model_name": self.model_name,
            "threshold": self.threshold,
            "camera_id": self.camera_id,
            "camera_name": self.camera_name,
            "auditorium_name": self.auditorium_name,
            "available_cameras": self.available_cameras,
        }


class CameraPageManager:
    @staticmethod
    def build_context(
        source: str | None = None,
        backend: str | None = None,
        camera_id: str | None = None,
    ) -> CameraPageContext:
        selected_source = source or getattr(
            settings,
            "FACE_RECOGNITION_STREAM_URL",
            "",
        )
        selected_camera_id = parse_camera_id(camera_id)
        selected_backend = parse_recognition_backend(backend)
        backend_info = resolve_backend_info(selected_backend)
        camera, auditorium = CameraPageManager._load_camera_context(selected_camera_id)

        return CameraPageContext(
            source=selected_source,
            backend=backend_info.backend,
            model_name=backend_info.model_name,
            threshold=backend_info.threshold,
            camera_id=selected_camera_id,
            camera_name=camera.name if camera else "",
            auditorium_name=auditorium.name if auditorium else "",
            available_cameras=[
                {
                    "id": choice.id,
                    "name": choice.name,
                    "auditorium_name": choice.auditorium_name,
                    "source_url": choice.source_url,
                    "preview_url": choice.preview_url,
                    "detail_url": choice.detail_url,
                    "monitor_url": choice.monitor_url,
                }
                for choice in CameraPageManager._load_camera_choices(
                    backend=backend_info.backend,
                )
            ],
        )

    @staticmethod
    def build_monitor_context(
        backend: str | None = None,
        camera_id: str | None = None,
    ) -> CameraMonitorContext:
        selected_backend = parse_recognition_backend(backend)
        backend_info = resolve_backend_info(selected_backend)
        available_cameras = CameraPageManager._load_camera_choices(
            backend=backend_info.backend,
        )
        selected_camera_id = parse_camera_id(camera_id)
        if selected_camera_id is None and available_cameras:
            selected_camera_id = available_cameras[0].id

        selected_camera = next(
            (item for item in available_cameras if item.id == selected_camera_id),
            available_cameras[0] if available_cameras else None,
        )

        return CameraMonitorContext(
            backend=backend_info.backend,
            model_name=backend_info.model_name,
            threshold=backend_info.threshold,
            selected_camera_id=selected_camera.id if selected_camera else None,
            selected_camera_name=selected_camera.name if selected_camera else "",
            selected_auditorium_name=(
                selected_camera.auditorium_name if selected_camera else ""
            ),
            selected_source=selected_camera.source_url if selected_camera else "",
            selected_preview_url=selected_camera.preview_url if selected_camera else "",
            selected_detail_url=selected_camera.detail_url if selected_camera else "",
            available_cameras=[
                {
                    "id": choice.id,
                    "name": choice.name,
                    "auditorium_name": choice.auditorium_name,
                    "source_url": choice.source_url,
                    "preview_url": choice.preview_url,
                    "detail_url": choice.detail_url,
                    "monitor_url": choice.monitor_url,
                }
                for choice in available_cameras
            ],
            recent_attendance=CameraPageManager._load_recent_attendance(),
        )

    @staticmethod
    def _load_camera_context(
        camera_id: int | None,
    ) -> tuple[Camera | None, Auditorium | None]:
        if camera_id is None:
            return None, None

        camera = Camera.objects.filter(id=camera_id).first()
        if camera is None:
            return None, None

        auditorium_id = (
            AuditoriumCamera.objects.filter(camera_id=camera_id)
            .values_list("auditorium_id", flat=True)
            .first()
        )
        auditorium = None
        if auditorium_id is not None:
            auditorium = Auditorium.objects.filter(id=auditorium_id).first()
        return camera, auditorium

    @staticmethod
    def _load_camera_choices(backend: str | None = None) -> list[CameraChoice]:
        selected_backend = parse_recognition_backend(backend)
        auditorium_by_id = {
            auditorium.id: auditorium
            for auditorium in Auditorium.objects.all().only("id", "name")
        }
        choices: list[CameraChoice] = []
        for camera in Camera.objects.all().order_by("id"):
            auditorium_id = (
                AuditoriumCamera.objects.filter(camera_id=camera.id)
                .values_list("auditorium_id", flat=True)
                .first()
            )
            auditorium = auditorium_by_id.get(auditorium_id)
            source_url = CameraPageManager._build_camera_stream_url(camera.id)
            choices.append(
                CameraChoice(
                    id=int(camera.id),
                    name=camera.name,
                    auditorium_name=auditorium.name if auditorium else "",
                    source_url=source_url,
                    preview_url=CameraPageManager._build_camera_preview_url(camera.id),
                    detail_url=CameraPageManager._build_detail_url(
                        camera_id=int(camera.id),
                        backend=selected_backend,
                        source_url=source_url,
                    ),
                    monitor_url=CameraPageManager._build_monitor_url(
                        camera_id=int(camera.id),
                        backend=selected_backend,
                    ),
                )
            )
        return choices

    @staticmethod
    def _build_camera_stream_url(camera_id: int) -> str:
        base_url = getattr(
            settings,
            "CAMERA_STREAM_BASE_URL",
            "https://edu-api.devel.uz",
        ).rstrip("/")
        return f"{base_url}/cam{camera_id}/video1_stream.m3u8"

    @staticmethod
    def _build_camera_preview_url(camera_id: int) -> str:
        base_url = getattr(
            settings,
            "CAMERA_STREAM_BASE_URL",
            "https://edu-api.devel.uz",
        ).rstrip("/")
        return (
            f"{base_url}/cam{camera_id}/"
            "?controls=0&muted=1&autoplay=1&playsinline=1"
        )

    @staticmethod
    def _build_detail_url(camera_id: int, backend: str, source_url: str) -> str:
        query = urlencode(
            {
                "source": source_url,
                "backend": backend,
                "camera_id": camera_id,
            }
        )
        return f"{reverse('face-camera-page')}?{query}"

    @staticmethod
    def _build_monitor_url(camera_id: int, backend: str) -> str:
        query = urlencode(
            {
                "backend": backend,
                "camera_id": camera_id,
            }
        )
        return f"{reverse('face-camera-monitor-page')}?{query}"

    @staticmethod
    def _load_recent_attendance(limit: int = 12) -> list[dict[str, object]]:
        camera_name_by_id = {
            int(camera.id): camera.name
            for camera in Camera.objects.all().only("id", "name")
        }
        rows = (
            AiAttendanceFinal.objects.select_related(
                "student",
                "schedule",
                "schedule__auditorium",
            )
            .order_by("-id")[:limit]
        )
        payload: list[dict[str, object]] = []
        for row in rows:
            local_time = ""
            if row.timestamp:
                local_time = datetime.fromtimestamp(
                    int(row.timestamp),
                    UTC,
                ).astimezone().strftime("%H:%M:%S")
            lesson_pair = row.schedule.lesson_pair if row.schedule else {}
            camera_room = camera_name_by_id.get(int(row.camera_id or 0), "")
            schedule_room = (
                row.schedule.auditorium.name
                if row.schedule and row.schedule.auditorium
                else ""
            )
            payload.append(
                {
                    "student_name": (row.student.full_name or "").strip() or f"Student #{row.student_id}",
                    "pinfl": (row.student.student_id_number or "").strip() if row.student else "",
                    "camera_id": row.camera_id,
                    "camera_name": camera_room,
                    "room_name": camera_room or schedule_room or "Aniqlanmagan",
                    "lesson_number": str(lesson_pair.get("lesson_number", "") or ""),
                    "lesson_start_time": str(lesson_pair.get("start_time", "") or ""),
                    "lesson_end_time": str(lesson_pair.get("end_time", "") or ""),
                    "status": row.status or "",
                    "source": row.source or "",
                    "similarity": float(row.similarity or 0.0),
                    "time_label": local_time,
                }
            )
        return payload
