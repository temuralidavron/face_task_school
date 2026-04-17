from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time as datetime_time, timedelta

from django.conf import settings
from django.db.models import Q

from legacy_data.models import AiAttendanceFinal, AuditoriumCamera, Schedule, Student
from legacy_data.timezone_utils import (
    format_local_timestamp,
    now_in_app_timezone,
    timestamp_to_local_datetime,
    today_in_app_timezone,
)


@dataclass(frozen=True)
class AttendanceDashboardSummary:
    total_events: int
    present_events: int
    late_events: int
    review_events: int
    lesson_count: int
    active_group_count: int

    def as_dict(self) -> dict[str, int]:
        return {
            "total_events": self.total_events,
            "present_events": self.present_events,
            "late_events": self.late_events,
            "review_events": self.review_events,
            "lesson_count": self.lesson_count,
            "active_group_count": self.active_group_count,
        }


@dataclass(frozen=True)
class AttendanceDashboardEvent:
    id: int
    image_base64: str
    full_name: str
    group_name: str
    pinfl: str
    room: str
    lesson_number: str
    lesson_start_time: str
    lesson_end_time: str
    similarity_percent: float
    status: str
    source: str
    timestamp: str


@dataclass(frozen=True)
class AttendanceDashboardMarkedStudent:
    full_name: str
    pinfl: str
    status: str
    timestamp: str


@dataclass(frozen=True)
class AttendanceDashboardLessonCard:
    schedule_id: int
    group: str
    subject: str
    auditorium: str
    employee: str
    lesson_number: str
    lesson_time: str
    expected_count: int
    official_count: int
    review_count: int
    marked_count: int
    missing_count: int
    status: str
    status_class: str
    last_event_at: str
    marked_students: list[dict[str, str]]


@dataclass(frozen=True)
class AttendanceDashboardLessonSection:
    lesson_number: str
    lesson_time: str
    cards: list[dict[str, object]]


