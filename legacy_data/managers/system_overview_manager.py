from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, time as datetime_time

from django.conf import settings
from django.db.models import Q

from legacy_data.models import (
    AiAttendanceFinal,
    AuditoriumCamera,
    Camera,
    FaceData,
    Schedule,
    Student,
    StudentGroup,
)


@dataclass(frozen=True)
class GroupOverviewRow:
    id: int
    name: str
    student_count: int
    arcface_ready_count: int
    legacy_embedding_count: int
    weekly_lesson_count: int
    auditorium_names: str


@dataclass(frozen=True)
class GroupFilterChoice:
    id: int
    name: str
    student_count: int


@dataclass(frozen=True)
class CameraOverviewRow:
    camera_name: str
    auditorium_name: str
    group_names: str
    weekly_lesson_count: int


@dataclass(frozen=True)
class ScheduleOverviewRow:
    lesson_day: str
    lesson_number: str
    lesson_time: str
    group_name: str
    auditorium_name: str
    subject_name: str
    employee_name: str


@dataclass(frozen=True)
class SelectedGroupSummary:
    id: int
    name: str
    tutor_name: str
    department_name: str
    student_count: int
    arcface_ready_count: int
    legacy_embedding_count: int
    weekly_lesson_count: int
    auditorium_names: str


@dataclass(frozen=True)
class GroupStudentRow:
    full_name: str
    pinfl: str
    arcface_ready: bool
    legacy_ready: bool
    image_count: int


@dataclass(frozen=True)
class GroupLessonRow:
    lesson_day: str
    lesson_number: str
    lesson_time: str
    auditorium_name: str
    subject_name: str
    employee_name: str


@dataclass(frozen=True)
class GroupAttendanceSummaryRow:
    lesson_number: str
    lesson_time: str
    auditorium_name: str
    subject_name: str
    employee_name: str
    present_count: int
    expected_count: int
    missing_count: int
    status: str
    matched_students: str
    last_event_at: str


@dataclass(frozen=True)
class GroupRecentEventRow:
    id: int
    image_base64: str
    student_name: str
    pinfl: str
    lesson_number: str
    lesson_time: str
    auditorium_name: str
    similarity_percent: float
    status: str
    source: str
    timestamp: str


