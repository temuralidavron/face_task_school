from dataclasses import dataclass
from datetime import date, datetime
import json

from django.core.paginator import Paginator
from django.db.models import Model, Q
from django.http import Http404
from django.urls import reverse

from legacy_data.models import (
    AiAttendance,
    AiAttendanceEmployee,
    AiAttendanceFinal,
    Attendance,
    Auditorium,
    AuditoriumCamera,
    Building,
    Camera,
    CameraRoi,
    Classifier,
    Department,
    Employee,
    FaceData,
    LegacyUser,
    Permission,
    Reference,
    Role,
    RolePermission,
    Schedule,
    SmartCamera,
    Student,
    StudentGroup,
    Subject,
    Support,
    University,
    UserPermission,
    UserRole,
    UserRoleScope,
)
from legacy_data.services.control_panel_form_service import ControlPanelFormService
from legacy_data.timezone_utils import (
    normalize_datetime_for_app_timezone,
    now_in_app_timezone,
    timestamp_to_local_datetime,
)


@dataclass(frozen=True)
class ControlPanelTableConfig:
    slug: str
    title: str
    description: str
    model: type[Model]
    section: str
    columns: tuple[str, ...]
    search_fields: tuple[str, ...]
    order_by: tuple[str, ...]
    allow_write: bool = True


@dataclass(frozen=True)
class ControlPanelCell:
    kind: str
    value: str
    url: str = ""


@dataclass(frozen=True)
class ControlPanelRow:
    cells: tuple[ControlPanelCell, ...]
    detail_url: str = ""


@dataclass(frozen=True)
class ControlPanelTableCard:
    slug: str
    title: str
    description: str
    section: str
    count: int
    url: str


@dataclass(frozen=True)
class DashboardScheduleDayChoice:
    value: int
    label: str
    is_selected: bool


@dataclass(frozen=True)
class DashboardScheduleCalendarRow:
    lesson_number: str
    lesson_time: str
    group_name: str
    auditorium_name: str
    subject_name: str
    employee_name: str


