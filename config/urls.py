from django.urls import path

from legacy_data.views import (
    attendance_dashboard_page,
    face_camera_browser_frame,
    control_panel_create_page,
    control_panel_dashboard_page,
    control_panel_detail_page,
    control_panel_table_page,
    control_panel_update_page,
    face_camera_feed,
    face_camera_monitor_page,
    face_camera_page,
    face_camera_worker_feed,
    health_check,
    overview_page,
)

urlpatterns = [
    path('', control_panel_dashboard_page, name='control-panel-dashboard-page'),
    path('health/', health_check, name='health-check'),
    path(
        'panel/',
        control_panel_dashboard_page,
        name='control-panel-dashboard-page',
    ),
    path(
        'panel/<slug:table_slug>/',
        control_panel_table_page,
        name='control-panel-table-page',
    ),
    path(
        'panel/<slug:table_slug>/create/',
        control_panel_create_page,
        name='control-panel-create-page',
    ),
    path(
        'panel/<slug:table_slug>/<int:object_pk>/',
        control_panel_detail_page,
        name='control-panel-detail-page',
    ),
    path(
        'panel/<slug:table_slug>/<int:object_pk>/edit/',
        control_panel_update_page,
        name='control-panel-update-page',
    ),
    path('camera/', face_camera_page, name='face-camera-page'),
    path('camera/monitor/', face_camera_monitor_page, name='face-camera-monitor-page'),
    path('camera/feed/', face_camera_feed, name='face-camera-feed'),
    path('camera/worker-feed/', face_camera_worker_feed, name='face-camera-worker-feed'),
    path('camera/browser-frame/', face_camera_browser_frame, name='face-camera-browser-frame'),
    path('overview/', overview_page, name='overview-page'),
    path('attendance/', attendance_dashboard_page, name='attendance-dashboard-page'),
]
