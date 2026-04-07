from dataclasses import dataclass

from django.conf import settings

from legacy_data.models import Auditorium, AuditoriumCamera, Camera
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
                }
                for choice in CameraPageManager._load_camera_choices()
            ],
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
    def _load_camera_choices() -> list[CameraChoice]:
        auditorium_by_id = {
            auditorium.id: auditorium
            for auditorium in Auditorium.objects.all().only("id", "name")
        }
        choices: list[CameraChoice] = []
        for camera in Camera.objects.all().order_by("name"):
            auditorium_id = (
                AuditoriumCamera.objects.filter(camera_id=camera.id)
                .values_list("auditorium_id", flat=True)
                .first()
            )
            auditorium = auditorium_by_id.get(auditorium_id)
            choices.append(
                CameraChoice(
                    id=int(camera.id),
                    name=camera.name,
                    auditorium_name=auditorium.name if auditorium else "",
                )
            )
        return choices