CONTROL_PANEL_TABLES: tuple[ControlPanelTableConfig, ...] = (
    ControlPanelTableConfig(
        slug="classifier",
        title="Classifier",
        description="Reference kategoriyalari va klassifikator versiyalari.",
        model=Classifier,
        section="Lookup / Org",
        columns=("id", "hemis_id", "name", "classifier", "version", "updated_at"),
        search_fields=("name", "classifier"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="reference",
        title="Reference",
        description="Barcha lookup qiymatlar va classifier bog‘lanishlari.",
        model=Reference,
        section="Lookup / Org",
        columns=("id", "code", "name", "parent", "active", "classifier"),
        search_fields=("code", "name", "parent", "classifier__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="university",
        title="University",
        description="Universitet konfiguratsiyasi va integratsiya metadata.",
        model=University,
        section="Lookup / Org",
        columns=("id", "name", "api_url", "location", "updated_at"),
        search_fields=("name", "api_url", "location"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="building",
        title="Building",
        description="Binolar, kameralar va person statistikasi.",
        model=Building,
        section="Lookup / Org",
        columns=("id", "name", "university", "camera_count", "person_count", "is_active"),
        search_fields=("name", "university__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="department",
        title="Department",
        description="Kafedra/fakultet ierarxiyasi va reference bog‘lari.",
        model=Department,
        section="Lookup / Org",
        columns=("id", "name", "code", "parent", "locality_type", "structure_type", "active"),
        search_fields=("name", "code", "locality_type__name", "structure_type__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="auditorium",
        title="Auditorium",
        description="Xonalar, bino, sig‘im va auditoriya turi.",
        model=Auditorium,
        section="Lookup / Org",
        columns=("id", "name", "code", "building", "auditorium_type", "volume", "is_active"),
        search_fields=("name", "code", "building__name", "auditorium_type__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="employee",
        title="Employee",
        description="Xodim/o‘qituvchi profillari.",
        model=Employee,
        section="People / Academic",
        columns=("id", "full_name", "employee_id_number", "department", "faculty", "hemis_status"),
        search_fields=("full_name", "employee_id_number", "department__name", "faculty__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="group",
        title="StudentGroup",
        description="Talabalar guruhlari, tutor va department.",
        model=StudentGroup,
        section="People / Academic",
        columns=("id", "name", "department", "specialty", "tutor", "hemis_status"),
        search_fields=("name", "department__name", "specialty__name", "tutor__full_name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="student",
        title="Student",
        description="Talaba kartasi, guruh, PINFL va akademik holat.",
        model=Student,
        section="People / Academic",
        columns=("id", "full_name", "student_id_number", "group", "department", "hemis_status"),
        search_fields=("full_name", "student_id_number", "group__name", "department__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="subject",
        title="Subject",
        description="Fanlar va education/subject group reference.",
        model=Subject,
        section="People / Academic",
        columns=("id", "code", "name", "active", "education_type", "subject_group"),
        search_fields=("code", "name", "education_type__name", "subject_group__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="schedule",
        title="Schedule",
        description="Dars jadvali, xona, guruh, fan va para vaqti.",
        model=Schedule,
        section="Schedule / Attendance",
        columns=("id", "lesson_date", "lesson_pair", "group", "auditorium", "employee", "subject"),
        search_fields=("group__name", "auditorium__name", "employee__full_name", "subject__name"),
        order_by=("-lesson_date", "-id"),
    ),
    ControlPanelTableConfig(
        slug="ai-attendance",
        title="AiAttendance",
        description="AI topgan boshlang‘ich student attendance eventlari.",
        model=AiAttendance,
        section="Schedule / Attendance",
        columns=("id", "image_base64", "student", "schedule", "arrived_time", "is_late", "requested"),
        search_fields=("student__full_name", "student__student_id_number"),
        order_by=("-id",),
    ),
    ControlPanelTableConfig(
        slug="ai-attendance-employee",
        title="AiAttendanceEmployee",
        description="AI topgan xodim/o‘qituvchi attendance eventlari.",
        model=AiAttendanceEmployee,
        section="Schedule / Attendance",
        columns=("id", "employee", "schedule", "arrived_time", "lesson_date", "is_late"),
        search_fields=("employee__full_name", "employee__employee_id_number"),
        order_by=("-id",),
    ),
    ControlPanelTableConfig(
        slug="ai-attendance-final",
        title="AiAttendanceFinal",
        description="Final attendance eventlari, similarity, source va review flag.",
        model=AiAttendanceFinal,
        section="Schedule / Attendance",
        columns=(
            "id",
            "image_base64",
            "student",
            "schedule",
            "lesson_date",
            "timestamp",
            "similarity",
            "status",
            "source",
            "needs_review",
        ),
        search_fields=("student__full_name", "student__student_id_number", "status", "source"),
        order_by=("-timestamp", "-id"),
    ),
    ControlPanelTableConfig(
        slug="attendance",
        title="Attendance",
        description="Akademik attendance jadvali.",
        model=Attendance,
        section="Schedule / Attendance",
        columns=("id", "student", "schedule", "lesson_date", "absent_off", "absent_on", "updated_at"),
        search_fields=("student__full_name", "student__student_id_number"),
        order_by=("-id",),
    ),
    ControlPanelTableConfig(
        slug="face-data",
        title="FaceData",
        description="Face images va embeddings. Production recognition uchun arcface_embedding asosiy maydon.",
        model=FaceData,
        section="Face / Camera",
        columns=("id", "student", "employee", "image", "arcface_embedding", "new_embedding", "embedding"),
        search_fields=("image", "student__full_name", "student__student_id_number", "employee__full_name"),
        order_by=("-id",),
    ),
    ControlPanelTableConfig(
        slug="camera",
        title="Camera",
        description="Klassik kamera/RTSP konfiguratsiyasi.",
        model=Camera,
        section="Face / Camera",
        columns=("id", "name", "ip_address", "rtsp_url_format", "camera_number", "is_main_stream", "skud_device_id"),
        search_fields=("name", "ip_address", "camera_number", "skud_device_id"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="smart-camera",
        title="SmartCamera",
        description="Smart camera device metadata va RTSP sozlamalari.",
        model=SmartCamera,
        section="Face / Camera",
        columns=("id", "name", "device_id", "device_ip", "auditorium", "rtsp_url_format", "hearbeat"),
        search_fields=("name", "device_id", "device_ip", "auditorium__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="auditorium-camera",
        title="AuditoriumCamera",
        description="Auditorium va camera many-to-many mapping.",
        model=AuditoriumCamera,
        section="Face / Camera",
        columns=("auditorium", "camera"),
        search_fields=("auditorium__name", "camera__name"),
        order_by=("auditorium_id", "camera_id"),
        allow_write=False,
    ),
    ControlPanelTableConfig(
        slug="camera-roi",
        title="CameraRoi",
        description="Camera detection ROI sozlamalari.",
        model=CameraRoi,
        section="Face / Camera",
        columns=("id", "camera", "roi_x", "roi_y", "roi_width", "roi_height", "updated_by"),
        search_fields=("camera__name", "updated_by__username"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="user",
        title="LegacyUser",
        description="Legacy foydalanuvchilar va profile mapping.",
        model=LegacyUser,
        section="Auth / Support",
        columns=("id", "username", "email", "profile_type", "is_active", "student", "employee"),
        search_fields=("username", "email", "student__full_name", "employee__full_name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="role",
        title="Role",
        description="RBAC role katalogi.",
        model=Role,
        section="Auth / Support",
        columns=("id", "name", "color", "updated_at"),
        search_fields=("name", "color"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="permission",
        title="Permission",
        description="Granular permission katalogi.",
        model=Permission,
        section="Auth / Support",
        columns=("id", "name", "source", "description"),
        search_fields=("name", "source", "description"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="role-permission",
        title="RolePermission",
        description="Role va permission mapping.",
        model=RolePermission,
        section="Auth / Support",
        columns=("role", "permission"),
        search_fields=("role__name", "permission__name", "permission__source"),
        order_by=("role_id", "permission_id"),
        allow_write=False,
    ),
    ControlPanelTableConfig(
        slug="user-role",
        title="UserRole",
        description="User va role mapping.",
        model=UserRole,
        section="Auth / Support",
        columns=("user", "role"),
        search_fields=("user__username", "user__full_name", "role__name"),
        order_by=("user_id", "role_id"),
        allow_write=False,
    ),
    ControlPanelTableConfig(
        slug="user-permission",
        title="UserPermission",
        description="User va permission mapping.",
        model=UserPermission,
        section="Auth / Support",
        columns=("user", "permission"),
        search_fields=("user__username", "user__full_name", "permission__name"),
        order_by=("user_id", "permission_id"),
        allow_write=False,
    ),
    ControlPanelTableConfig(
        slug="user-role-scope",
        title="UserRoleScope",
        description="Role scope chegaralari: department/speciality kesimida.",
        model=UserRoleScope,
        section="Auth / Support",
        columns=("id", "user", "role", "department", "speciality"),
        search_fields=("user__username", "user__full_name", "role__name", "department__name", "speciality__name"),
        order_by=("id",),
    ),
    ControlPanelTableConfig(
        slug="support",
        title="Support",
        description="Support murojaatlari va statuslari.",
        model=Support,
        section="Auth / Support",
        columns=("id", "title", "status", "user", "description"),
        search_fields=(
            "title",
            "description",
            "user__username",
            "user__student__full_name",
            "user__employee__full_name",
        ),
        order_by=("-id",),
    ),
)

CONTROL_PANEL_TABLE_MAP = {
    table_config.slug: table_config
    for table_config in CONTROL_PANEL_TABLES
}
CONTROL_PANEL_MODEL_SLUG_MAP = {
    table_config.model: table_config.slug
    for table_config in CONTROL_PANEL_TABLES
}


class ControlPanelManager:
    @staticmethod
    def build_dashboard_context(selected_day: str = "") -> dict[str, object]:
        section_cards: dict[str, list[ControlPanelTableCard]] = {}
        total_rows = 0

        for table_config in CONTROL_PANEL_TABLES:
            count = table_config.model.objects.count()
            total_rows += count
            section_cards.setdefault(table_config.section, []).append(
                ControlPanelTableCard(
                    slug=table_config.slug,
                    title=table_config.title,
                    description=table_config.description,
                    section=table_config.section,
                    count=count,
                    url=reverse(
                        "control-panel-table-page",
                        kwargs={"table_slug": table_config.slug},
                    ),
                )
            )

        schedule_day_values = sorted(
            {
                int(lesson_date)
                for lesson_date in Schedule.objects.exclude(lesson_date__isnull=True).values_list(
                    "lesson_date",
                    flat=True,
                )
            }
        )
        resolved_schedule_day = ControlPanelManager._resolve_dashboard_schedule_day(
            selected_day=selected_day,
            schedule_day_values=schedule_day_values,
        )
        schedule_day_choices = [
            DashboardScheduleDayChoice(
                value=lesson_date,
                label=ControlPanelManager._format_schedule_day_label(lesson_date),
                is_selected=lesson_date == resolved_schedule_day,
            )
            for lesson_date in schedule_day_values
        ]

        return {
            "sidebar_sections": ControlPanelManager._build_sidebar_sections(),
            "active_table_slug": "",
            "section_cards": section_cards,
            "total_tables": len(CONTROL_PANEL_TABLES),
            "total_rows": total_rows,
            "schedule_day_choices": [row.__dict__ for row in schedule_day_choices],
            "selected_schedule_day": resolved_schedule_day,
            "selected_schedule_day_label": (
                ControlPanelManager._format_schedule_day_label(resolved_schedule_day)
                if resolved_schedule_day is not None
                else ""
            ),
            "dashboard_schedule_rows": [
                row.__dict__
                for row in ControlPanelManager._build_dashboard_schedule_rows(
                    resolved_schedule_day
                )
            ],
        }

    @staticmethod
    def build_table_context(
        table_slug: str,
        search_query: str = "",
        page_number: str | int = 1,
        page_size: int = 25,
    ) -> dict[str, object]:
        table_config = ControlPanelManager._get_table_config(table_slug)

        queryset = table_config.model.objects.all()
        relation_fields = ControlPanelManager._relation_columns(table_config)
        if relation_fields:
            queryset = queryset.select_related(*relation_fields)

        query = search_query.strip()
        if query:
            queryset = queryset.filter(
                ControlPanelManager._build_search_filter(
                    query=query,
                    search_fields=table_config.search_fields,
                )
            )

        queryset = queryset.order_by(*table_config.order_by)
        paginator = Paginator(queryset, page_size)
        page_obj = paginator.get_page(page_number)

        return {
            "table_config": table_config,
            "columns": table_config.columns,
            "rows": [
                ControlPanelManager._build_row(instance, table_config.columns)
                for instance in page_obj.object_list
            ],
            "page_obj": page_obj,
            "search_query": query,
            "back_url": reverse("control-panel-dashboard-page"),
            "total_objects": paginator.count,
            "sidebar_sections": ControlPanelManager._build_sidebar_sections(
                active_table_slug=table_config.slug,
            ),
            "active_table_slug": table_config.slug,
            "create_url": ControlPanelManager._build_create_url(table_config),
            "can_write": ControlPanelManager._table_is_writable(table_config),
        }

    @staticmethod
    def build_detail_context(
        table_slug: str,
        object_pk: int,
    ) -> dict[str, object]:
        table_config = ControlPanelManager._get_table_config(table_slug)
        instance = ControlPanelManager._get_instance(table_config, object_pk)

        return {
            "sidebar_sections": ControlPanelManager._build_sidebar_sections(
                active_table_slug=table_config.slug,
            ),
            "active_table_slug": table_config.slug,
            "table_config": table_config,
            "instance": instance,
            "field_rows": ControlPanelManager._build_detail_rows(instance),
            "list_url": reverse(
                "control-panel-table-page",
                kwargs={"table_slug": table_config.slug},
            ),
            "edit_url": ControlPanelManager._build_edit_url(
                table_config=table_config,
                object_pk=object_pk,
            ),
            "can_write": ControlPanelManager._table_is_writable(table_config),
        }

    @staticmethod
    def build_form_context(
        table_slug: str,
        form,
        object_pk: int | None = None,
    ) -> dict[str, object]:
        table_config = ControlPanelManager._get_table_config(table_slug)
        list_url = reverse(
            "control-panel-table-page",
            kwargs={"table_slug": table_config.slug},
        )
        detail_url = ""
        page_title = f"{table_config.title} | Yangi yozuv"
        submit_label = "Saqlash"

        if object_pk is not None:
            detail_url = reverse(
                "control-panel-detail-page",
                kwargs={
                    "table_slug": table_config.slug,
                    "object_pk": object_pk,
                },
            )
            page_title = f"{table_config.title} | Tahrirlash"
            submit_label = "Yangilash"

        return {
            "sidebar_sections": ControlPanelManager._build_sidebar_sections(
                active_table_slug=table_config.slug,
            ),
            "active_table_slug": table_config.slug,
            "table_config": table_config,
            "form": form,
            "list_url": list_url,
            "detail_url": detail_url,
            "page_title": page_title,
            "submit_label": submit_label,
            "is_update": object_pk is not None,
        }

    @staticmethod
    def build_create_form(table_slug: str, data=None, files=None):
        table_config = ControlPanelManager._get_table_config(table_slug)
        ControlPanelManager._ensure_writable_table(table_config)
        return ControlPanelFormService.build_form(
            model=table_config.model,
            table_slug=table_config.slug,
            data=data,
            files=files,
        )

    @staticmethod
    def build_update_form(
        table_slug: str,
        object_pk: int,
        data=None,
        files=None,
    ):
        table_config = ControlPanelManager._get_table_config(table_slug)
        ControlPanelManager._ensure_writable_table(table_config)
        instance = ControlPanelManager._get_instance(table_config, object_pk)
        return ControlPanelFormService.build_form(
            model=table_config.model,
            table_slug=table_config.slug,
            data=data,
            files=files,
            instance=instance,
        ), instance

    @staticmethod
    def _get_table_config(table_slug: str) -> ControlPanelTableConfig:
        table_config = CONTROL_PANEL_TABLE_MAP.get(table_slug)
        if table_config is None:
            raise Http404("Control panel table topilmadi.")
        return table_config

    @staticmethod
    def _get_instance(
        table_config: ControlPanelTableConfig,
        object_pk: int,
    ) -> Model:
        if not ControlPanelManager._table_is_writable(table_config):
            raise Http404("Bu table uchun detail/edit rejimi o'chirilgan.")
        try:
            return table_config.model.objects.get(pk=object_pk)
        except table_config.model.DoesNotExist as exc:
            raise Http404("Yozuv topilmadi.") from exc

    @staticmethod
    def _ensure_writable_table(table_config: ControlPanelTableConfig) -> None:
        if not ControlPanelManager._table_is_writable(table_config):
            raise Http404("Bu table uchun create/update o'chirilgan.")

    @staticmethod
    def _table_is_writable(table_config: ControlPanelTableConfig) -> bool:
        return (
            table_config.allow_write
            and ControlPanelFormService.model_is_writable(table_config.model)
        )

    @staticmethod
    def _build_sidebar_sections(
        active_table_slug: str = "",
    ) -> dict[str, list[dict[str, str | bool]]]:
        sidebar_sections: dict[str, list[dict[str, str | bool]]] = {}
        for table_config in CONTROL_PANEL_TABLES:
            sidebar_sections.setdefault(table_config.section, []).append(
                {
                    "slug": table_config.slug,
                    "title": table_config.title,
                    "url": reverse(
                        "control-panel-table-page",
                        kwargs={"table_slug": table_config.slug},
                    ),
                    "is_active": table_config.slug == active_table_slug,
                }
            )
        return sidebar_sections

    @staticmethod
    def _resolve_dashboard_schedule_day(
        selected_day: str,
        schedule_day_values: list[int],
    ) -> int | None:
        if not schedule_day_values:
            return None

        if selected_day.isdigit():
            candidate = int(selected_day)
            if candidate in schedule_day_values:
                return candidate

        current_weekday = now_in_app_timezone().weekday()
        matching_days = [
            lesson_date
            for lesson_date in schedule_day_values
            if timestamp_to_local_datetime(lesson_date).weekday() == current_weekday
        ]
        if matching_days:
            return max(matching_days)
        return schedule_day_values[-1]

    @staticmethod
    def _build_dashboard_schedule_rows(
        lesson_date: int | None,
    ) -> list[DashboardScheduleCalendarRow]:
        if lesson_date is None:
            return []

        schedules = list(
            Schedule.objects.select_related("group", "auditorium", "subject", "employee")
            .filter(lesson_date=lesson_date)
        )
        schedules.sort(key=ControlPanelManager._schedule_calendar_sort_key)

        rows: list[DashboardScheduleCalendarRow] = []
        for schedule in schedules:
            lesson_pair = schedule.lesson_pair or {}
            rows.append(
                DashboardScheduleCalendarRow(
                    lesson_number=str(lesson_pair.get("lesson_number", "") or ""),
                    lesson_time=ControlPanelManager._format_lesson_time(lesson_pair),
                    group_name=schedule.group.name if schedule.group else "",
                    auditorium_name=schedule.auditorium.name if schedule.auditorium else "",
                    subject_name=(
                        schedule.subject.name
                        if schedule.subject and schedule.subject.name
                        else "Fan kiritilmagan"
                    ),
                    employee_name=(
                        schedule.employee.full_name
                        if schedule.employee and schedule.employee.full_name
                        else "O'qituvchi kiritilmagan"
                    ),
                )
            )
        return rows

    @staticmethod
    def _schedule_calendar_sort_key(schedule: Schedule) -> tuple[int, int, str, int]:
        lesson_pair = schedule.lesson_pair or {}
        lesson_number_raw = str(lesson_pair.get("lesson_number", "") or "").strip()
        try:
            lesson_number = int(lesson_number_raw)
        except ValueError:
            lesson_number = 999

        start_minutes = ControlPanelManager._time_to_minutes(
            lesson_pair.get("start_time")
        )
        return (
            lesson_number,
            start_minutes if start_minutes is not None else 9999,
            schedule.auditorium.name if schedule.auditorium else "",
            int(schedule.id),
        )

    @staticmethod
    def _format_schedule_day_label(lesson_date: int) -> str:
        return timestamp_to_local_datetime(lesson_date).strftime("%Y-%m-%d · %A")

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
    def _time_to_minutes(raw_time: str | None) -> int | None:
        if not raw_time:
            return None
        try:
            hour, minute = raw_time.split(":", 1)
            return int(hour) * 60 + int(minute)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _build_create_url(table_config: ControlPanelTableConfig) -> str:
        if not ControlPanelManager._table_is_writable(table_config):
            return ""
        return reverse(
            "control-panel-create-page",
            kwargs={"table_slug": table_config.slug},
        )

    @staticmethod
    def _build_edit_url(
        table_config: ControlPanelTableConfig,
        object_pk: int,
    ) -> str:
        if not ControlPanelManager._table_is_writable(table_config):
            return ""
        return reverse(
            "control-panel-update-page",
            kwargs={
                "table_slug": table_config.slug,
                "object_pk": object_pk,
            },
        )

    @staticmethod
    def _build_detail_rows(instance: Model) -> list[dict[str, object]]:
        return [
            {
                "label": field.name,
                "cell": ControlPanelManager._build_cell(
                    getattr(instance, field.name),
                ),
            }
            for field in instance._meta.fields
        ]

    @staticmethod
    def _build_search_filter(
        query: str,
        search_fields: tuple[str, ...],
    ) -> Q:
        condition = Q()
        for search_field in search_fields:
            condition |= Q(**{f"{search_field}__icontains": query})
        return condition

    @staticmethod
    def _relation_columns(table_config: ControlPanelTableConfig) -> tuple[str, ...]:
        relation_names = []
        for field_name in table_config.columns:
            try:
                field = table_config.model._meta.get_field(field_name)
            except Exception:
                continue
            if field.is_relation and (field.many_to_one or field.one_to_one):
                relation_names.append(field_name)
        return tuple(relation_names)

    @staticmethod
    def _build_row(
        instance: Model,
        columns: tuple[str, ...],
    ) -> ControlPanelRow:
        return ControlPanelRow(
            detail_url=ControlPanelManager._build_instance_detail_url(instance),
            cells=tuple(
                ControlPanelManager._build_cell(getattr(instance, column_name))
                for column_name in columns
            )
        )

    @staticmethod
    def _build_cell(value) -> ControlPanelCell:
        if isinstance(value, Model):
            return ControlPanelCell(
                kind="link" if ControlPanelManager._build_instance_detail_url(value) else "text",
                value=ControlPanelManager._format_model_ref(value),
                url=ControlPanelManager._build_instance_detail_url(value),
            )
        if isinstance(value, datetime):
            return ControlPanelCell(
                kind="text",
                value=normalize_datetime_for_app_timezone(value).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            )
        if isinstance(value, date):
            return ControlPanelCell(
                kind="text",
                value=value.strftime("%Y-%m-%d"),
            )
        if isinstance(value, bool):
            return ControlPanelCell(kind="badge", value="HA" if value else "YO'Q")
        if isinstance(value, dict):
            return ControlPanelCell(
                kind="json",
                value=json.dumps(value, ensure_ascii=False),
            )
        if isinstance(value, list):
            preview = f"vector[{len(value)}]" if value else "[]"
            return ControlPanelCell(kind="vector", value=preview)
        if isinstance(value, str) and ControlPanelManager._looks_like_base64_image(value):
            return ControlPanelCell(kind="image", value=value)
        if value is None:
            return ControlPanelCell(kind="muted", value="-")
        return ControlPanelCell(kind="text", value=str(value))

    @staticmethod
    def _build_instance_detail_url(instance: Model) -> str:
        table_slug = CONTROL_PANEL_MODEL_SLUG_MAP.get(instance.__class__)
        if table_slug is None:
            return ""
        table_config = CONTROL_PANEL_TABLE_MAP.get(table_slug)
        if table_config is None or not ControlPanelManager._table_is_writable(table_config):
            return ""
        return reverse(
            "control-panel-detail-page",
            kwargs={
                "table_slug": table_slug,
                "object_pk": instance.pk,
            },
        )

    @staticmethod
    def _format_model_ref(instance: Model) -> str:
        for attr_name in (
            "full_name",
            "name",
            "username",
            "title",
            "code",
            "student_id_number",
            "employee_id_number",
            "device_id",
            "ip_address",
        ):
            value = getattr(instance, attr_name, None)
            if value:
                return f"{instance.__class__.__name__} #{instance.pk} | {value}"
        return f"{instance.__class__.__name__} #{instance.pk}"

    @staticmethod
    def _looks_like_base64_image(value: str) -> bool:
        return len(value) > 128 and value.startswith(("/9j/", "iVBOR", "R0lGOD"))
