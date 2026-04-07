from collections import Counter, defaultdict
from datetime import UTC, datetime

from django.core.management.base import BaseCommand

from legacy_data.models import AuditoriumCamera, Camera, FaceData, Schedule, Student, StudentGroup
from legacy_data.services.face_data_arcface_sync import FaceDataArcFaceSyncService


class Command(BaseCommand):
    help = (
        "Print a deployment-focused audit of students, ArcFace embedding coverage, "
        "camera mappings, and schedule template readiness."
    )

    def handle(self, *args, **options):
        total_students = Student.objects.count()
        total_groups = StudentGroup.objects.count()
        total_cameras = Camera.objects.count()
        total_schedule_rows = Schedule.objects.count()
        arcface_student_ids = set(
            FaceData.objects.exclude(student_id__isnull=True)
            .exclude(arcface_embedding__isnull=True)
            .values_list("student_id", flat=True)
        )
        legacy_student_ids = set(
            FaceData.objects.exclude(student_id__isnull=True)
            .exclude(embedding__isnull=True)
            .values_list("student_id", flat=True)
        )

        self.stdout.write(self.style.SUCCESS("=== ATTENDANCE AUDIT ==="))
        self.stdout.write(f"Groups: {total_groups}")
        self.stdout.write(f"Students: {total_students}")
        self.stdout.write(f"Cameras: {total_cameras}")
        self.stdout.write(f"Schedule rows: {total_schedule_rows}")
        self.stdout.write(f"Students with arcface_embedding: {len(arcface_student_ids)}")
        self.stdout.write(f"Students with legacy embedding: {len(legacy_student_ids)}")
        self.stdout.write(
            "Cameras without mapping review-only ishlaydi, official attendance yozmaydi."
        )

        if total_students:
            missing_arcface = total_students - len(arcface_student_ids)
            if missing_arcface == 0:
                self.stdout.write(self.style.SUCCESS("ArcFace coverage is complete."))
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"ArcFace coverage missing for {missing_arcface} students."
                    )
                )

        lesson_dates = sorted(set(Schedule.objects.values_list("lesson_date", flat=True)))
        if lesson_dates:
            self.stdout.write(self.style.SUCCESS("\n=== SCHEDULE DAYS ==="))
            for lesson_date in lesson_dates:
                label = datetime.fromtimestamp(int(lesson_date), UTC).strftime(
                    "%Y-%m-%d (%A)"
                )
                count = Schedule.objects.filter(lesson_date=lesson_date).count()
                self.stdout.write(f"{label}: {count} rows")
        else:
            self.stdout.write(self.style.WARNING("No schedule rows found."))

        self.stdout.write(self.style.SUCCESS("\n=== GROUP COVERAGE ==="))
        student_counts = Counter(
            Student.objects.exclude(group_id__isnull=True).values_list("group_id", flat=True)
        )
        arcface_pairs = set(
            FaceData.objects.exclude(student_id__isnull=True)
            .exclude(arcface_embedding__isnull=True)
            .values_list("student_id", "student__group_id")
        )
        arcface_counts_by_group: Counter[int] = Counter()
        for _, group_id in arcface_pairs:
            if group_id is not None:
                arcface_counts_by_group[int(group_id)] += 1

        for group in StudentGroup.objects.all().order_by("name", "id"):
            student_count = student_counts[int(group.id)]
            ready_count = arcface_counts_by_group[int(group.id)]
            status = self.style.SUCCESS("OK") if student_count and ready_count == student_count else self.style.WARNING("CHECK")
            self.stdout.write(
                f"{group.name}: students={student_count}, arcface_ready={ready_count}, status={status}"
            )

        self.stdout.write(self.style.SUCCESS("\n=== CAMERA TO AUDITORIUM ==="))
        mapped_camera_ids = set(
            AuditoriumCamera.objects.values_list("camera_id", flat=True)
        )
        for camera in Camera.objects.all().order_by("name"):
            auditorium_ids = list(
                AuditoriumCamera.objects.filter(camera_id=camera.id).values_list(
                    "auditorium_id",
                    flat=True,
                )
            )
            if auditorium_ids:
                self.stdout.write(
                    f"{camera.name} (#{camera.id}) -> auditorium_ids={auditorium_ids}"
                )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"{camera.name} (#{camera.id}) has no auditorium mapping."
                    )
                )

        self.stdout.write(self.style.SUCCESS("\n=== DATA GAPS ==="))
        missing_subject_count = Schedule.objects.filter(subject_id__isnull=True).count()
        missing_employee_count = Schedule.objects.filter(employee_id__isnull=True).count()
        missing_camera_mapping_count = Camera.objects.exclude(
            id__in=mapped_camera_ids
        ).count()
        self.stdout.write(f"Schedule rows without subject: {missing_subject_count}")
        self.stdout.write(f"Schedule rows without teacher: {missing_employee_count}")
        self.stdout.write(f"Cameras without auditorium mapping: {missing_camera_mapping_count}")
        missing_image_path_count = 0
        blank_image_field_count = 0
        for image_value in FaceData.objects.values_list("image", flat=True):
            resolved_path = FaceDataArcFaceSyncService.resolve_image_path(image_value)
            if resolved_path is None:
                blank_image_field_count += 1
                continue
            if not resolved_path.exists():
                missing_image_path_count += 1
        self.stdout.write(f"FaceData rows with blank image path: {blank_image_field_count}")
        self.stdout.write(f"FaceData rows with missing image file: {missing_image_path_count}")

        schedules_by_auditorium: dict[int, int] = Counter(
            Schedule.objects.exclude(auditorium_id__isnull=True).values_list(
                "auditorium_id",
                flat=True,
            )
        )
        cameras_by_auditorium: dict[int, int] = Counter(
            AuditoriumCamera.objects.values_list("auditorium_id", flat=True)
        )
        orphan_auditoriums = [
            auditorium_id
            for auditorium_id, lesson_count in schedules_by_auditorium.items()
            if lesson_count > 0 and cameras_by_auditorium.get(auditorium_id, 0) == 0
        ]
        if orphan_auditoriums:
            self.stdout.write(
                self.style.WARNING(
                    f"Auditoriums with lessons but no mapped camera: {orphan_auditoriums}"
                )
            )
        else:
            self.stdout.write(self.style.SUCCESS("All scheduled auditoriums have camera mappings."))

        weekday_templates: dict[str, int] = defaultdict(int)
        for lesson_date in lesson_dates:
            weekday_name = datetime.fromtimestamp(int(lesson_date), UTC).strftime("%A")
            weekday_templates[weekday_name] += 1
        if weekday_templates:
            self.stdout.write(self.style.SUCCESS("\n=== WEEKDAY TEMPLATE COVERAGE ==="))
            for weekday_name, day_count in sorted(weekday_templates.items()):
                self.stdout.write(f"{weekday_name}: {day_count} template day(s)")
