from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from legacy_data.models import FaceData
from legacy_data.services.opencv_face_embeddings import OpenCvFaceEmbeddingExtractor
from legacy_data.services.student_photo_matcher import StudentPhotoMatcher


class Command(BaseCommand):
    help = (
        "Match student photo folders to Student records and write fresh embeddings into "
        "FaceData.new_embedding without modifying FaceData.embedding."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--roots",
            nargs="+",
            default=["10-sinflar (extract.me)", "11 sinf (extract.me)"],
            help="Photo dataset root folders.",
        )
        parser.add_argument(
            "--min-score",
            type=float,
            default=0.74,
            help="Minimum name matching score to accept folder -> student mapping.",
        )
        parser.add_argument(
            "--min-gap",
            type=float,
            default=0.04,
            help="Minimum score gap between best and second candidate.",
        )
        parser.add_argument(
            "--limit-folders",
            type=int,
            default=0,
            help="Process only first N folders. 0 means all.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only print matches and image stats, do not write to database.",
        )

    def handle(self, *args, **options):
        roots = [Path(root) for root in options["roots"]]
        matcher = StudentPhotoMatcher(
            min_score=options["min_score"],
            min_gap=options["min_gap"],
        )
        extractor = OpenCvFaceEmbeddingExtractor()
        match_results = matcher.match_all(roots)
        if options["limit_folders"] > 0:
            match_results = match_results[: options["limit_folders"]]

        stats = Counter()
        self.stdout.write(
            self.style.WARNING(
                f"Embedding model: {OpenCvFaceEmbeddingExtractor.model_name}"
            )
        )

        for match_result in match_results:
            if match_result.student is None:
                stats["unmatched_folders"] += 1
                self.stdout.write(
                    self.style.WARNING(
                        "UNMATCHED "
                        f"group={match_result.folder.folder_group} "
                        f"folder='{match_result.folder.folder_name}' "
                        f"score={match_result.score} "
                        f"second={match_result.second_score}"
                    )
                )
                continue

            stats["matched_folders"] += 1
            student = match_result.student
            self.stdout.write(
                self.style.SUCCESS(
                    "MATCHED "
                    f"group={match_result.folder.folder_group} "
                    f"folder='{match_result.folder.folder_name}' -> "
                    f"student_id={student.id} pinfl={student.student_id_number} "
                    f"name='{student.full_name}' score={match_result.score}"
                )
            )

            for image_path in match_result.folder.image_paths:
                relative_image = str(image_path)
                stats["images_seen"] += 1

                embedding_result = extractor.extract_from_image(image_path)
                if embedding_result is None:
                    stats["images_without_face"] += 1
                    self.stdout.write(
                        self.style.WARNING(f"NO_FACE image='{relative_image}'")
                    )
                    continue

                stats["images_embedded"] += 1
                if options["dry_run"]:
                    continue

                with transaction.atomic():
                    face_data = (
                        FaceData.objects.select_for_update()
                        .filter(student=student, image=relative_image)
                        .first()
                    )
                    if face_data is None:
                        FaceData.objects.create(
                            student=student,
                            image=relative_image,
                            new_embedding=embedding_result.embedding,
                        )
                        stats["rows_created"] += 1
                    else:
                        face_data.new_embedding = embedding_result.embedding
                        face_data.save(update_fields=["new_embedding"])
                        stats["rows_updated"] += 1

        self.stdout.write(self.style.SUCCESS("--- SUMMARY ---"))
        for key in [
            "matched_folders",
            "unmatched_folders",
            "images_seen",
            "images_embedded",
            "images_without_face",
            "rows_created",
            "rows_updated",
        ]:
            self.stdout.write(self.style.SUCCESS(f"{key}={stats[key]}"))
