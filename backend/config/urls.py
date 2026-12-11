from django.conf import settings
from django.contrib import admin
from django.urls import path

from accounts import views

admin.site.site_header = "Root Website administration"
admin.site.site_title = "Root Website admin"
admin.site.site_url = settings.FRONTEND_URL

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", views.health),
    path("api/auth/session/", views.session),
    path("api/profile/", views.profile),
]
