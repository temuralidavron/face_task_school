import base64
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, time as datetime_time

import cv2
import numpy as np
from django.conf import settings
from django.db import transaction

from legacy_data.models import (
    AiAttendance,
    AiAttendanceFinal,
    Attendance,
    AuditoriumCamera,
    Schedule,
    Student,
)
from legacy_data.services.face_tracking import RecognitionVote
from legacy_data.services.minio_snapshot_storage import MinioSnapshotStorage
from legacy_data.timezone_utils import now_in_app_timezone, timestamp_to_local_datetime


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScheduleContext:
    schedule: Schedule
    lesson_date_ts: int
    lesson_start_minutes: int | None
    is_late: bool
    needs_review: bool
    attendance_allowed: bool


@dataclass(frozen=True)
class AttendanceWriteResult:
    ai_attendance_id: int
    ai_attendance_final_id: int
    attendance_id: int | None
    schedule_id: int
    status: str
    needs_review: bool


class LiveAttendanceWriter:
    def __init__(
        self,
        backend: str,
        source: str | int,
        camera_id: int | None = None,
    ) -> None:
        self.enabled = bool(getattr(settings, "FACE_ATTENDANCE_WRITE_ENABLED", True))
        self.backend = str(backend)[:16] or "camera"
        self.image_ref = str(source)[:255]
        self.camera_id = camera_id
        self.cooldown_seconds = float(
            getattr(settings, "FACE_ATTENDANCE_WRITE_COOLDOWN_SECONDS", 120)
        )
        self.late_grace_minutes = int(
            getattr(settings, "FACE_ATTENDANCE_LATE_GRACE_MINUTES", 5)
        )
        self.active_window_before_minutes = int(
            getattr(settings, "FACE_ATTENDANCE_ACTIVE_WINDOW_BEFORE_MINUTES", 5)
        )
        self.active_window_after_minutes = int(
            getattr(settings, "FACE_ATTENDANCE_ACTIVE_WINDOW_AFTER_MINUTES", 10)
        )
        self.weekday_template_fallback_enabled = bool(
            getattr(
                settings,
                "FACE_ATTENDANCE_WEEKDAY_TEMPLATE_FALLBACK_ENABLED",
                True,
            )
        )
        self.require_mapped_camera = bool(
            getattr(settings, "FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA", True)
        )
        self.template_fallback_review = bool(
            getattr(settings, "FACE_ATTENDANCE_TEMPLATE_FALLBACK_REVIEW", False)
        )
        self.group_fallback_any_auditorium = bool(
            getattr(
                settings,
                "FACE_ATTENDANCE_GROUP_FALLBACK_ANY_AUDITORIUM",
                False,
            )
        )
        self.group_fallback_review = bool(
            getattr(settings, "FACE_ATTENDANCE_GROUP_FALLBACK_REVIEW", True)
        )
        self.force_write_with_latest_schedule = bool(
            getattr(
                settings,
                "FACE_ATTENDANCE_FORCE_WRITE_WITH_LATEST_SCHEDULE",
                False,
            )
        )
        self.force_write_review = bool(
            getattr(settings, "FACE_ATTENDANCE_FORCE_WRITE_REVIEW", True)
        )
        self.keep_base64 = bool(
            getattr(settings, "FACE_ATTENDANCE_KEEP_BASE64", True)
        )
        self.snapshot_max_side = int(
            getattr(settings, "FACE_ATTENDANCE_SNAPSHOT_MAX_SIDE", 240)
        )
        self.snapshot_jpeg_quality = int(
            getattr(settings, "FACE_ATTENDANCE_SNAPSHOT_JPEG_QUALITY", 80)
        )
        self.snapshot_bbox_padding = float(
            getattr(settings, "FACE_ATTENDANCE_SNAPSHOT_BBOX_PADDING", 0.22)
        )
        self.snapshot_storage = MinioSnapshotStorage()
        self._recent_write_monotonic_by_key: dict[tuple[int, int], float] = {}
        self._student_cache: dict[int, Student] = {}
        self._auditorium_ids: tuple[int, ...] | None = None
        self._auditorium_ids_resolved = False

    def record_vote(
        self,
        vote: RecognitionVote | None,
        frame: np.ndarray | None = None,
        bbox: tuple[int, int, int, int] | None = None,
    ) -> AttendanceWriteResult | None:
        if not self.enabled or vote is None or vote.student_id is None:
            return None

        student = self._get_student(vote.student_id)
        if student is None:
            return None

        now_aware = now_in_app_timezone()
        now_local = now_aware.replace(tzinfo=None)
        schedule_context = self._resolve_schedule_context(student, now_local)
        if schedule_context is None:
            return None

        write_key = (student.id, schedule_context.schedule.id)
        monotonic_now = time.monotonic()
        last_write_at = self._recent_write_monotonic_by_key.get(write_key)
        if last_write_at is not None and (
            monotonic_now - last_write_at
        ) < self.cooldown_seconds:
            return None

        arrived_ts = int(now_aware.timestamp())
        status = "late" if schedule_context.is_late else "present"
        if schedule_context.needs_review:
            status = "late_review" if schedule_context.is_late else "review"
        snapshot_jpeg = self._encode_snapshot_jpeg(frame=frame, bbox=bbox)
        snapshot_base64 = (
            base64.b64encode(snapshot_jpeg).decode("ascii")
            if snapshot_jpeg and self.keep_base64
            else None
        )
        snapshot_ref = self._store_snapshot(
            jpeg_bytes=snapshot_jpeg,
            student=student,
            schedule_context=schedule_context,
            captured_at=now_local,
        )
        day_start = schedule_context.lesson_date_ts
        day_end = day_start + 86400
        existing_final = (
            AiAttendanceFinal.objects.filter(
                student_id=student.id,
                schedule_id=schedule_context.schedule.id,
                timestamp__gte=day_start,
                timestamp__lt=day_end,
            )
            .order_by("-id")
            .first()
        )
        if existing_final is not None:
            if (
                existing_final.needs_review
                and schedule_context.attendance_allowed
                and not schedule_context.needs_review
            ):
                ai_attendance = existing_final.ai_attendance
                with transaction.atomic():
                    attendance = self._upsert_attendance(
                        student=student,
                        schedule=schedule_context.schedule,
                        lesson_date_ts=schedule_context.lesson_date_ts,
                        now_local=now_local,
                    )
                    if ai_attendance is not None:
                        ai_attendance.image = snapshot_ref
                        ai_attendance.image_base64 = snapshot_base64
                        ai_attendance.schedule = schedule_context.schedule
                        ai_attendance.arrived_time = arrived_ts
                        ai_attendance.lesson_time = (
                            schedule_context.lesson_start_minutes
                        )
                        ai_attendance.lesson_date = schedule_context.lesson_date_ts
                        ai_attendance.is_late = schedule_context.is_late
                        ai_attendance.updated_at = now_local
                        ai_attendance.save(
                            update_fields=[
                                "image",
                                "image_base64",
                                "schedule",
                                "arrived_time",
                                "lesson_time",
                                "lesson_date",
                                "is_late",
                                "updated_at",
                            ]
                        )
                    existing_final.image = snapshot_ref[:256]
                    existing_final.image_base64 = snapshot_base64
                    existing_final.schedule = schedule_context.schedule
                    existing_final.camera_id = self.camera_id
                    existing_final.lesson_date = schedule_context.lesson_date_ts
                    existing_final.timestamp = arrived_ts
                    existing_final.similarity = vote.similarity
                    existing_final.status = status
                    existing_final.source = self.backend
                    existing_final.needs_review = False
                    existing_final.updated_at = now_local
                    existing_final.save(
                        update_fields=[
                            "image",
                            "image_base64",
                            "schedule",
                            "camera_id",
                            "lesson_date",
                            "timestamp",
                            "similarity",
                            "status",
                            "source",
                            "needs_review",
                            "updated_at",
                        ]
                    )
                self._recent_write_monotonic_by_key[write_key] = monotonic_now
                return AttendanceWriteResult(
                    ai_attendance_id=int(ai_attendance.id) if ai_attendance else 0,
                    ai_attendance_final_id=int(existing_final.id),
                    attendance_id=int(attendance.id),
                    schedule_id=int(schedule_context.schedule.id),
                    status=status,
                    needs_review=False,
                )
            self._recent_write_monotonic_by_key[write_key] = monotonic_now
            return None

        with transaction.atomic():
            ai_attendance = AiAttendance.objects.create(
                image=snapshot_ref,
                image_base64=snapshot_base64,
                student=student,
                schedule=schedule_context.schedule,
                arrived_time=arrived_ts,
                lesson_time=schedule_context.lesson_start_minutes,
                lesson_date=schedule_context.lesson_date_ts,
                is_late=schedule_context.is_late,
                requested=False,
                created_at=now_local,
                updated_at=now_local,
            )
            ai_attendance_final = AiAttendanceFinal.objects.create(
                ai_attendance=ai_attendance,
                image=snapshot_ref[:256],
                image_base64=snapshot_base64,
                schedule=schedule_context.schedule,
                student=student,
                camera_id=self.camera_id,
                lesson_date=schedule_context.lesson_date_ts,
                timestamp=arrived_ts,
                similarity=vote.similarity,
                status=status,
                source=self.backend,
                needs_review=schedule_context.needs_review,
                confirmed_by=None,
                confirmed_at=None,
                created_at=now_local,
                updated_at=now_local,
            )
            attendance = None
            if schedule_context.attendance_allowed:
                attendance = self._upsert_attendance(
                    student=student,
                    schedule=schedule_context.schedule,
                    lesson_date_ts=schedule_context.lesson_date_ts,
                    now_local=now_local,
                )

        self._recent_write_monotonic_by_key[write_key] = monotonic_now
        return AttendanceWriteResult(
            ai_attendance_id=int(ai_attendance.id),
            ai_attendance_final_id=int(ai_attendance_final.id),
            attendance_id=int(attendance.id) if attendance is not None else None,
            schedule_id=int(schedule_context.schedule.id),
            status=status,
            needs_review=schedule_context.needs_review,
        )

    def _get_student(self, student_id: int) -> Student | None:
        cached_student = self._student_cache.get(student_id)
        if cached_student is not None:
            return cached_student

        student = Student.objects.select_related("group").filter(id=student_id).first()
        if student is not None:
            self._student_cache[student_id] = student
        return student

    def _upsert_attendance(
        self,
        student: Student,
        schedule: Schedule,
        lesson_date_ts: int,
        now_local: datetime,
    ) -> Attendance:
        attendance = (
            Attendance.objects.filter(
                student=student,
                schedule=schedule,
                lesson_date=lesson_date_ts,
            )
            .order_by("-id")
            .first()
        )
        if attendance is None:
            return Attendance.objects.create(
                hemis_id=None,
                student=student,
                schedule=schedule,
                absent_off=0,
                absent_on=0,
                lesson_date=lesson_date_ts,
                created_at=now_local,
                updated_at=now_local,
            )

        attendance.absent_off = 0
        attendance.absent_on = 0
        attendance.updated_at = now_local
        attendance.save(update_fields=["absent_off", "absent_on", "updated_at"])
        return attendance

    def _resolve_schedule_context(
        self,
        student: Student,
        now_local: datetime,
    ) -> ScheduleContext | None:
        current_minutes = now_local.hour * 60 + now_local.minute
        today_ts = self._schedule_day_timestamp(now_local)
        selected_schedule = self._find_active_schedule(
            student=student,
            lesson_date_ts=today_ts,
            current_minutes=current_minutes,
            restrict_to_camera_auditorium=True,
        )
        needs_review = self._camera_requires_review()

        if selected_schedule is None and self.weekday_template_fallback_enabled:
            template_day_ts = self._resolve_weekday_template_day(
                student=student,
                weekday=now_local.weekday(),
                restrict_to_camera_auditorium=True,
            )
            if template_day_ts is not None:
                selected_schedule = self._find_active_schedule(
                    student=student,
                    lesson_date_ts=template_day_ts,
                    current_minutes=current_minutes,
                    restrict_to_camera_auditorium=True,
                )
                needs_review = needs_review or (
                    template_day_ts != today_ts and self.template_fallback_review
                )

        if selected_schedule is None and self.group_fallback_any_auditorium:
            selected_schedule = self._find_active_schedule(
                student=student,
                lesson_date_ts=today_ts,
                current_minutes=current_minutes,
                restrict_to_camera_auditorium=False,
            )
            if (
                selected_schedule is None
                and self.weekday_template_fallback_enabled
            ):
                template_day_ts = self._resolve_weekday_template_day(
                    student=student,
                    weekday=now_local.weekday(),
                    restrict_to_camera_auditorium=False,
                )
                if template_day_ts is not None:
                    selected_schedule = self._find_active_schedule(
                        student=student,
                        lesson_date_ts=template_day_ts,
                        current_minutes=current_minutes,
                        restrict_to_camera_auditorium=False,
                    )
            if selected_schedule is not None:
                needs_review = needs_review or self.group_fallback_review

        if selected_schedule is None and self.force_write_with_latest_schedule:
            selected_schedule = self._resolve_force_write_schedule(
                student=student,
                current_minutes=current_minutes,
                weekday=now_local.weekday(),
            )
            if selected_schedule is not None:
                needs_review = needs_review or self.force_write_review

        if selected_schedule is None:
            return None

        lesson_start_minutes = self._time_to_minutes(
            (selected_schedule.lesson_pair or {}).get("start_time")
        )
        is_late = (
            lesson_start_minutes is not None
            and current_minutes > lesson_start_minutes + self.late_grace_minutes
        )
        return ScheduleContext(
            schedule=selected_schedule,
            lesson_date_ts=today_ts,
            lesson_start_minutes=lesson_start_minutes,
            is_late=is_late,
            needs_review=needs_review,
            attendance_allowed=self._attendance_allowed(),
        )

    def _find_active_schedule(
        self,
        student: Student,
        lesson_date_ts: int,
        current_minutes: int,
        restrict_to_camera_auditorium: bool,
    ) -> Schedule | None:
        schedules = self._load_schedules_for_day(
            student=student,
            lesson_date_ts=lesson_date_ts,
            restrict_to_camera_auditorium=restrict_to_camera_auditorium,
        )
        return self._select_schedule_by_time(schedules, current_minutes)

    def _load_schedules_for_day(
        self,
        student: Student,
        lesson_date_ts: int,
        restrict_to_camera_auditorium: bool,
    ) -> list[Schedule]:
        if student.group_id is None:
            return []

        queryset = Schedule.objects.filter(
            group_id=student.group_id,
            lesson_date=lesson_date_ts,
        )
        if not restrict_to_camera_auditorium:
            return list(queryset.order_by("id"))

        auditorium_ids = self._resolve_auditorium_ids()
        if auditorium_ids is None:
            return list(queryset.order_by("id"))
        if auditorium_ids:
            return list(queryset.filter(auditorium_id__in=auditorium_ids).order_by("id"))

        return list(queryset.order_by("id"))

    def _resolve_weekday_template_day(
        self,
        student: Student,
        weekday: int,
        restrict_to_camera_auditorium: bool,
    ) -> int | None:
        if student.group_id is None:
            return None

        queryset = Schedule.objects.filter(group_id=student.group_id)
        if not restrict_to_camera_auditorium:
            return self._pick_matching_weekday_day(
                queryset.values_list("lesson_date", flat=True).distinct(),
                weekday,
            )

        auditorium_ids = self._resolve_auditorium_ids()
        if auditorium_ids:
            template_day = self._pick_matching_weekday_day(
                queryset.filter(auditorium_id__in=auditorium_ids)
                .values_list("lesson_date", flat=True)
                .distinct(),
                weekday,
            )
            return template_day
        if auditorium_ids is None:
            return self._pick_matching_weekday_day(
                queryset.values_list("lesson_date", flat=True).distinct(),
                weekday,
            )

        return self._pick_matching_weekday_day(
            queryset.values_list("lesson_date", flat=True).distinct(),
            weekday,
        )

    def _resolve_auditorium_ids(self) -> tuple[int, ...] | None:
        if self._auditorium_ids_resolved:
            return self._auditorium_ids

        if self.camera_id is None:
            self._auditorium_ids = None
            self._auditorium_ids_resolved = True
            return self._auditorium_ids

        self._auditorium_ids = tuple(
            AuditoriumCamera.objects.filter(camera_id=self.camera_id)
            .values_list("auditorium_id", flat=True)
            .distinct()
        )
        self._auditorium_ids_resolved = True
        return self._auditorium_ids

    def _camera_requires_review(self) -> bool:
        if not self.require_mapped_camera:
            return False
        auditorium_ids = self._resolve_auditorium_ids()
        return not auditorium_ids

    def _attendance_allowed(self) -> bool:
        return not self._camera_requires_review()

    def _resolve_force_write_schedule(
        self,
        student: Student,
        current_minutes: int,
        weekday: int,
    ) -> Schedule | None:
        if student.group_id is None:
            return None

        queryset = Schedule.objects.filter(group_id=student.group_id)
        template_day = self._pick_matching_weekday_day(
            queryset.values_list("lesson_date", flat=True).distinct(),
            weekday,
        )
        if template_day is not None:
            schedules = list(queryset.filter(lesson_date=template_day).order_by("id"))
            active_match = self._select_schedule_by_time(schedules, current_minutes)
            if active_match is not None:
                return active_match
            nearest_match = self._select_nearest_schedule_by_time(
                schedules,
                current_minutes,
            )
            if nearest_match is not None:
                return nearest_match

        latest_schedule = queryset.order_by("-lesson_date", "-id").first()
        if latest_schedule is None:
            return None

        latest_day_schedules = list(
            queryset.filter(lesson_date=latest_schedule.lesson_date).order_by("id")
        )
        nearest_match = self._select_nearest_schedule_by_time(
            latest_day_schedules,
            current_minutes,
        )
        return nearest_match or latest_schedule

    @staticmethod
    def _pick_matching_weekday_day(
        lesson_dates,
        weekday: int,
    ) -> int | None:
        matching_dates = [
            int(lesson_date)
            for lesson_date in lesson_dates
            if timestamp_to_local_datetime(int(lesson_date)).weekday() == weekday
        ]
        if not matching_dates:
            return None
        return max(matching_dates)

    def _select_schedule_by_time(
        self,
        schedules: list[Schedule],
        current_minutes: int,
    ) -> Schedule | None:
        best_schedule: Schedule | None = None
        best_priority: tuple[int, int, int] | None = None

        for schedule in schedules:
            lesson_pair = schedule.lesson_pair or {}
            start_minutes = self._time_to_minutes(lesson_pair.get("start_time"))
            end_minutes = self._time_to_minutes(lesson_pair.get("end_time"))
            if start_minutes is None:
                continue
            if end_minutes is None:
                end_minutes = start_minutes

            window_start = start_minutes - self.active_window_before_minutes
            window_end = end_minutes + self.active_window_after_minutes
            if current_minutes < window_start or current_minutes > window_end:
                continue

            if start_minutes <= current_minutes <= end_minutes:
                priority = (0, abs(current_minutes - start_minutes), start_minutes)
            elif current_minutes < start_minutes:
                priority = (1, start_minutes - current_minutes, start_minutes)
            else:
                priority = (2, current_minutes - end_minutes, start_minutes)

            if best_priority is None or priority < best_priority:
                best_priority = priority
                best_schedule = schedule

        return best_schedule

    def _select_nearest_schedule_by_time(
        self,
        schedules: list[Schedule],
        current_minutes: int,
    ) -> Schedule | None:
        best_schedule: Schedule | None = None
        best_priority: tuple[int, int, int] | None = None

        for schedule in schedules:
            lesson_pair = schedule.lesson_pair or {}
            start_minutes = self._time_to_minutes(lesson_pair.get("start_time"))
            end_minutes = self._time_to_minutes(lesson_pair.get("end_time"))
            if start_minutes is None:
                continue
            if end_minutes is None:
                end_minutes = start_minutes

            if current_minutes < start_minutes:
                distance = start_minutes - current_minutes
            elif current_minutes > end_minutes:
                distance = current_minutes - end_minutes
            else:
                distance = 0

            priority = (distance, abs(current_minutes - start_minutes), start_minutes)
            if best_priority is None or priority < best_priority:
                best_priority = priority
                best_schedule = schedule

        return best_schedule

    @staticmethod
    def _schedule_day_timestamp(now_local: datetime) -> int:
        return int(
            datetime.combine(
                now_local.date(),
                datetime_time.min,
                tzinfo=UTC,
            ).timestamp()
        )

    @staticmethod
    def _time_to_minutes(raw_time: str | None) -> int | None:
        if not raw_time:
            return None
        try:
            hour, minute = raw_time.split(":", 1)
            return int(hour) * 60 + int(minute)
        except (TypeError, ValueError):
            return None

    def _encode_snapshot_base64(
        self,
        frame: np.ndarray | None,
        bbox: tuple[int, int, int, int] | None,
    ) -> str | None:
        snapshot_jpeg = self._encode_snapshot_jpeg(frame=frame, bbox=bbox)
        if snapshot_jpeg is None:
            return None
        return base64.b64encode(snapshot_jpeg).decode("ascii")

    def _encode_snapshot_jpeg(
        self,
        frame: np.ndarray | None,
        bbox: tuple[int, int, int, int] | None,
    ) -> bytes | None:
        if frame is None:
            return None

        crop = self._crop_face_snapshot(frame=frame, bbox=bbox)
        if crop is None:
            return None

        crop = self._resize_snapshot(crop)
        ok, buffer = cv2.imencode(
            ".jpg",
            crop,
            [cv2.IMWRITE_JPEG_QUALITY, self.snapshot_jpeg_quality],
        )
        if not ok:
            return None
        return buffer.tobytes()

    def _store_snapshot(
        self,
        jpeg_bytes: bytes | None,
        student: Student,
        schedule_context: ScheduleContext,
        captured_at: datetime,
    ) -> str:
        if not jpeg_bytes:
            return self.image_ref

        snapshot_ref = self.snapshot_storage.upload_snapshot(
            jpeg_bytes=jpeg_bytes,
            student_id=int(student.id),
            camera_id=self.camera_id,
            schedule_id=int(schedule_context.schedule.id),
            lesson_date_ts=int(schedule_context.lesson_date_ts),
            captured_at=captured_at,
        )
        if snapshot_ref:
            return snapshot_ref
        return self.image_ref

    def _crop_face_snapshot(
        self,
        frame: np.ndarray,
        bbox: tuple[int, int, int, int] | None,
    ) -> np.ndarray | None:
        if frame.size == 0:
            return None
        if bbox is None:
            return frame.copy()

        frame_height, frame_width = frame.shape[:2]
        x, y, width, height = bbox
        pad_x = int(max(2, width * self.snapshot_bbox_padding))
        pad_y = int(max(2, height * self.snapshot_bbox_padding))
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(frame_width, x + width + pad_x)
        y2 = min(frame_height, y + height + pad_y)
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return frame.copy()
        return crop

    def _resize_snapshot(self, image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        max_dim = max(height, width)
        if max_dim <= self.snapshot_max_side:
            return image

        scale = self.snapshot_max_side / max_dim
        resized_width = max(1, int(width * scale))
        resized_height = max(1, int(height * scale))
        return cv2.resize(
            image,
            (resized_width, resized_height),
            interpolation=cv2.INTER_AREA,
        )
