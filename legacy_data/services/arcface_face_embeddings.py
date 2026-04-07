from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener


register_heif_opener()


def _load_onnxruntime_module():
    try:
        return import_module("onnxruntime")
    except ImportError:
        return None


@dataclass(frozen=True)
class ArcFaceEmbeddingResult:
    embedding: list[float]
    detection_score: float
    face_box: tuple[int, int, int, int]


class ArcFaceEmbeddingExtractor:
    model_name = "opencv_yunet_2023mar+insightface_w600k_r50_arcface"
    embedding_field = "arcface_embedding"
    embedding_size = 512

    _reference_landmarks = np.array(
        [
            [38.2946, 51.6963],
            [73.5318, 51.5014],
            [56.0252, 71.7366],
            [41.5493, 92.3655],
            [70.7299, 92.2041],
        ],
        dtype=np.float32,
    )

    def _forward_with_onnxruntime(self, blob: np.ndarray) -> np.ndarray:
        if self._ort_session is None or not self._ort_input_names:
            raise RuntimeError("ONNX Runtime session tayyor emas.")
        return np.asarray(
            self._ort_session.run(
                self._ort_output_names,
                {self._ort_input_names[0]: blob},
            )[0]
        )

    def __init__(
        self,
        detector_model_path: str | Path = "ml_models/face_detection_yunet_2023mar.onnx",
        recognizer_model_path: str | Path = "ml_models/w600k_r50.onnx",
        input_size: tuple[int, int] = (320, 320),
        score_threshold: float = 0.65,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
        max_side: int = 960,
    ) -> None:
        recognizer_model_path = Path(recognizer_model_path)
        if not recognizer_model_path.exists():
            raise FileNotFoundError(
                f"ArcFace model topilmadi: {recognizer_model_path}. "
                "Avval ml_models/w600k_r50.onnx modelini joylashtiring."
            )

        self.detector = cv2.FaceDetectorYN.create(
            str(detector_model_path),
            "",
            input_size,
            score_threshold,
            nms_threshold,
            top_k,
        )
        self.recognizer: Any | None = None
        self._ort_session: Any | None = None
        self._ort_input_names: list[str] = []
        self._ort_output_names: list[str] = []
        self._forward = self._load_recognizer(recognizer_model_path)
        self.max_side = max_side

    def extract_from_image(self, image_path: str | Path) -> ArcFaceEmbeddingResult | None:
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
        return ArcFaceEmbeddingResult(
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
        aligned_face = self._align_face(image, face)
        blob = cv2.dnn.blobFromImage(
            aligned_face,
            1.0 / 127.5,
            (112, 112),
            (127.5, 127.5, 127.5),
            swapRB=True,
            crop=False,
        )
        feature = self._forward(blob).flatten().astype(np.float32)
        norm = float(np.linalg.norm(feature))
        if norm == 0:
            return None
        return feature / norm

    def _load_recognizer(self, recognizer_model_path: Path):
        try:
            self.recognizer = cv2.dnn.readNetFromONNX(str(recognizer_model_path))
        except cv2.error as exc:
            ort_module = _load_onnxruntime_module()
            if ort_module is None:
                raise RuntimeError(
                    "ArcFace ONNX modelini OpenCV o'qiy olmadi va onnxruntime o'rnatilmagan."
                ) from exc

            try:
                self._ort_session = ort_module.InferenceSession(
                    str(recognizer_model_path),
                    providers=["CPUExecutionProvider"],
                )
                self._ort_input_names = [
                    node.name for node in self._ort_session.get_inputs()
                ]
                self._ort_output_names = [
                    node.name for node in self._ort_session.get_outputs()
                ]
            except Exception as runtime_exc:
                raise RuntimeError(
                    "ArcFace modelini na OpenCV, na onnxruntime yuklay oldi."
                ) from runtime_exc

            return self._forward_with_onnxruntime

        def _forward_with_opencv(blob: np.ndarray) -> np.ndarray:
            if self.recognizer is None:
                raise RuntimeError("OpenCV recognizer tayyor emas.")
            self.recognizer.setInput(blob)
            return np.asarray(self.recognizer.forward())

        return _forward_with_opencv

    def _read_image(self, image_path: Path) -> np.ndarray | None:
        try:
            with Image.open(image_path) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        except Exception:
            return cv2.imread(str(image_path))

    def _detect_best_face(self, image: np.ndarray):
        for rotated_image in self._iter_orientations(image):
            frame = self.prepare_frame(rotated_image)
            faces = self.detect_faces(frame)
            if len(faces) > 0:
                return frame, max(faces, key=lambda row: row[14])
        return None

    def _align_face(self, image: np.ndarray, face: np.ndarray) -> np.ndarray:
        landmarks = np.array(
            [
                [face[4], face[5]],
                [face[6], face[7]],
                [face[8], face[9]],
                [face[10], face[11]],
                [face[12], face[13]],
            ],
            dtype=np.float32,
        )
        transform, _ = cv2.estimateAffinePartial2D(
            landmarks,
            self._reference_landmarks,
            method=cv2.LMEDS,
        )
        if transform is None:
            image_height, image_width = image.shape[:2]
            x, y, w, h = [int(value) for value in face[:4]]
            x1 = max(0, x)
            y1 = max(0, y)
            x2 = min(image_width, x1 + max(1, w))
            y2 = min(image_height, y1 + max(1, h))
            face_crop = image[y1:y2, x1:x2]
            if face_crop.size == 0:
                return np.zeros((112, 112, 3), dtype=np.uint8)
            return cv2.resize(face_crop, (112, 112))

        return cv2.warpAffine(
            image,
            transform,
            (112, 112),
            flags=cv2.INTER_LINEAR,
            borderValue=0.0,
        )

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
        return cv2.resize(
            image,
            (resized_width, resized_height),
            interpolation=cv2.INTER_AREA,
        )
