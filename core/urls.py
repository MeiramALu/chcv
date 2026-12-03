from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('learn/', views.studio, {'mode': 'learn'}, name='learn'),
    path('create/', views.studio, {'mode': 'create'}, name='create'),
    path('kiosk/', views.kiosk, name='kiosk'),
    path('gallery/', views.gallery, name='gallery'),
    path('gallery/<int:pk>/delete/', views.delete_artwork, name='delete_artwork'),
    path('teacher/', views.teacher, name='teacher'),
    path('teacher/analytics/', views.analytics_view, name='analytics'),
    path('teacher/unlock/', views.unlock, name='unlock'),
    path('teacher/lock/', views.lock, name='lock'),
    path('sus/', views.sus, name='sus'),
    path('usability/', views.usability_view, name='usability'),

    path('student/switch/', views.switch_student, name='switch_student'),
    path('student/add/', views.add_student, name='add_student'),
    path('student/settings/', views.save_settings, name='save_settings'),
    path('student/reset/', views.reset_stats, name='reset_stats'),

    path('api/tts/', views.api_tts, name='api_tts'),
    path('api/suggest/', views.api_suggest, name='api_suggest'),
    path('api/generate/', views.api_generate, name='api_generate'),
    path('api/events/', views.api_events, name='api_events'),
    path('api/device/latest/', views.api_device_latest, name='api_device_latest'),
    path('api/device/cards/', views.api_device_cards, name='api_device_cards'),
]