class SystemOverviewManager:
    @staticmethod
    def build_context(selected_group_id: str | None = None) -> dict[str, object]:
        group_rows = SystemOverviewManager._build_group_rows()
        group_filters = [
            GroupFilterChoice(
                id=row.id,
                name=row.name,
                student_count=row.student_count,
            )
            for row in group_rows
        ]
        camera_rows = SystemOverviewManager._build_camera_rows()
        schedule_rows = SystemOverviewManager._build_schedule_rows_for_current_weekday()

        total_students = Student.objects.count()
        arcface_ready_students = SystemOverviewManager._student_ids_with_embeddings(
            "arcface_embedding"
        )
        legacy_embedding_students = SystemOverviewManager._student_ids_with_embeddings(
            "embedding"
        )
        available_schedule_days = sorted(
            set(
                Schedule.objects.exclude(lesson_date__isnull=True).values_list(
                    "lesson_date",
                    flat=True,
                )
            )
        )
        current_day_ts = SystemOverviewManager._current_day_timestamp()
        current_weekday_template_day = (
            SystemOverviewManager._resolve_current_weekday_template_day()
        )
        resolved_group_id = SystemOverviewManager._resolve_selected_group_id(
            selected_group_id=selected_group_id,
            group_filters=group_filters,
        )

        return {
            "metrics": {
                "total_groups": StudentGroup.objects.count(),
                "total_students": total_students,
                "arcface_ready_students": len(arcface_ready_students),
                "students_missing_arcface": max(
                    0,
                    total_students - len(arcface_ready_students),
                ),
                "legacy_embedding_students": len(legacy_embedding_students),
                "total_cameras": Camera.objects.count(),
                "weekly_schedule_rows": Schedule.objects.count(),
                "ai_event_count": AiAttendanceFinal.objects.count(),
            },
            "group_rows": [row.__dict__ for row in group_rows],
            "group_filters": [row.__dict__ for row in group_filters],
            "selected_group_id": resolved_group_id,
            "selected_group": SystemOverviewManager._build_selected_group_summary(
                group_rows=group_rows,
                selected_group_id=resolved_group_id,
            ),
            "selected_group_students": [
                row.__dict__
                for row in SystemOverviewManager._build_selected_group_student_rows(
                    resolved_group_id
                )
            ],
            "selected_group_schedule": [
                row.__dict__
                for row in SystemOverviewManager._build_selected_group_schedule_rows(
                    resolved_group_id,
                    current_weekday_template_day,
                )
            ],
            "selected_group_attendance": [
                row.__dict__
                for row in SystemOverviewManager._build_selected_group_attendance_rows(
                    resolved_group_id,
                    current_weekday_template_day,
                    current_day_ts,
                )
            ],
            "selected_group_recent_events": [
                row.__dict__
                for row in SystemOverviewManager._build_selected_group_recent_events(
                    resolved_group_id,
                    current_day_ts,
                )
            ],
            "camera_rows": [row.__dict__ for row in camera_rows],
            "schedule_rows": [row.__dict__ for row in schedule_rows],
            "available_schedule_days": [
                SystemOverviewManager._format_lesson_day_label(int(lesson_date))
                for lesson_date in available_schedule_days
            ],
            "report_date": datetime.fromtimestamp(current_day_ts, UTC).strftime(
                "%Y-%m-%d"
            ),
            "report_weekday": datetime.fromtimestamp(current_day_ts, UTC).strftime(
                "%A"
            ),
            "template_schedule_day": (
                SystemOverviewManager._format_lesson_day_label(
                    current_weekday_template_day
                )
                if current_weekday_template_day is not None
                else ""
            ),
        }

    @staticmethod
    def _build_group_rows() -> list[GroupOverviewRow]:
        student_counts = Counter(
            Student.objects.exclude(group_id__isnull=True).values_list("group_id", flat=True)
        )
        arcface_pairs = set(
            FaceData.objects.exclude(student_id__isnull=True)
            .exclude(arcface_embedding__isnull=True)
            .values_list("student_id", "student__group_id")
        )
        legacy_pairs = set(
            FaceData.objects.exclude(student_id__isnull=True)
            .exclude(embedding__isnull=True)
            .values_list("student_id", "student__group_id")
        )
        schedule_rows = list(
            Schedule.objects.select_related("group", "auditorium")
            .exclude(group_id__isnull=True)
            .exclude(auditorium_id__isnull=True)
        )
        schedule_count_by_group = Counter()
        auditorium_names_by_group: dict[int, set[str]] = defaultdict(set)
        for schedule in schedule_rows:
            if schedule.group_id is None:
                continue
            group_id = int(schedule.group_id)
            schedule_count_by_group[group_id] += 1
            if schedule.auditorium and schedule.auditorium.name:
                auditorium_names_by_group[group_id].add(schedule.auditorium.name)

        arcface_ready_by_group: Counter[int] = Counter()
        for _, group_id in arcface_pairs:
            if group_id is not None:
                arcface_ready_by_group[int(group_id)] += 1

        legacy_ready_by_group: Counter[int] = Counter()
        for _, group_id in legacy_pairs:
            if group_id is not None:
                legacy_ready_by_group[int(group_id)] += 1

        rows: list[GroupOverviewRow] = []
        for group in StudentGroup.objects.all().order_by("name", "id"):
            group_id = int(group.id)
            rows.append(
                GroupOverviewRow(
                    id=group_id,
                    name=group.name or f"Guruh #{group.id}",
                    student_count=student_counts[group_id],
                    arcface_ready_count=arcface_ready_by_group[group_id],
                    legacy_embedding_count=legacy_ready_by_group[group_id],
                    weekly_lesson_count=schedule_count_by_group[group_id],
                    auditorium_names=", ".join(
                        sorted(auditorium_names_by_group[group_id])
                    ),
                )
            )
        return rows

    @staticmethod
    def _build_camera_rows() -> list[CameraOverviewRow]:
        schedule_rows = list(
            Schedule.objects.select_related("group", "auditorium")
            .exclude(auditorium_id__isnull=True)
            .exclude(group_id__isnull=True)
        )
        group_names_by_auditorium: dict[int, set[str]] = defaultdict(set)
        lesson_counts_by_auditorium: Counter[int] = Counter()
        for schedule in schedule_rows:
            if schedule.auditorium_id is None:
                continue
            auditorium_id = int(schedule.auditorium_id)
            lesson_counts_by_auditorium[auditorium_id] += 1
            if schedule.group and schedule.group.name:
                group_names_by_auditorium[auditorium_id].add(schedule.group.name)

        rows: list[CameraOverviewRow] = []
        for mapping in AuditoriumCamera.objects.select_related(
            "camera",
            "auditorium",
        ).order_by("camera__name", "auditorium__name"):
            auditorium_id = int(mapping.auditorium_id)
            rows.append(
                CameraOverviewRow(
                    camera_name=mapping.camera.name,
                    auditorium_name=mapping.auditorium.name if mapping.auditorium else "",
                    group_names=", ".join(
                        sorted(group_names_by_auditorium[auditorium_id])
                    ),
                    weekly_lesson_count=lesson_counts_by_auditorium[auditorium_id],
                )
            )
        return rows

    @staticmethod
    def _build_schedule_rows_for_current_weekday() -> list[ScheduleOverviewRow]:
        template_day = SystemOverviewManager._resolve_current_weekday_template_day()
        if template_day is None:
            return []

        schedules = list(
            Schedule.objects.select_related("group", "auditorium", "subject", "employee")
            .filter(lesson_date=template_day)
        )
        schedules.sort(key=SystemOverviewManager._schedule_sort_key)

        rows: list[ScheduleOverviewRow] = []
        for schedule in schedules:
            lesson_pair = schedule.lesson_pair or {}
            rows.append(
                ScheduleOverviewRow(
                    lesson_day=datetime.fromtimestamp(template_day, UTC).strftime(
                        "%A"
                    ),
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_time=SystemOverviewManager._format_lesson_time(lesson_pair),
                    group_name=schedule.group.name if schedule.group else "",
                    auditorium_name=schedule.auditorium.name if schedule.auditorium else "",
                    subject_name=schedule.subject.name if schedule.subject else "",
                    employee_name=schedule.employee.full_name if schedule.employee else "",
                )
            )
        return rows

    @staticmethod
    def _resolve_selected_group_id(
        selected_group_id: str | None,
        group_filters: list[GroupFilterChoice],
    ) -> int | None:
        if selected_group_id and selected_group_id.isdigit():
            candidate = int(selected_group_id)
            if any(row.id == candidate for row in group_filters):
                return candidate

        for row in group_filters:
            if row.student_count > 0:
                return row.id
        if group_filters:
            return group_filters[0].id
        return None

    @staticmethod
    def _build_selected_group_summary(
        group_rows: list[GroupOverviewRow],
        selected_group_id: int | None,
    ) -> dict[str, object] | None:
        if selected_group_id is None:
            return None

        group = (
            StudentGroup.objects.select_related("tutor", "department")
            .filter(id=selected_group_id)
            .first()
        )
        if group is None:
            return None

        group_row = next(
            (row for row in group_rows if row.id == selected_group_id),
            None,
        )
        if group_row is None:
            return None

        summary = SelectedGroupSummary(
            id=selected_group_id,
            name=group_row.name,
            tutor_name=group.tutor.full_name if group.tutor else "",
            department_name=group.department.name if group.department else "",
            student_count=group_row.student_count,
            arcface_ready_count=group_row.arcface_ready_count,
            legacy_embedding_count=group_row.legacy_embedding_count,
            weekly_lesson_count=group_row.weekly_lesson_count,
            auditorium_names=group_row.auditorium_names,
        )
        return summary.__dict__

    @staticmethod
    def _build_selected_group_student_rows(
        selected_group_id: int | None,
    ) -> list[GroupStudentRow]:
        if selected_group_id is None:
            return []

        face_rows = FaceData.objects.filter(student__group_id=selected_group_id).exclude(
            student_id__isnull=True
        )
        image_count_by_student = Counter(face_rows.values_list("student_id", flat=True))
        arcface_ready = set(
            face_rows.exclude(arcface_embedding__isnull=True).values_list(
                "student_id",
                flat=True,
            )
        )
        legacy_ready = set(
            face_rows.exclude(embedding__isnull=True).values_list(
                "student_id",
                flat=True,
            )
        )

        rows: list[GroupStudentRow] = []
        students = Student.objects.filter(group_id=selected_group_id).order_by(
            "full_name",
            "id",
        )
        for student in students:
            rows.append(
                GroupStudentRow(
                    full_name=student.full_name or "",
                    pinfl=student.student_id_number or "",
                    arcface_ready=int(student.id) in arcface_ready,
                    legacy_ready=int(student.id) in legacy_ready,
                    image_count=image_count_by_student[int(student.id)],
                )
            )
        return rows

    @staticmethod
    def _build_selected_group_schedule_rows(
        selected_group_id: int | None,
        template_day: int | None,
    ) -> list[GroupLessonRow]:
        if selected_group_id is None or template_day is None:
            return []

        schedules = list(
            Schedule.objects.select_related("auditorium", "subject", "employee")
            .filter(group_id=selected_group_id, lesson_date=template_day)
        )
        schedules.sort(key=SystemOverviewManager._schedule_sort_key)

        rows: list[GroupLessonRow] = []
        for schedule in schedules:
            lesson_pair = schedule.lesson_pair or {}
            rows.append(
                GroupLessonRow(
                    lesson_day=datetime.fromtimestamp(template_day, UTC).strftime(
                        "%A"
                    ),
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_time=SystemOverviewManager._format_lesson_time(lesson_pair),
                    auditorium_name=schedule.auditorium.name if schedule.auditorium else "",
                    subject_name=schedule.subject.name if schedule.subject else "",
                    employee_name=schedule.employee.full_name if schedule.employee else "",
                )
            )
        return rows

    @staticmethod
    def _build_selected_group_attendance_rows(
        selected_group_id: int | None,
        template_day: int | None,
        report_day_ts: int,
    ) -> list[GroupAttendanceSummaryRow]:
        if selected_group_id is None or template_day is None:
            return []

        schedules = list(
            Schedule.objects.select_related("auditorium", "subject", "employee")
            .filter(group_id=selected_group_id, lesson_date=template_day)
        )
        if not schedules:
            return []

        schedules.sort(key=SystemOverviewManager._schedule_sort_key)
        schedule_ids = [int(schedule.id) for schedule in schedules]
        expected_count = Student.objects.filter(group_id=selected_group_id).count()
        event_rows = (
            SystemOverviewManager._daily_ai_attendance_queryset(report_day_ts)
            .filter(schedule_id__in=schedule_ids)
            .select_related("student")
            .order_by("timestamp", "id")
        )

        present_student_ids_by_schedule: dict[int, set[int]] = defaultdict(set)
        matched_students_by_schedule: dict[int, list[str]] = defaultdict(list)
        last_event_ts_by_schedule: dict[int, int] = {}

        for event in event_rows:
            schedule_id = int(event.schedule_id)
            event_ts = int(event.timestamp or 0)
            last_event_ts_by_schedule[schedule_id] = max(
                last_event_ts_by_schedule.get(schedule_id, 0),
                event_ts,
            )
            if event.status not in {"present", "late"}:
                continue
            if event.student_id is None:
                continue
            student_id = int(event.student_id)
            if student_id in present_student_ids_by_schedule[schedule_id]:
                continue
            present_student_ids_by_schedule[schedule_id].add(student_id)
            if event.student and event.student.full_name:
                matched_students_by_schedule[schedule_id].append(event.student.full_name)

        rows: list[GroupAttendanceSummaryRow] = []
        current_minutes = SystemOverviewManager._current_minutes()
        active_window_after = int(
            getattr(settings, "FACE_ATTENDANCE_ACTIVE_WINDOW_AFTER_MINUTES", 10)
        )

        for schedule in schedules:
            schedule_id = int(schedule.id)
            lesson_pair = schedule.lesson_pair or {}
            present_count = len(present_student_ids_by_schedule[schedule_id])
            missing_count = max(0, expected_count - present_count)
            status = SystemOverviewManager._resolve_attendance_status(
                lesson_pair=lesson_pair,
                current_minutes=current_minutes,
                expected_count=expected_count,
                present_count=present_count,
                active_window_after=active_window_after,
            )
            matched_students = ", ".join(matched_students_by_schedule[schedule_id][:6])
            rows.append(
                GroupAttendanceSummaryRow(
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_time=SystemOverviewManager._format_lesson_time(lesson_pair),
                    auditorium_name=schedule.auditorium.name if schedule.auditorium else "",
                    subject_name=schedule.subject.name if schedule.subject else "",
                    employee_name=schedule.employee.full_name if schedule.employee else "",
                    present_count=present_count,
                    expected_count=expected_count,
                    missing_count=missing_count,
                    status=status,
                    matched_students=matched_students or "-",
                    last_event_at=SystemOverviewManager._format_timestamp(
                        last_event_ts_by_schedule.get(schedule_id)
                    ),
                )
            )
        return rows

    @staticmethod
    def _build_selected_group_recent_events(
        selected_group_id: int | None,
        report_day_ts: int,
    ) -> list[GroupRecentEventRow]:
        if selected_group_id is None:
            return []

        queryset = (
            SystemOverviewManager._daily_ai_attendance_queryset(report_day_ts)
            .filter(student__group_id=selected_group_id)
            .select_related("student", "schedule", "schedule__auditorium")
            .order_by("-timestamp", "-id")[:12]
        )
        camera_auditorium_map = SystemOverviewManager._camera_auditorium_name_map()

        rows: list[GroupRecentEventRow] = []
        for event in queryset:
            lesson_pair = event.schedule.lesson_pair if event.schedule else {}
            rows.append(
                GroupRecentEventRow(
                    id=int(event.id),
                    image_base64=event.image_base64 or "",
                    student_name=event.student.full_name if event.student else "",
                    pinfl=event.student.student_id_number if event.student else "",
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_time=SystemOverviewManager._format_lesson_time(lesson_pair),
                    auditorium_name=SystemOverviewManager._resolve_event_auditorium_name(
                        event.camera_id,
                        event.schedule.auditorium.name
                        if event.schedule and event.schedule.auditorium
                        else "",
                        camera_auditorium_map,
                    ),
                    similarity_percent=round((event.similarity or 0.0) * 100, 1),
                    status=event.status or "",
                    source=event.source or "",
                    timestamp=SystemOverviewManager._format_timestamp(event.timestamp),
                )
            )
        return rows

    @staticmethod
    def _daily_ai_attendance_queryset(report_day_ts: int):
        day_end = report_day_ts + 86400
        return AiAttendanceFinal.objects.filter(
            Q(lesson_date=report_day_ts)
            | Q(
                lesson_date__isnull=True,
                timestamp__gte=report_day_ts,
                timestamp__lt=day_end,
            )
        )

    @staticmethod
    def _resolve_current_weekday_template_day() -> int | None:
        lesson_dates = sorted(
            set(
                Schedule.objects.exclude(lesson_date__isnull=True).values_list(
                    "lesson_date",
                    flat=True,
                )
            )
        )
        if not lesson_dates:
            return None

        current_weekday = datetime.now().weekday()
        matching_dates = [
            int(lesson_date)
            for lesson_date in lesson_dates
            if datetime.fromtimestamp(int(lesson_date), UTC).weekday() == current_weekday
        ]
        if not matching_dates:
            return None
        return max(matching_dates)

    @staticmethod
    def _camera_auditorium_name_map() -> dict[int, str]:
        return {
            int(mapping.camera_id): (mapping.auditorium.name if mapping.auditorium else "")
            for mapping in AuditoriumCamera.objects.select_related("auditorium")
        }

    @staticmethod
    def _resolve_event_auditorium_name(
        camera_id: int | None,
        scheduled_auditorium_name: str,
        camera_auditorium_map: dict[int, str],
    ) -> str:
        if camera_id is not None:
            mapped_name = camera_auditorium_map.get(int(camera_id), "")
            if mapped_name:
                return mapped_name
            return "Aniqlanmagan"
        return "Aniqlanmagan"

    @staticmethod
    def _student_ids_with_embeddings(field_name: str) -> set[int]:
        return set(
            FaceData.objects.exclude(student_id__isnull=True)
            .exclude(**{f"{field_name}__isnull": True})
            .values_list("student_id", flat=True)
        )

    @staticmethod
    def _resolve_attendance_status(
        lesson_pair: dict,
        current_minutes: int,
        expected_count: int,
        present_count: int,
        active_window_after: int,
    ) -> str:
        if expected_count <= 0:
            return "Guruh yo'q"
        if present_count >= expected_count:
            return "To'liq"

        start_minutes = SystemOverviewManager._time_to_minutes(
            lesson_pair.get("start_time")
        )
        end_minutes = SystemOverviewManager._time_to_minutes(lesson_pair.get("end_time"))
        if start_minutes is None:
            return "Schedule noaniq"
        if end_minutes is None:
            end_minutes = start_minutes

        if current_minutes < start_minutes:
            return "Kutilmoqda"
        if present_count > 0 and current_minutes <= end_minutes + active_window_after:
            return "Jarayonda"
        if present_count > 0:
            return "Qisman"
        return "Yozuv yo'q"

    @staticmethod
    def _schedule_sort_key(schedule: Schedule) -> tuple[int, int, str, int]:
        lesson_pair = schedule.lesson_pair or {}
        lesson_number_raw = str(lesson_pair.get("lesson_number", "") or "").strip()
        try:
            lesson_number = int(lesson_number_raw)
        except ValueError:
            lesson_number = 999

        start_minutes = SystemOverviewManager._time_to_minutes(
            lesson_pair.get("start_time")
        )
        return (
            lesson_number,
            start_minutes if start_minutes is not None else 9999,
            schedule.auditorium.name if schedule.auditorium else "",
            int(schedule.id),
        )

    @staticmethod
    def _format_lesson_time(lesson_pair: dict | None) -> str:
        if not lesson_pair:
            return ""
        start_time = lesson_pair.get("start_time", "") or ""
        end_time = lesson_pair.get("end_time", "") or ""
        if not start_time and not end_time:
            return ""
        return f"{start_time}-{end_time}"

    @staticmethod
    def _format_lesson_day_label(lesson_date_ts: int) -> str:
        return datetime.fromtimestamp(lesson_date_ts, UTC).strftime("%Y-%m-%d · %A")

    @staticmethod
    def _format_timestamp(timestamp: int | None) -> str:
        if not timestamp:
            return ""
        return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _current_day_timestamp() -> int:
        return int(
            datetime.combine(
                datetime.now().date(),
                datetime_time.min,
                tzinfo=UTC,
            ).timestamp()
        )

    @staticmethod
    def _current_minutes() -> int:
        now_local = datetime.now()
        return now_local.hour * 60 + now_local.minute

    @staticmethod
    def _time_to_minutes(raw_time: str | None) -> int | None:
        if not raw_time:
            return None
        try:
            hour, minute = raw_time.split(":", 1)
            return int(hour) * 60 + int(minute)
        except (TypeError, ValueError):
            return None
