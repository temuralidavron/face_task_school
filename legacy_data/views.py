from django.contrib import messages
from django.db import connection
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from legacy_data.managers.attendance_dashboard_manager import (
    AttendanceDashboardManager,
)
from legacy_data.managers.camera_page_manager import CameraPageManager
from legacy_data.managers.control_panel_manager import ControlPanelManager
from legacy_data.managers.system_overview_manager import SystemOverviewManager
from legacy_data.services.face_data_arcface_sync import FaceDataArcFaceSyncService
from legacy_data.services.live_face_recognition import (
    annotate_uploaded_frame,
    mjpeg_stream_frames,
    parse_camera_id,
    parse_recognition_backend,
    parse_stream_source,
)
from legacy_data.services.worker_preview_feed import mjpeg_worker_preview_frames


def _disable_page_cache(response):
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:
        return JsonResponse(
            {
                "status": "error",
                "database": "unreachable",
                "detail": str(exc),
            },
            status=503,
        )

    return JsonResponse({"status": "ok", "database": "ok"})


@ensure_csrf_cookie
def face_camera_page(request):
    page_context = CameraPageManager.build_context(
        source=request.GET.get("source"),
        backend=request.GET.get("backend"),
        camera_id=request.GET.get("camera_id"),
    )
    return _disable_page_cache(render(
        request,
        "legacy_data/face_camera.html",
        page_context.as_dict(),
    ))


@ensure_csrf_cookie
def face_camera_monitor_page(request):
    page_context = CameraPageManager.build_monitor_context(
        backend=request.GET.get("backend"),
        camera_id=request.GET.get("camera_id"),
    )
    return _disable_page_cache(render(
        request,
        "legacy_data/face_camera_monitor.html",
        page_context.as_dict(),
    ))


def face_camera_feed(request):
    source = parse_stream_source(request.GET.get("source"))
    backend = parse_recognition_backend(request.GET.get("backend"))
    camera_id = parse_camera_id(request.GET.get("camera_id"))
    return StreamingHttpResponse(
        streaming_content=mjpeg_stream_frames(
            source,
            backend=backend,
            camera_id=camera_id,
        ),
        content_type="multipart/x-mixed-replace; boundary=frame",
    )


def face_camera_worker_feed(request):
    camera_id = parse_camera_id(request.GET.get("camera_id"))
    return StreamingHttpResponse(
        streaming_content=mjpeg_worker_preview_frames(camera_id),
        content_type="multipart/x-mixed-replace; boundary=frame",
    )


@require_POST
def face_camera_browser_frame(request):
    upload = request.FILES.get("frame")
    if upload is None:
        return JsonResponse({"error": "frame fayli yuborilmadi."}, status=400)

    backend = parse_recognition_backend(request.GET.get("backend"))
    if request.session.session_key is None:
        request.session.save()
    cache_key = f"{request.session.session_key or 'anon'}:{backend}"

    try:
        annotated_frame = annotate_uploaded_frame(
            frame_bytes=upload.read(),
            cache_key=cache_key,
            backend=backend,
        )
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except Exception as exc:
        return JsonResponse({"error": str(exc)}, status=500)

    return HttpResponse(annotated_frame, content_type="image/jpeg")


def attendance_dashboard_page(request):
    return _disable_page_cache(render(
        request,
        "legacy_data/attendance_dashboard.html",
        AttendanceDashboardManager.build_context(
            limit=100,
            selected_day=request.GET.get("day", ""),
        ),
    ))


def overview_page(request):
    return render(
        request,
        "legacy_data/overview.html",
        SystemOverviewManager.build_context(
            selected_group_id=request.GET.get("group_id"),
        ),
    )


def control_panel_dashboard_page(request):
    return render(
        request,
        "legacy_data/control_panel/dashboard.html",
        ControlPanelManager.build_dashboard_context(
            selected_day=request.GET.get("day", ""),
        ),
    )


def control_panel_table_page(request, table_slug: str):
    return render(
        request,
        "legacy_data/control_panel/table_list.html",
        ControlPanelManager.build_table_context(
            table_slug=table_slug,
            search_query=request.GET.get("q", ""),
            page_number=request.GET.get("page", 1),
            page_size=25,
        ),
    )


def control_panel_detail_page(request, table_slug: str, object_pk: int):
    return render(
        request,
        "legacy_data/control_panel/detail.html",
        ControlPanelManager.build_detail_context(
            table_slug=table_slug,
            object_pk=object_pk,
        ),
    )


def control_panel_create_page(request, table_slug: str):
    form = ControlPanelManager.build_create_form(
        table_slug=table_slug,
        data=request.POST if request.method == "POST" else None,
        files=request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        instance = form.save()
        _sync_face_data_embedding_if_needed(
            request=request,
            table_slug=table_slug,
            instance=instance,
        )
        messages.success(request, f"{table_slug} yangi yozuvi saqlandi.")
        return redirect(
            "control-panel-detail-page",
            table_slug=table_slug,
            object_pk=instance.pk,
        )

    return render(
        request,
        "legacy_data/control_panel/form.html",
        ControlPanelManager.build_form_context(
            table_slug=table_slug,
            form=form,
        ),
    )


def control_panel_update_page(request, table_slug: str, object_pk: int):
    form, instance = ControlPanelManager.build_update_form(
        table_slug=table_slug,
        object_pk=object_pk,
        data=request.POST if request.method == "POST" else None,
        files=request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        instance = form.save()
        _sync_face_data_embedding_if_needed(
            request=request,
            table_slug=table_slug,
            instance=instance,
        )
        messages.success(request, f"{table_slug} #{object_pk} yangilandi.")
        return redirect(
            "control-panel-detail-page",
            table_slug=table_slug,
            object_pk=instance.pk,
        )

    return render(
        request,
        "legacy_data/control_panel/form.html",
        ControlPanelManager.build_form_context(
            table_slug=table_slug,
            form=form,
            object_pk=instance.pk,
        ),
    )


def _sync_face_data_embedding_if_needed(request, table_slug: str, instance) -> None:
    if table_slug != "face-data":
        return

    try:
        result = FaceDataArcFaceSyncService().sync_face_data(
            face_data=instance,
            force=True,
        )
    except Exception as exc:
        messages.warning(request, f"ArcFace embedding sync xatosi: {exc}")
        return

    if result.status == "updated":
        messages.success(request, "ArcFace embedding avtomatik yangilandi.")
        return
    if result.status == "unchanged":
        messages.info(request, "ArcFace embedding o'zgarmadi.")
        return

    messages.warning(request, f"ArcFace embedding sync: {result.detail}")
