from pathlib import Path
from datetime import UTC, date, datetime
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings

from legacy_data.managers.attendance_dashboard_manager import (
    AttendanceDashboardManager,
)
from legacy_data.managers.system_overview_manager import SystemOverviewManager
from legacy_data.models import (
    Auditorium,
    AuditoriumCamera,
    Camera,
    FaceData,
    HemisStatus,
    RtspUrlFormat,
)
from legacy_data.services.arcface_face_embeddings import ArcFaceEmbeddingExtractor
from legacy_data.services.control_panel_form_service import ControlPanelFormService
from legacy_data.services.face_data_arcface_sync import FaceDataArcFaceSyncService
from legacy_data.services.live_attendance_writer import LiveAttendanceWriter
from legacy_data.services.live_face_recognition import (
    parse_camera_id,
    parse_recognition_backend,
)
from legacy_data.services.minio_snapshot_storage import MinioSnapshotStorage


class LiveAttendanceWriterWindowTests(SimpleTestCase):
    def setUp(self):
        self.writer = LiveAttendanceWriter(
            backend="arcface",
            source="demo-source",
            camera_id=7,
        )

    def test_select_schedule_prefers_active_lesson_window(self):
        lesson_one = SimpleNamespace(
            id=1,
            lesson_pair={
                "lesson_number": 1,
                "start_time": "08:00",
                "end_time": "08:45",
            },
        )
        lesson_two = SimpleNamespace(
            id=2,
            lesson_pair={
                "lesson_number": 2,
                "start_time": "08:50",
                "end_time": "09:35",
            },
        )

        selected = self.writer._select_schedule_by_time(
            [lesson_one, lesson_two],
            current_minutes=8 * 60 + 20,
        )

        self.assertEqual(selected.id, 1)

    def test_select_schedule_allows_small_prestart_window(self):
        lesson = SimpleNamespace(
            id=4,
            lesson_pair={
                "lesson_number": 4,
                "start_time": "10:30",
                "end_time": "11:15",
            },
        )

        selected = self.writer._select_schedule_by_time(
            [lesson],
            current_minutes=10 * 60 + 27,
        )

        self.assertEqual(selected.id, 4)

    def test_select_schedule_returns_none_outside_active_windows(self):
        lesson = SimpleNamespace(
            id=5,
            lesson_pair={
                "lesson_number": 5,
                "start_time": "11:20",
                "end_time": "12:05",
            },
        )

        selected = self.writer._select_schedule_by_time(
            [lesson],
            current_minutes=13 * 60 + 40,
        )

        self.assertIsNone(selected)

    def test_pick_matching_weekday_day_returns_latest_same_weekday(self):
        matching_day = self.writer._pick_matching_weekday_day(
            [
                1773619200,  # 2026-03-16 Monday
                1773705600,  # 2026-03-17 Tuesday
                1774224000,  # 2026-03-23 Monday
            ],
            weekday=0,
        )

        self.assertEqual(matching_day, 1774224000)

    @override_settings(FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA=True)
    def test_writer_requires_review_without_camera_mapping_context(self):
        writer = LiveAttendanceWriter(
            backend="arcface",
            source="demo-source",
            camera_id=None,
        )

        self.assertTrue(writer._camera_requires_review())
        self.assertFalse(writer._attendance_allowed())

    @override_settings(FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA=False)
    def test_writer_can_allow_attendance_without_camera_mapping_when_disabled(self):
        writer = LiveAttendanceWriter(
            backend="arcface",
            source="demo-source",
            camera_id=None,
        )

        self.assertFalse(writer._camera_requires_review())
        self.assertTrue(writer._attendance_allowed())


class CameraIdParsingTests(SimpleTestCase):
    @override_settings(FACE_RECOGNITION_CAMERA_ID=9)
    def test_parse_camera_id_uses_settings_default(self):
        self.assertEqual(parse_camera_id(None), 9)
        self.assertEqual(parse_camera_id(""), 9)

    @override_settings(FACE_RECOGNITION_CAMERA_ID=9)
    def test_parse_camera_id_prefers_explicit_query_value(self):
        self.assertEqual(parse_camera_id("12"), 12)

    @override_settings(FACE_RECOGNITION_CAMERA_ID=None)
    def test_parse_camera_id_returns_none_for_invalid_value(self):
        self.assertIsNone(parse_camera_id("not-a-number"))


