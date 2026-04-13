import logging
from datetime import datetime
from io import BytesIO
from uuid import uuid4

from django.conf import settings
from legacy_data.timezone_utils import timestamp_to_local_datetime

try:
    from minio import Minio
    from minio.error import S3Error
except ImportError:  # pragma: no cover
    Minio = None
    S3Error = Exception


logger = logging.getLogger(__name__)


class MinioSnapshotStorage:
    def __init__(self) -> None:
        self.enabled = bool(
            getattr(settings, "FACE_ATTENDANCE_MINIO_ENABLED", False)
        )
        self.endpoint = str(getattr(settings, "MINIO_ENDPOINT", "") or "").strip()
        self.access_key = str(getattr(settings, "MINIO_ACCESS_KEY", "") or "").strip()
        self.secret_key = str(getattr(settings, "MINIO_SECRET_KEY", "") or "").strip()
        self.bucket = str(
            getattr(settings, "MINIO_BUCKET", "attendance-snapshots") or ""
        ).strip()
        self.secure = bool(getattr(settings, "MINIO_SECURE", False))
        self.region = str(getattr(settings, "MINIO_REGION", "") or "").strip() or None
        self.auto_create_bucket = bool(
            getattr(settings, "MINIO_AUTO_CREATE_BUCKET", True)
        )
        self.snapshot_prefix = str(
            getattr(settings, "MINIO_SNAPSHOT_PREFIX", "attendance")
        ).strip("/") or "attendance"
        self._client = None
        self._bucket_ready = False
        self._warned_unavailable = False

    def upload_snapshot(
        self,
        *,
        jpeg_bytes: bytes,
        student_id: int,
        camera_id: int | None,
        schedule_id: int | None,
        lesson_date_ts: int,
        captured_at: datetime,
    ) -> str | None:
        if not jpeg_bytes:
            return None

        client = self._get_client()
        if client is None:
            return None

        try:
            self._ensure_bucket(client)
            object_name = self._build_object_name(
                student_id=student_id,
                camera_id=camera_id,
                schedule_id=schedule_id,
                lesson_date_ts=lesson_date_ts,
                captured_at=captured_at,
            )
            client.put_object(
                self.bucket,
                object_name,
                BytesIO(jpeg_bytes),
                length=len(jpeg_bytes),
                content_type="image/jpeg",
            )
            return f"minio://{self.bucket}/{object_name}"
        except S3Error as exc:
            logger.warning("MinIO snapshot upload failed: %s", exc)
            return None
        except Exception as exc:  # pragma: no cover
            logger.warning("Unexpected MinIO snapshot upload failure: %s", exc)
            return None

    def _get_client(self):
        if not self.enabled:
            return None
        if Minio is None:
            self._warn_unavailable("`minio` Python paketi o'rnatilmagan.")
            return None
        if not self.endpoint or not self.access_key or not self.secret_key or not self.bucket:
            self._warn_unavailable("MinIO sozlamalari to'liq emas.")
            return None
        if self._client is None:
            self._client = Minio(
                self.endpoint,
                access_key=self.access_key,
                secret_key=self.secret_key,
                secure=self.secure,
                region=self.region,
            )
        return self._client

    def _ensure_bucket(self, client) -> None:
        if self._bucket_ready:
            return

        if client.bucket_exists(self.bucket):
            self._bucket_ready = True
            return

        if not self.auto_create_bucket:
            raise RuntimeError(f"MinIO bucket topilmadi: {self.bucket}")

        create_kwargs = {"bucket_name": self.bucket}
        if self.region:
            create_kwargs["location"] = self.region
        client.make_bucket(**create_kwargs)
        self._bucket_ready = True

    def _warn_unavailable(self, reason: str) -> None:
        if self._warned_unavailable:
            return
        logger.warning("MinIO snapshot storage o'chirildi: %s", reason)
        self._warned_unavailable = True

    def _build_object_name(
        self,
        *,
        student_id: int,
        camera_id: int | None,
        schedule_id: int | None,
        lesson_date_ts: int,
        captured_at: datetime,
    ) -> str:
        lesson_day = timestamp_to_local_datetime(int(lesson_date_ts)).strftime("%Y%m%d")
        capture_stamp = captured_at.strftime("%H%M%S")
        camera_segment = f"c{int(camera_id)}" if camera_id is not None else "c0"
        schedule_segment = f"sch{int(schedule_id)}" if schedule_id is not None else "sch0"
        unique_suffix = uuid4().hex[:10]
        return (
            f"{self.snapshot_prefix}/{lesson_day}/{camera_segment}/"
            f"s{int(student_id)}/{schedule_segment}_{capture_stamp}_{unique_suffix}.jpg"
        )
