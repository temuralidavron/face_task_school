from collections import Counter

from django.core.management.base import BaseCommand

from legacy_data.models import FaceData
from legacy_data.services.face_data_arcface_sync import FaceDataArcFaceSyncService


class Command(BaseCommand):
    help = (
        "Read FaceData.image paths and refresh FaceData.arcface_embedding for rows "
        "that are missing, changed, or explicitly forced."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--only-missing",
            action="store_true",
            help="Faqat arcface_embedding bo'sh yozuvlarni ko'rib chiqadi.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Faqat birinchi N ta row ni ishlaydi. 0 means all.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Mavjud arcface_embedding bo'lsa ham qayta hisoblaydi.",
        )

    def handle(self, *args, **options):
        queryset = FaceData.objects.all().order_by("id")
        if options["only_missing"]:
            queryset = queryset.filter(arcface_embedding__isnull=True)

        limit = int(options["limit"] or 0)
        if limit > 0:
            queryset = queryset[:limit]

        sync_service = FaceDataArcFaceSyncService()
        stats = Counter()

        for face_data in queryset:
            result = sync_service.sync_face_data(
                face_data=face_data,
                force=bool(options["force"]),
            )
            stats[result.status] += 1
            label = (
                f"FaceData #{face_data.id} "
                f"student_id={face_data.student_id or '-'} "
                f"employee_id={face_data.employee_id or '-'}"
            )
            if result.status == "updated":
                self.stdout.write(
                    self.style.SUCCESS(
                        f"UPDATED {label} image='{result.image_path}'"
                    )
                )
            elif result.status == "unchanged":
                self.stdout.write(
                    self.style.WARNING(
                        f"UNCHANGED {label} image='{result.image_path}'"
                    )
                )
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"{result.status.upper()} {label} detail='{result.detail}'"
                    )
                )

        self.stdout.write(self.style.SUCCESS("--- SUMMARY ---"))
        for key in sorted(stats):
            self.stdout.write(f"{key}={stats[key]}")
