from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener


register_heif_opener()


@dataclass(frozen=True)
class FaceEmbeddingResult:
    embedding: list[float]
    detection_score: float
    face_box: tuple[int, int, int, int]


class OpenCvFaceEmbeddingExtractor:
    model_name = "opencv_yunet_2023mar+sface_2021dec"
    embedding_field = "new_embedding"
    embedding_size = 128

    def __init__(
        self,
        detector_model_path: str | Path = "ml_models/face_detection_yunet_2023mar.onnx",
        recognizer_model_path: str | Path = "ml_models/face_recognition_sface_2021dec.onnx",
        input_size: tuple[int, int] = (320, 320),
        score_threshold: float = 0.7,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
        max_side: int = 1280,
    ) -> None:
        self.detector = cv2.FaceDetectorYN.create(
            str(detector_model_path),
            "",
            input_size,
            score_threshold,
            nms_threshold,
            top_k,
        )
        self.recognizer = cv2.FaceRecognizerSF.create(str(recognizer_model_path), "")
        self.max_side = max_side

    def extract_from_image(self, image_path: str | Path) -> FaceEmbeddingResult | None:
        image = self._read_image(Path(image_path))
        if image is None:
            return None

        detection = self._detect_best_face(image)
        if detection is None:
            return None

        image, face = detection

        feature = self.extract_face_embedding(image, face)
        if feature is None:
            return None

        x, y, w, h = face[:4]
        return FaceEmbeddingResult(
            embedding=feature.tolist(),
            detection_score=float(face[14]),
            face_box=(int(x), int(y), int(w), int(h)),
        )

    def prepare_frame(self, image: np.ndarray) -> np.ndarray:
        return self._resize_for_detection(image)

    def detect_faces(self, image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(image)
        if faces is None or len(faces) == 0:
            return np.empty((0, 15), dtype=np.float32)
        return faces

    def extract_face_embedding(
        self,
        image: np.ndarray,
        face: np.ndarray,
    ) -> np.ndarray | None:
        aligned_face = self.recognizer.alignCrop(image, face)
        feature = self.recognizer.feature(aligned_face).flatten().astype(np.float32)
        norm = float(np.linalg.norm(feature))
        if norm == 0:
            return None
        return feature / norm

    def _read_image(self, image_path: Path) -> np.ndarray | None:
        try:
            with Image.open(image_path) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        except Exception:
            return cv2.imread(str(image_path))

    def _detect_best_face(self, image: np.ndarray):
        for rotated_image in self._iter_orientations(image):
            frame = self._resize_for_detection(rotated_image)
            height, width = frame.shape[:2]
            self.detector.setInputSize((width, height))
            _, faces = self.detector.detect(frame)
            if faces is not None and len(faces):
                return frame, max(faces, key=lambda row: row[14])
        return None

    @staticmethod
    def _iter_orientations(image: np.ndarray):
        yield image
        yield cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        yield cv2.rotate(image, cv2.ROTATE_180)
        yield cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)

    def _resize_for_detection(self, image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        max_dim = max(height, width)
        if max_dim <= self.max_side:
            return image

        scale = self.max_side / max_dim
        resized_width = max(1, int(width * scale))
        resized_height = max(1, int(height * scale))
        return cv2.resize(image, (resized_width, resized_height), interpolation=cv2.INTER_AREA)