class RecognitionBackendParsingTests(SimpleTestCase):
    @override_settings(FACE_RECOGNITION_BACKEND="arcface")
    def test_parse_recognition_backend_uses_arcface_by_default(self):
        self.assertEqual(parse_recognition_backend(None), "arcface")

    @override_settings(FACE_RECOGNITION_BACKEND="broken-backend")
    def test_parse_recognition_backend_falls_back_to_arcface(self):
        self.assertEqual(parse_recognition_backend(None), "arcface")


class AttendanceDashboardEventTests(SimpleTestCase):
    def test_unmapped_camera_auditorium_is_unknown(self):
        event = SimpleNamespace(
            camera_id=55,
            schedule=None,
        )

        label = AttendanceDashboardManager._resolve_auditorium_label(
            event,
            {},
        )

        self.assertEqual(label, "Aniqlanmagan")

    def test_resolve_report_day_timestamp_uses_selected_iso_date(self):
        resolved = AttendanceDashboardManager._resolve_report_day_timestamp("2026-04-12")

        self.assertEqual(resolved, 1775952000)

    def test_parse_date_value_returns_none_for_invalid_input(self):
        self.assertIsNone(AttendanceDashboardManager._parse_date_value("not-a-date"))

    def test_format_date_value_returns_iso_string(self):
        self.assertEqual(
            AttendanceDashboardManager._format_date_value(date(2026, 4, 13)),
            "2026-04-13",
        )

    def test_format_timestamp_uses_asia_tashkent_time(self):
        timestamp = int(datetime(2026, 4, 13, 5, 7, 9, tzinfo=UTC).timestamp())

        self.assertEqual(
            AttendanceDashboardManager._format_timestamp(timestamp),
            "2026-04-13 10:07:09",
        )

    def test_format_lesson_day_label_uses_local_weekday(self):
        timestamp = int(datetime(2026, 4, 13, 0, 0, 0, tzinfo=UTC).timestamp())

        self.assertEqual(
            AttendanceDashboardManager._format_lesson_day_label(timestamp),
            "2026-04-13 · Dushanba",
        )


class SystemOverviewFormattingTests(SimpleTestCase):
    def test_format_timestamp_uses_asia_tashkent_time(self):
        timestamp = int(datetime(2026, 4, 13, 5, 7, 9, tzinfo=UTC).timestamp())

        self.assertEqual(
            SystemOverviewManager._format_timestamp(timestamp),
            "2026-04-13 10:07:09",
        )


class MinioSnapshotStorageTests(SimpleTestCase):
    @override_settings(
        FACE_ATTENDANCE_MINIO_ENABLED=True,
        MINIO_ENDPOINT="minio.local:9000",
        MINIO_ACCESS_KEY="minio",
        MINIO_SECRET_KEY="secret",
        MINIO_BUCKET="attendance-snapshots",
        MINIO_SNAPSHOT_PREFIX="attendance",
    )
    def test_build_object_name_is_compact_and_descriptive(self):
        storage = MinioSnapshotStorage()

        object_name = storage._build_object_name(
            student_id=93,
            camera_id=2,
            schedule_id=12,
            lesson_date_ts=1776038400,
            captured_at=datetime(2026, 4, 13, 10, 5, 8),
        )

        self.assertTrue(object_name.startswith("attendance/20260413/c2/s93/"))
        self.assertIn("sch12_100508_", object_name)
        self.assertTrue(object_name.endswith(".jpg"))


class FaceDataControlPanelFormTests(TestCase):
    def test_face_data_form_accepts_uploaded_file_and_saves_relative_media_path(self):
        with TemporaryDirectory() as tmp_dir:
            with override_settings(MEDIA_ROOT=tmp_dir):
                upload = SimpleUploadedFile(
                    "student-face.jpg",
                    b"fake-image-bytes",
                    content_type="image/jpeg",
                )
                form = ControlPanelFormService.build_form(
                    model=FaceData,
                    table_slug="face-data",
                    data={"image": ""},
                    files={"image_upload": upload},
                )

                self.assertTrue(form.is_valid(), form.errors)
                instance = form.save()

                self.assertTrue(instance.image.startswith("face_data/"))
                resolved_path = FaceDataArcFaceSyncService.resolve_image_path(instance.image)
                self.assertIsNotNone(resolved_path)
                self.assertTrue(Path(resolved_path).exists())

    def test_face_data_form_requires_existing_path_or_uploaded_file(self):
        form = ControlPanelFormService.build_form(
            model=FaceData,
            table_slug="face-data",
            data={"image": ""},
        )

        self.assertFalse(form.is_valid())
        self.assertIn("__all__", form.errors)


