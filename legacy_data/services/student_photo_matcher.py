import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from legacy_data.models import Student


GROUP_FOLDER_MAP = {
    "10-а": "10-A",
    "10 B": "10-B",
    "10-D": "10-D",
    "10-v": "10-V",
    "10Есинф укувчилари": "10-E",
    "11a": "11-A",
    "11v": "11-V",
    "11 G": "11-G",
}

CYRILLIC_TO_LATIN = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "yo",
    "ж": "j",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "x",
    "ц": "s",
    "ч": "ch",
    "ш": "sh",
    "щ": "sh",
    "ъ": "",
    "ы": "i",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
    "ў": "o",
    "қ": "q",
    "ғ": "g",
    "ҳ": "h",
    "?": "",
}

NOISE_TOKENS = {
    "bek",
    "ibn",
    "kizi",
    "ogli",
    "oglu",
    "ova",
    "ovna",
    "ovich",
    "qizi",
    "ugli",
}

SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif"}


@dataclass(frozen=True)
class StudentPhotoFolder:
    folder_path: Path
    folder_group: str
    folder_name: str
    image_paths: tuple[Path, ...]


@dataclass(frozen=True)
class StudentMatchResult:
    folder: StudentPhotoFolder
    student: Student | None
    score: float
    second_score: float
    status: str


class StudentPhotoMatcher:
    def __init__(self, min_score: float = 0.74, min_gap: float = 0.04) -> None:
        self.min_score = min_score
        self.min_gap = min_gap
        self.students = list(Student.objects.select_related("group").order_by("id"))

    def scan_folders(self, roots: list[Path]) -> list[StudentPhotoFolder]:
        folders: list[StudentPhotoFolder] = []

        for root in roots:
            for person_dir in sorted(root.glob("*/*")):
                if not person_dir.is_dir():
                    continue

                folder_group = GROUP_FOLDER_MAP.get(person_dir.parent.name)
                if not folder_group:
                    continue

                image_paths = tuple(
                    sorted(
                        path
                        for path in person_dir.iterdir()
                        if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
                    )
                )
                folders.append(
                    StudentPhotoFolder(
                        folder_path=person_dir,
                        folder_group=folder_group,
                        folder_name=person_dir.name,
                        image_paths=image_paths,
                    )
                )

        return folders

    def match_folder(self, folder: StudentPhotoFolder) -> StudentMatchResult:
        ranked = sorted(
            (
                (
                    self._score(folder.folder_name, student.full_name or "", folder.folder_group, self._student_group(student)),
                    student,
                )
                for student in self.students
            ),
            key=lambda item: item[0],
            reverse=True,
        )

        best_score, best_student = ranked[0]
        second_score = ranked[1][0] if len(ranked) > 1 else 0.0

        if best_score >= self.min_score and best_score - second_score >= self.min_gap:
            status = "matched"
            student = best_student
        else:
            status = "unmatched"
            student = None

        return StudentMatchResult(
            folder=folder,
            student=student,
            score=best_score,
            second_score=second_score,
            status=status,
        )

    def match_all(self, roots: list[Path]) -> list[StudentMatchResult]:
        return [self.match_folder(folder) for folder in self.scan_folders(roots)]

    @staticmethod
    def _student_group(student: Student) -> str:
        return student.group.name if student.group else ""

    @classmethod
    def _score(
        cls,
        folder_name: str,
        student_full_name: str,
        folder_group: str,
        student_group: str,
    ) -> float:
        folder_tokens = cls._normalize_name(folder_name)
        student_tokens = cls._normalize_name(student_full_name)
        if not folder_tokens or not student_tokens:
            return 0.0

        surname_score = cls._token_similarity(folder_tokens[0], student_tokens[0])
        given_name_score = (
            cls._token_similarity(folder_tokens[1], student_tokens[1])
            if len(folder_tokens) > 1 and len(student_tokens) > 1
            else 0.0
        )
        overlap_score = len(set(folder_tokens) & set(student_tokens)) / max(len(set(folder_tokens)), 1)
        prefix_score = SequenceMatcher(
            None,
            " ".join(folder_tokens),
            " ".join(student_tokens[: len(folder_tokens)]),
        ).ratio()
        group_bonus = 0.08 if folder_group == student_group else 0.0

        return round(
            min(
                1.0,
                0.45 * surname_score
                + 0.25 * given_name_score
                + 0.18 * overlap_score
                + 0.12 * prefix_score
                + group_bonus,
            ),
            4,
        )

    @staticmethod
    def _normalize_name(text: str) -> list[str]:
        text = (
            text.lower()
            .replace("`", "")
            .replace("‘", "")
            .replace("’", "")
            .replace("ʼ", "")
            .replace("ʻ", "")
            .replace("'", "")
        )
        text = "".join(CYRILLIC_TO_LATIN.get(char, char) for char in text)
        text = unicodedata.normalize("NFKD", text)
        text = "".join(char for char in text if not unicodedata.combining(char))
        text = re.sub(r"\d+", " ", text)
        text = re.sub(r"[^a-z ]+", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return [token for token in text.split() if token not in NOISE_TOKENS and len(token) > 1]

    @staticmethod
    def _token_similarity(left: str, right: str) -> float:
        if left == right or left.startswith(right) or right.startswith(left):
            return 1.0
        return SequenceMatcher(None, left, right).ratio()
