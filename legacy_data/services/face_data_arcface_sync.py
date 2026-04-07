from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from legacy_data.models import FaceData
from legacy_data.services.arcface_face_embeddings import ArcFaceEmbeddingExtractor


@dataclass(frozen=True)
class FaceDataArcFaceSyncResult:
    status: str
    detail: str
    updated: bool
    image_path: str = ""


class FaceDataArcFaceSyncService:
    def __init__(self, extractor: ArcFaceEmbeddingExtractor | None = None) -> None:
        self.extractor = extractor

    def sync_face_data(
        self,
        face_data: FaceData,
        force: bool = False,
    ) -> FaceDataArcFaceSyncResult:
        image_path = self.resolve_image_path(face_data.image)
        if image_path is None:
            return FaceDataArcFaceSyncResult(
                status="missing_image",
                detail="image maydoni bo'sh.",
                updated=False,
            )
        if not image_path.exists() or not image_path.is_file():
            return FaceDataArcFaceSyncResult(
                status="missing_file",
                detail=f"Fayl topilmadi: {image_path}",
                updated=False,
                image_path=str(image_path),
            )

        if self.extractor is None:
            self.extractor = ArcFaceEmbeddingExtractor()

        embedding_result = self.extractor.extract_from_image(image_path)
        if embedding_result is None:
            return FaceDataArcFaceSyncResult(
                status="no_face",
                detail=f"Rasmda yuz topilmadi: {image_path}",
                updated=False,
                image_path=str(image_path),
            )

        if not force and face_data.arcface_embedding == embedding_result.embedding:
            return FaceDataArcFaceSyncResult(
                status="unchanged",
                detail="ArcFace embedding allaqachon dolzarb.",
                updated=False,
                image_path=str(image_path),
            )

        face_data.arcface_embedding = embedding_result.embedding
        face_data.save(update_fields=["arcface_embedding"])
        return FaceDataArcFaceSyncResult(
            status="updated",
            detail="ArcFace embedding yangilandi.",
            updated=True,
            image_path=str(image_path),
        )

    @staticmethod
    def resolve_image_path(image_ref: str | None) -> Path | None:
        if not image_ref:
            return None

        raw_path = Path(str(image_ref).strip())
        if not str(raw_path):
            return None
        if raw_path.is_absolute():
            return raw_path

        candidates: list[Path] = []
        media_root = getattr(settings, "MEDIA_ROOT", None)
        if media_root:
            candidates.append(Path(media_root) / raw_path)
        candidates.append(Path(settings.BASE_DIR) / raw_path)

        for candidate in candidates:
            if candidate.exists():
                return candidate

        return candidates[0]