class AttendanceDashboardManager:
    @staticmethod
    def build_context(limit: int = 200, selected_day: str = "") -> dict[str, object]:
        report_day_ts = AttendanceDashboardManager._resolve_report_day_timestamp(
            selected_day
        )
        template_day_ts = AttendanceDashboardManager._resolve_current_weekday_template_day(
            timestamp_to_local_datetime(report_day_ts).weekday()
        )
        camera_auditorium_map = AttendanceDashboardManager._camera_auditorium_name_map()
        daily_queryset = (
            AttendanceDashboardManager._daily_ai_attendance_queryset(report_day_ts)
            .select_related(
                "student",
                "student__group",
                "schedule",
                "schedule__group",
                "schedule__subject",
                "schedule__employee",
                "schedule__auditorium",
            )
        )
        lesson_cards = AttendanceDashboardManager._build_lesson_cards(
            template_day_ts=template_day_ts,
            report_day_ts=report_day_ts,
            daily_queryset=daily_queryset,
        )
        summary = AttendanceDashboardManager._build_summary(
            daily_queryset=daily_queryset,
            lesson_count=len(lesson_cards),
        )
        daily_rows = AttendanceDashboardManager._build_daily_rows(
            daily_queryset=daily_queryset,
            limit=limit,
            camera_auditorium_map=camera_auditorium_map,
        )
        live_status = AttendanceDashboardManager._build_live_status(
            report_day_ts=report_day_ts,
            daily_queryset=daily_queryset,
        )

        return {
            **summary.as_dict(),
            "report_day_label": AttendanceDashboardManager._format_lesson_day_label(
                report_day_ts
            ),
            "report_day_short_label": AttendanceDashboardManager._format_short_day_label(
                report_day_ts
            ),
            "template_day_label": (
                AttendanceDashboardManager._format_lesson_day_label(template_day_ts)
                if template_day_ts is not None
                else ""
            ),
            "selected_day_value": AttendanceDashboardManager._format_short_day_label(
                report_day_ts
            ),
            "today_day_value": AttendanceDashboardManager._format_date_value(
                AttendanceDashboardManager._local_today()
            ),
            "yesterday_day_value": AttendanceDashboardManager._format_date_value(
                AttendanceDashboardManager._local_today() - timedelta(days=1)
            ),
            "is_today_selected": (
                report_day_ts == AttendanceDashboardManager._current_day_timestamp()
            ),
            "is_yesterday_selected": (
                report_day_ts
                == AttendanceDashboardManager._day_timestamp_from_date(
                    AttendanceDashboardManager._local_today() - timedelta(days=1)
                )
            ),
            "report_scope_label": AttendanceDashboardManager._resolve_report_scope_label(
                report_day_ts
            ),
            "current_time_label": now_in_app_timezone().strftime("%H:%M:%S"),
            "daily_row_count": len(daily_rows),
            "live_status_label": live_status["label"],
            "live_status_detail": live_status["detail"],
            "live_recent_count": live_status["recent_count"],
            "latest_event_at": live_status["latest_event_at"],
            "lesson_sections": [
                section.__dict__
                for section in AttendanceDashboardManager._group_lesson_cards(
                    lesson_cards
                )
            ],
            "daily_rows": [row.__dict__ for row in daily_rows],
        }

    @staticmethod
    def _build_summary(
        daily_queryset,
        lesson_count: int,
    ) -> AttendanceDashboardSummary:
        daily_events = list(daily_queryset)
        active_group_ids = {
            int(event.schedule.group_id)
            for event in daily_events
            if event.schedule_id
            and event.schedule
            and event.schedule.group_id is not None
            and event.status in {"present", "late", "review", "late_review"}
        }
        return AttendanceDashboardSummary(
            total_events=len(daily_events),
            present_events=sum(1 for event in daily_events if event.status == "present"),
            late_events=sum(1 for event in daily_events if event.status == "late"),
            review_events=sum(
                1
                for event in daily_events
                if event.status in {"review", "late_review"}
            ),
            lesson_count=lesson_count,
            active_group_count=len(active_group_ids),
        )

    @staticmethod
    def _build_lesson_cards(
        template_day_ts: int | None,
        report_day_ts: int,
        daily_queryset,
    ) -> list[AttendanceDashboardLessonCard]:
        if template_day_ts is None:
            return []

        schedules = list(
            Schedule.objects.select_related("group", "subject", "employee", "auditorium")
            .filter(lesson_date=template_day_ts)
        )
        if not schedules:
            return []

        schedules.sort(key=AttendanceDashboardManager._schedule_sort_key)
        schedule_ids = [int(schedule.id) for schedule in schedules]
        group_counts = Counter(
            Student.objects.filter(group_id__in=[schedule.group_id for schedule in schedules if schedule.group_id])
            .values_list("group_id", flat=True)
        )

        event_rows = [
            event
            for event in daily_queryset
            if int(event.schedule_id) in schedule_ids
        ]
        latest_event_by_schedule_student: dict[tuple[int, int], AiAttendanceFinal] = {}
        last_event_ts_by_schedule: dict[int, int] = {}

        for event in sorted(
            event_rows,
            key=lambda row: (
                int(row.timestamp or 0),
                int(row.id),
            ),
            reverse=True,
        ):
            schedule_id = int(event.schedule_id)
            event_ts = int(event.timestamp or 0)
            last_event_ts_by_schedule[schedule_id] = max(
                event_ts,
                last_event_ts_by_schedule.get(schedule_id, 0),
            )
            if event.student_id is None:
                continue
            key = (schedule_id, int(event.student_id))
            latest_event_by_schedule_student.setdefault(key, event)

        current_minutes = AttendanceDashboardManager._current_minutes()
        active_window_after = int(
            getattr(settings, "FACE_ATTENDANCE_ACTIVE_WINDOW_AFTER_MINUTES", 10)
        )
        cards: list[AttendanceDashboardLessonCard] = []

        for schedule in schedules:
            schedule_id = int(schedule.id)
            lesson_pair = schedule.lesson_pair or {}
            expected_count = group_counts.get(int(schedule.group_id or 0), 0)
            schedule_events = [
                event
                for (event_schedule_id, _), event in latest_event_by_schedule_student.items()
                if event_schedule_id == schedule_id
            ]
            marked_students = [
                AttendanceDashboardMarkedStudent(
                    full_name=event.student.full_name if event.student else "",
                    pinfl=event.student.student_id_number if event.student else "",
                    status=event.status or "",
                    timestamp=AttendanceDashboardManager._format_timestamp(event.timestamp),
                )
                for event in sorted(
                    schedule_events,
                    key=lambda row: (
                        row.student.full_name if row.student and row.student.full_name else "",
                        int(row.id),
                    ),
                )
            ]
            official_count = sum(
                1
                for row in marked_students
                if row.status in {"present", "late"}
            )
            review_count = sum(
                1
                for row in marked_students
                if row.status in {"review", "late_review"}
            )
            marked_count = len(marked_students)
            lesson_status = AttendanceDashboardManager._resolve_lesson_card_status(
                lesson_pair=lesson_pair,
                current_minutes=current_minutes,
                expected_count=expected_count,
                marked_count=marked_count,
                active_window_after=active_window_after,
            )
            cards.append(
                AttendanceDashboardLessonCard(
                    schedule_id=schedule_id,
                    group=schedule.group.name if schedule.group else "",
                    subject=(
                        schedule.subject.name
                        if schedule.subject and schedule.subject.name
                        else "Fan kiritilmagan"
                    ),
                    auditorium=schedule.auditorium.name if schedule.auditorium else "",
                    employee=(
                        schedule.employee.full_name
                        if schedule.employee and schedule.employee.full_name
                        else "O'qituvchi kiritilmagan"
                    ),
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_time=AttendanceDashboardManager._format_lesson_time(lesson_pair),
                    expected_count=expected_count,
                    official_count=official_count,
                    review_count=review_count,
                    marked_count=marked_count,
                    missing_count=max(0, expected_count - marked_count),
                    status=lesson_status,
                    status_class=AttendanceDashboardManager._lesson_status_class(
                        lesson_status
                    ),
                    last_event_at=AttendanceDashboardManager._format_timestamp(
                        last_event_ts_by_schedule.get(schedule_id)
                    ),
                    marked_students=[row.__dict__ for row in marked_students],
                )
            )

        return cards

    @staticmethod
    def _group_lesson_cards(
        cards: list[AttendanceDashboardLessonCard],
    ) -> list[AttendanceDashboardLessonSection]:
        section_cards: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
        order: list[tuple[str, str]] = []

        for card in cards:
            key = (card.lesson_number, card.lesson_time)
            if key not in section_cards:
                order.append(key)
            section_cards[key].append(card.__dict__)

        return [
            AttendanceDashboardLessonSection(
                lesson_number=lesson_number,
                lesson_time=lesson_time,
                cards=section_cards[(lesson_number, lesson_time)],
            )
            for lesson_number, lesson_time in order
        ]

    @staticmethod
    def _build_daily_rows(
        daily_queryset,
        limit: int,
        camera_auditorium_map: dict[int, str],
    ) -> list[AttendanceDashboardEvent]:
        rows: list[AttendanceDashboardEvent] = []
        for event in daily_queryset.order_by("-timestamp", "-id")[:limit]:
            lesson_pair = event.schedule.lesson_pair if event.schedule else {}
            rows.append(
                AttendanceDashboardEvent(
                    id=int(event.id),
                    image_base64=event.image_base64 or "",
                    full_name=event.student.full_name if event.student else "",
                    group_name=(
                        event.student.group.name
                        if event.student and event.student.group
                        else ""
                    ),
                    pinfl=event.student.student_id_number if event.student else "",
                    room=AttendanceDashboardManager._resolve_auditorium_label(
                        event,
                        camera_auditorium_map,
                    ),
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_start_time=str(lesson_pair.get("start_time", "") or ""),
                    lesson_end_time=str(lesson_pair.get("end_time", "") or ""),
                    similarity_percent=round((event.similarity or 0.0) * 100, 1),
                    status=event.status or "",
                    source=event.source or "",
                    timestamp=AttendanceDashboardManager._format_timestamp(event.timestamp),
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
    def _camera_auditorium_name_map() -> dict[int, str]:
        return {
            int(mapping.camera_id): (mapping.auditorium.name if mapping.auditorium else "")
            for mapping in AuditoriumCamera.objects.select_related("auditorium")
        }

    @staticmethod
    def _resolve_current_weekday_template_day(weekday: int) -> int | None:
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

        matching_dates = [
            int(lesson_date)
            for lesson_date in lesson_dates
            if timestamp_to_local_datetime(int(lesson_date)).weekday() == weekday
        ]
        if not matching_dates:
            return None
        return max(matching_dates)

    @staticmethod
    def _resolve_auditorium_label(
        event: AiAttendanceFinal,
        camera_auditorium_map: dict[int, str],
    ) -> str:
        if event.camera_id is not None:
            mapped_name = camera_auditorium_map.get(int(event.camera_id), "")
            if mapped_name:
                return mapped_name
        if event.schedule and event.schedule.auditorium and event.schedule.auditorium.name:
            return event.schedule.auditorium.name
        return "Aniqlanmagan"

    @staticmethod
    def _resolve_lesson_card_status(
        lesson_pair: dict,
        current_minutes: int,
        expected_count: int,
        marked_count: int,
        active_window_after: int,
    ) -> str:
        if expected_count <= 0:
            return "Guruh yo'q"
        if marked_count >= expected_count and expected_count > 0:
            return "To'liq"

        start_minutes = AttendanceDashboardManager._time_to_minutes(
            lesson_pair.get("start_time")
        )
        end_minutes = AttendanceDashboardManager._time_to_minutes(lesson_pair.get("end_time"))
        if start_minutes is None:
            return "Schedule noaniq"
        if end_minutes is None:
            end_minutes = start_minutes

        if current_minutes < start_minutes:
            return "Kutilmoqda"
        if marked_count > 0 and current_minutes <= end_minutes + active_window_after:
            return "Jarayonda"
        if marked_count > 0:
            return "Qisman"
        return "Yozuv yo'q"

    @staticmethod
    def _lesson_status_class(status: str) -> str:
        if status == "To'liq":
            return "present"
        if status in {"Jarayonda", "Qisman"}:
            return "late"
        return "review"

    @staticmethod
    def _schedule_sort_key(schedule: Schedule) -> tuple[int, int, str, int]:
        lesson_pair = schedule.lesson_pair or {}
        lesson_number_raw = str(lesson_pair.get("lesson_number", "") or "").strip()
        try:
            lesson_number = int(lesson_number_raw)
        except ValueError:
            lesson_number = 999

        start_minutes = AttendanceDashboardManager._time_to_minutes(
            lesson_pair.get("start_time")
        )
        return (
            lesson_number,
            start_minutes if start_minutes is not None else 9999,
            schedule.group.name if schedule.group else "",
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
        day = timestamp_to_local_datetime(lesson_date_ts)
        weekday_labels = {
            0: "Dushanba",
            1: "Seshanba",
            2: "Chorshanba",
            3: "Payshanba",
            4: "Juma",
            5: "Shanba",
            6: "Yakshanba",
        }
        return f"{day.strftime('%Y-%m-%d')} · {weekday_labels.get(day.weekday(), '')}"

    @staticmethod
    def _format_short_day_label(lesson_date_ts: int) -> str:
        return timestamp_to_local_datetime(lesson_date_ts).strftime("%Y-%m-%d")

    @staticmethod
    def _resolve_report_day_timestamp(selected_day: str) -> int:
        parsed_day = AttendanceDashboardManager._parse_date_value(selected_day)
        if parsed_day is None:
            return AttendanceDashboardManager._current_day_timestamp()
        return AttendanceDashboardManager._day_timestamp_from_date(parsed_day)

    @staticmethod
    def _parse_date_value(raw_value: str | None) -> date | None:
        if raw_value is None:
            return None
        raw_value = raw_value.strip()
        if not raw_value:
            return None
        try:
            return date.fromisoformat(raw_value)
        except ValueError:
            return None

    @staticmethod
    def _format_date_value(day: date) -> str:
        return day.isoformat()

    @staticmethod
    def _resolve_report_scope_label(report_day_ts: int) -> str:
        if report_day_ts == AttendanceDashboardManager._current_day_timestamp():
            return "Bugungi Sana"
        if report_day_ts == AttendanceDashboardManager._day_timestamp_from_date(
            AttendanceDashboardManager._local_today() - timedelta(days=1)
        ):
            return "Kechagi Sana"
        return "Tanlangan Sana"

    @staticmethod
    def _format_timestamp(timestamp: int | None) -> str:
        return format_local_timestamp(timestamp)

    @staticmethod
    def _build_live_status(report_day_ts: int, daily_queryset) -> dict[str, object]:
        latest_event = daily_queryset.order_by("-timestamp", "-id").first()
        latest_event_at = AttendanceDashboardManager._format_timestamp(
            latest_event.timestamp if latest_event else None
        )
        if report_day_ts != AttendanceDashboardManager._current_day_timestamp():
            return {
                "label": "Arxiv",
                "detail": "Tanlangan kun ko'rilmoqda, live holat faqat bugun uchun hisoblanadi.",
                "recent_count": 0,
                "latest_event_at": latest_event_at,
            }

        now_ts = int(now_in_app_timezone().timestamp())
        recent_count_60s = daily_queryset.filter(timestamp__gte=now_ts - 60).count()
        recent_count_10m = daily_queryset.filter(timestamp__gte=now_ts - 600).count()
        if recent_count_60s > 0:
            return {
                "label": "Faol",
                "detail": f"So'nggi 60 soniyada {recent_count_60s} ta event yozildi.",
                "recent_count": recent_count_60s,
                "latest_event_at": latest_event_at,
            }
        if recent_count_10m > 0:
            return {
                "label": "Jarayonda",
                "detail": (
                    "Hozircha oxirgi 60 soniyada yozuv yo'q, "
                    f"lekin so'nggi 10 daqiqada {recent_count_10m} ta event bor."
                ),
                "recent_count": recent_count_10m,
                "latest_event_at": latest_event_at,
            }
        if latest_event is not None:
            return {
                "label": "Tanaffus",
                "detail": "Bugungi yozuvlar bor, lekin oxirgi 10 daqiqada yangi event kelmadi.",
                "recent_count": 0,
                "latest_event_at": latest_event_at,
            }
        return {
            "label": "Yozuv yo'q",
            "detail": "Bugun hali attendance event yozilmadi.",
            "recent_count": 0,
            "latest_event_at": "",
        }

    @staticmethod
    def _current_day_timestamp() -> int:
        return AttendanceDashboardManager._day_timestamp_from_date(
            AttendanceDashboardManager._local_today()
        )

    @staticmethod
    def _local_today() -> date:
        return today_in_app_timezone()

    @staticmethod
    def _day_timestamp_from_date(day: date) -> int:
        return int(
            datetime.combine(
                day,
                datetime_time.min,
                tzinfo=UTC,
            ).timestamp()
        )

    @staticmethod
    def _current_minutes() -> int:
        now_local = now_in_app_timezone()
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