class BrowserCameraFrameViewTests(TestCase):
    def test_browser_frame_endpoint_returns_annotated_jpeg(self):
        upload = SimpleUploadedFile(
            "browser-live.jpg",
            b"raw-frame",
            content_type="image/jpeg",
        )
        with patch(
            "legacy_data.views.annotate_uploaded_frame",
            return_value=b"annotated-frame",
        ) as mocked_annotate:
            response = self.client.post(
                "/camera/browser-frame/?backend=arcface",
                data={"frame": upload},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertEqual(response.content, b"annotated-frame")
        mocked_annotate.assert_called_once()


class CameraMonitorPageTests(TestCase):
    def test_monitor_page_renders_without_cameras(self):
        response = self.client.get("/camera/monitor/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Camera Monitor")

    def test_monitor_page_renders_camera_cards_and_detail_link(self):
        camera = Camera.objects.create(
            name="55-Xona",
            ip_address="10.144.0.55",
            username="admin",
            password="secret",
            rtsp_url_format=RtspUrlFormat.FORMAT_2,
        )
        auditorium = Auditorium.objects.create(
            name="55-xona",
            hemis_status=HemisStatus.ACTIVE,
        )
        AuditoriumCamera.objects.create(
            auditorium=auditorium,
            camera=camera,
        )

        response = self.client.get("/camera/monitor/?backend=arcface&camera_id=1")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "55-Xona")
        self.assertContains(response, "Detail ko‘rish")
        self.assertContains(response, "cam1")


class ArcFaceEmbeddingExtractorTests(SimpleTestCase):
    def test_extractor_falls_back_to_onnxruntime_when_opencv_cannot_parse_model(self):
        class FakeSession:
            def __init__(self, model_path, providers):
                self.model_path = model_path
                self.providers = providers

            def get_inputs(self):
                return [SimpleNamespace(name="input")]

            def get_outputs(self):
                return [SimpleNamespace(name="output")]

            def run(self, output_names, feed_dict):
                self.output_names = output_names
                self.feed_dict = feed_dict
                return [np.array([[3.0, 4.0]], dtype=np.float32)]

        fake_runtime = SimpleNamespace(InferenceSession=FakeSession)

        with TemporaryDirectory() as tmp_dir:
            recognizer_model = Path(tmp_dir) / "w600k_r50.onnx"
            recognizer_model.write_bytes(b"fake-arcface-model")

            with patch(
                "legacy_data.services.arcface_face_embeddings.cv2.FaceDetectorYN.create",
                return_value=object(),
            ), patch(
                "legacy_data.services.arcface_face_embeddings.cv2.dnn.readNetFromONNX",
                side_effect=cv2.error("OpenCV failed to parse model"),
            ), patch(
                "legacy_data.services.arcface_face_embeddings._load_onnxruntime_module",
                return_value=fake_runtime,
            ):
                extractor = ArcFaceEmbeddingExtractor(
                    detector_model_path="ignored-detector.onnx",
                    recognizer_model_path=recognizer_model,
                )

        with patch.object(
            extractor,
            "_align_face",
            return_value=np.zeros((112, 112, 3), dtype=np.uint8),
        ):
            embedding = extractor.extract_face_embedding(
                np.zeros((112, 112, 3), dtype=np.uint8),
                np.zeros(15, dtype=np.float32),
            )

        self.assertIsNotNone(embedding)
        np.testing.assert_allclose(embedding, np.array([0.6, 0.8], dtype=np.float32))
        self.assertIsNotNone(extractor._ort_session)


class DashboardPagesRenderTests(TestCase):
    def test_attendance_dashboard_renders(self):
        response = self.client.get("/attendance/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Attendance Dashboard")
        self.assertContains(response, "Bugungi Sana")
        self.assertContains(response, "Davomat Jadvali")

    def test_attendance_dashboard_accepts_day_filter(self):
        response = self.client.get("/attendance/?day=2026-04-12")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "value=\"2026-04-12\"")
        self.assertContains(response, "Kecha")
        self.assertContains(response, "Bugun")

    def test_control_panel_dashboard_renders_schedule_calendar(self):
        response = self.client.get("/panel/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Haftalik Dars Jadvali")
