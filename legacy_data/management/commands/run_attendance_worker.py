import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from legacy_data.services.live_face_recognition import (
    LatestFrameReader,
    LiveFaceRecognitionPipeline,
    parse_camera_id,
    parse_recognition_backend,
    parse_stream_source,
)
from legacy_data.services.worker_preview_feed import save_worker_preview


class Command(BaseCommand):
    help = (
        "Run a standalone live attendance worker for a single camera/stream. "
        "This avoids pushing multiple long-running feeds through the Django web server."
    )

    def add_arguments(self, parser):
        parser.add_argument("--source", required=True, help="Stream source URL or webcam alias.")
        parser.add_argument("--backend", default=None, help="Recognition backend: arcface or sface.")
        parser.add_argument("--camera-id", default=None, help="Mapped camera ID used for attendance.")
        parser.add_argument(
            "--frame-interval",
            type=float,
            default=0.18,
            help="Minimum seconds between processed frames.",
        )

    def handle(self, *args, **options):
        source = parse_stream_source(options["source"])
        backend = parse_recognition_backend(options.get("backend"))
        camera_id = parse_camera_id(options.get("camera_id"))
        frame_interval = max(0.02, float(options["frame_interval"]))

        if not source:
            raise CommandError("Stream source bo'sh bo'lishi mumkin emas.")
        if camera_id is None:
            raise CommandError("camera-id majburiy. Attendance mapped camera bilan ishlaydi.")

        self.stdout.write(
            self.style.SUCCESS(
                f"Starting attendance worker: backend={backend} camera_id={camera_id} source={source}"
            )
        )

        pipeline = LiveFaceRecognitionPipeline(
            backend=backend,
            source=source,
            camera_id=camera_id,
            attendance_enabled=True,
        )
        reader = LatestFrameReader(source)

        last_sequence = 0
        processed_frames = 0
        empty_frames = 0
        last_log_monotonic = time.monotonic()

        try:
            while True:
                sequence, frame, error = reader.read_latest(
                    previous_sequence=last_sequence,
                    timeout_seconds=1.0,
                )
                last_sequence = sequence
                if frame is None:
                    empty_frames += 1
                    if error and (time.monotonic() - last_log_monotonic) >= 5.0:
                        self.stdout.write(
                            self.style.WARNING(
                                f"camera_id={camera_id} waiting frame: {error}"
                            )
                        )
                        last_log_monotonic = time.monotonic()
                    time.sleep(0.15)
                    continue

                try:
                    annotated_frame = pipeline.annotate_frame(frame)
                    save_worker_preview(camera_id=camera_id, frame=annotated_frame)
                    processed_frames += 1
                except Exception as exc:
                    self.stdout.write(
                        self.style.WARNING(
                            f"camera_id={camera_id} frame processing xatosi: {exc}"
                        )
                    )
                    time.sleep(0.25)
                    continue

                if (time.monotonic() - last_log_monotonic) >= 20.0:
                    self.stdout.write(
                        self.style.SUCCESS(
                            "worker heartbeat "
                            f"camera_id={camera_id} processed_frames={processed_frames} "
                            f"empty_frames={empty_frames} backend={backend}"
                        )
                    )
                    last_log_monotonic = time.monotonic()

                time.sleep(frame_interval)
        except KeyboardInterrupt:
            self.stdout.write(
                self.style.WARNING(f"Stopping attendance worker for camera_id={camera_id}")
            )
        finally:
            reader.close()
